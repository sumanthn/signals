#!/usr/bin/env python3
"""People finder: turn a name, a LinkedIn profile or a work email into a
professional profile with sources.

  people_finder.py --linkedin https://www.linkedin.com/in/<handle>
  people_finder.py --name "Jane Citizen" --company "Acme" [--domain acme.com] [--location Sydney]
  people_finder.py --email jane@acme.com

It finds: identity and current role, career and education, company, a work
email checked for deliverability, public professional profiles (LinkedIn, X,
GitHub, YouTube, Medium, Substack, Crunchbase, personal site) and web mentions.
Every field carries its source and a confidence.

It does not collect personal phone numbers, home addresses, personal emails
from data brokers, family, date of birth, or personal Instagram, Facebook or
TikTok accounts. See README.md for why.

All lookups go through treg (https://treg.to), which holds the provider keys.
Stdlib only; needs the `treg` CLI signed in.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

from core import EST, HERE, Treg, host_of, load_suppression, norm, slug_of, suppressed  # noqa: F401  (shared core)

NOT_COLLECTED = [
    "personal phone numbers",
    "home address",
    "personal email addresses bought from data brokers",
    "family members",
    "date of birth",
    "personal Instagram, Facebook and TikTok accounts",
]


# ---------------------------------------------------------------- helpers
def name_tokens(name: str) -> list[str]:
    return [t for t in norm(name).split() if len(t) > 1]


def first(*vals):
    for v in vals:
        if v not in (None, "", [], {}):
            return v
    return None


def sentences(text: str | None, limit: int) -> str | None:
    """Cut text to whole sentences under the limit."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text or None
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 40 else cut.rsplit(" ", 1)[0] + "…"


def field(value, source, confidence="high", note=None):
    f = {"value": value, "source": source, "confidence": confidence}
    if note:
        f["note"] = note
    return f


# ---------------------------------------------------------------- steps
def profile_from_linkedin(t: Treg, url: str) -> dict | None:
    slug = slug_of(url)
    if not slug:
        return None
    key = "profileId" if slug.startswith("ACwAA") else "publicIdentifier"
    d = t.call("profile", "harvestapi.linkedin.user.profile", query={key: slug})
    el = (d or {}).get("element") if isinstance(d, dict) else None
    if isinstance(el, dict) and (el.get("firstName") or el.get("headline")):
        return normalise_harvest(el, url)
    d = t.call("profile_routed", "treg.linkedin.user.profile", body={"linkedin_url": f"https://www.linkedin.com/in/{slug}"})
    if d and d.get("output", {}).get("full_name"):
        return normalise_routed(d, url)
    return None


def normalise_harvest(el: dict, url: str) -> dict:
    src = "LinkedIn profile"
    loc = el.get("location") or {}
    parsed = loc.get("parsed") or {}
    cur = (el.get("currentPosition") or [{}])[0] if el.get("currentPosition") else {}
    exp = []
    for e in (el.get("experience") or [])[:8]:
        exp.append({
            "title": e.get("position"), "company": e.get("companyName"),
            "company_linkedin": e.get("companyLinkedinUrl"),
            "period": first(e.get("duration"), " - ".join(x for x in [
                (e.get("startDate") or {}).get("text"), (e.get("endDate") or {}).get("text")] if x)),
            "location": e.get("location"),
            "current": ((e.get("endDate") or {}).get("text") or "").lower() == "present",
        })
    edu = [{"school": e.get("schoolName"), "degree": first(e.get("degree"), e.get("fieldOfStudy")), "period": e.get("period")}
           for e in (el.get("education") or [])[:4]]
    current = [e for e in exp if e.get("current")] or exp[:1]
    head = norm(el.get("headline"))
    primary = next((e for e in current if e.get("company") and norm(e["company"]) in head), None) \
        or next((e for e in current if e.get("company") == cur.get("companyName")), None) or (current[0] if current else {})
    company = first(primary.get("company"), cur.get("companyName"))
    title = first(primary.get("title"), el.get("headline"))
    return {
        "full_name": field(" ".join(x for x in [el.get("firstName"), el.get("lastName")] if x), src),
        "headline": field(el.get("headline"), src),
        "title": field(title, src),
        "company": field(company, src),
        "company_linkedin": first(primary.get("company_linkedin"), cur.get("companyLinkedinUrl")),
        "other_current_roles": [f"{e.get('title')}, {e.get('company')}" for e in current if e is not primary],
        "location": field(first(loc.get("linkedinText"), parsed.get("text")), src),
        "country_code": (first(parsed.get("countryCode"), loc.get("countryCode")) or "").lower() or None,
        "linkedin_url": field(first(el.get("linkedinUrl"), url), src),
        "followers": el.get("followerCount"),
        "open_to_work": el.get("openToWork"),
        "hiring": el.get("hiring"),
        "about": el.get("about"),
        "industry": el.get("industry"),
        "websites": [w for w in (el.get("websites") or []) if isinstance(w, str)],
        "listed_emails": [e for e in (el.get("emails") or []) if isinstance(e, str)],
        "skills": [s.get("name") for s in (el.get("skills") or [])[:12] if isinstance(s, dict) and s.get("name")],
        "experience": exp,
        "education": edu,
    }


def normalise_routed(d: dict, url: str) -> dict:
    o, src = d["output"], "LinkedIn profile"
    row = ((d.get("raw") or {}).get("rows") or [{}])[0]
    return {
        "full_name": field(o.get("full_name"), src), "headline": field(o.get("headline"), src),
        "title": field(o.get("title"), src), "company": field(o.get("company"), src), "company_linkedin": None,
        "location": field(o.get("location"), src), "country_code": (row.get("country_code") or "").lower() or None,
        "linkedin_url": field(o.get("linkedin_url") or url, src), "followers": o.get("followers"),
        "about": o.get("about"), "industry": None, "websites": [], "listed_emails": [], "skills": [],
        "experience": [{"title": e.get("title"), "company": e.get("company"), "period": e.get("duration") or e.get("dates")}
                       for e in (row.get("experience") or []) if isinstance(e, dict)],
        "education": [{"school": row.get("school")}] if row.get("school") else [],
    }


def search_candidates(t: Treg, name: str, company: str | None, location: str | None) -> list[dict]:
    q = {"search": name, "page": "1"}
    if location:
        q["location"] = location
    d = t.call("search", "harvestapi.linkedin.profile.search", query=q)
    rows = (d or {}).get("elements") or []
    toks, comp = name_tokens(name), norm(company)
    out = []
    for r in rows:
        url = first(r.get("linkedinUrl"), r.get("url"),
                    f"https://www.linkedin.com/in/{r['publicIdentifier']}" if r.get("publicIdentifier") else None)
        if not url or "linkedin.com/in/" not in url:
            continue
        text = norm(" ".join(str(r.get(k) or "") for k in ("name", "position", "headline", "location")))
        score = 2 * all(tk in text for tk in toks) + (3 if comp and comp in text else 0) + (1 if location and norm(location) in text else 0)
        out.append({"name": r.get("name"), "position": first(r.get("position"), r.get("headline")),
                    "location": r.get("location") if isinstance(r.get("location"), str) else (r.get("location") or {}).get("linkedinText"),
                    "linkedin_url": url, "score": score})
    named = [c for c in out if c["score"] >= 2]  # every name token matched
    return sorted(named or out, key=lambda c: -c["score"])


def company_info(t: Treg, prof: dict, domain: str | None, company: str | None) -> dict | None:
    body = {}
    if domain:
        body["domain"] = domain
    elif prof and prof.get("company_linkedin"):
        body["linkedin_url"] = prof["company_linkedin"]
    elif company:
        body["name"] = company
    if not body:
        return None
    d = t.call("company", "treg.companies.enrich", body=body)
    o = (d or {}).get("output") or {}
    if not o.get("name"):
        return None
    served = (d.get("_treg") or {}).get("served_by", "company database")
    pick = lambda *ks: first(*[o.get(k) for k in ks])
    return {
        "name": o.get("name"), "domain": pick("domain"), "website": pick("website", "url"),
        "industry": pick("industry"), "size": pick("employee_count", "employees", "size", "employee_range"),
        "headquarters": pick("hq", "headquarters", "location", "city"),
        "linkedin_url": pick("linkedin_url"), "description": sentences(pick("description", "about"), 400),
        "source": served,
    }


def work_email(t: Treg, name: str, domain: str | None, linkedin_url: str | None) -> dict | None:
    body = {"full_name": name}
    if domain:
        body["domain"] = domain
    if linkedin_url:
        body["linkedin_url"] = linkedin_url
    if not (domain or linkedin_url):
        return None
    hdr = {"X-Treg-Route-Verify": "true"}
    if domain:
        hdr["X-Treg-Route-Domain-Match"] = "strict"
    d = t.call("email", "treg.people.email.find", body=body, headers=hdr)
    o, tr = (d or {}).get("output") or {}, (d or {}).get("_treg") or {}
    if not o.get("email"):
        return None
    v = tr.get("verification") or {}
    verdict = v.get("verdict") or ("valid" if o.get("verified") else "unchecked")
    conf = {"valid": "high", "accept_all": "medium", "catch_all": "medium", "unknown": "medium"}.get(verdict, "low")
    note = f"deliverability: {verdict}" + (f" (checked by {v['served_by']})" if v.get("served_by") else "")
    if tr.get("domain_match") is False:
        note += "; mailbox is not at the company domain"
        conf = "low"
    return field(o["email"], tr.get("served_by", "email finder"), conf, note)


PLATFORMS = [
    ("x", re.compile(r"^https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/?(?:\?.*)?$"), "@{}"),
    ("github", re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/?$"), "{}"),
    ("youtube", re.compile(r"^https?://(?:www\.)?youtube\.com/(@[\w.-]+|c/[\w.-]+|channel/[\w-]+|user/[\w.-]+)/?$"), "{}"),
    ("medium", re.compile(r"^https?://(?:([\w-]+)\.medium\.com|(?:www\.)?medium\.com/(@[\w.-]+))/?$"), "{}"),
    ("substack", re.compile(r"^https?://(?:([\w-]+)\.substack\.com|substack\.com/(@[\w.-]+))/?$"), "{}"),
    ("crunchbase", re.compile(r"^https?://(?:www\.)?crunchbase\.com/person/([\w-]+)/?$"), "{}"),
]
RESERVED = {"home", "search", "i", "intent", "share", "hashtag", "explore", "settings", "login", "status", "orgs",
            "topics", "features", "about", "pricing", "sponsors", "marketplace", "enterprise", "www", "help"}
DATA_BROKERS = ("rocketreach.", "zoominfo.", "apollo.io", "signalhire.", "contactout.", "lusha.", "theorg.",
                "peoplefinders.", "spokeo.", "whitepages.", "truepeoplesearch.", "radaris.")
PERSONAL_SOCIAL = ("instagram.", "facebook.", "tiktok.", "threads.net", "snapchat.", "pinterest.")
NOT_PERSONAL_SITES = ("linkedin.", "facebook.", "instagram.", "tiktok.", "wikipedia.", "x.com", "twitter.", "github.",
                      "youtube.", "medium.", "substack.", "crunchbase.", "bloomberg.", "forbes.", "reuters.", "theorg.",
                      "rocketreach.", "zoominfo.", "apollo.io", "signalhire.", "contactout.", "lusha.", "google.")


def classify(url: str):
    for plat, rx, fmt in PLATFORMS:
        m = rx.match(url)
        if m:
            handle = next(g for g in m.groups() if g)
            if handle.lower().lstrip("@") in RESERVED:
                return None
            return plat, fmt.format(handle)
    return None


def public_profiles(t: Treg, prof: dict, name: str, company: str | None, country: str) -> tuple[dict, list]:
    toks = name_tokens(name)
    context = [w for w in {norm(company or "")} | set(norm((prof or {}).get("headline", {}).get("value") or "").split()) if len(w) > 3]
    found: dict[str, dict] = {}

    def offer(plat, url, handle, conf, src):
        cur = found.get(plat)
        rank = {"high": 2, "medium": 1}[conf]
        if cur and {"high": 2, "medium": 1}[cur["confidence"]] >= rank:
            if cur["value"]["url"] != url and cur["confidence"] == conf == "medium":
                cur["note"] = "more than one candidate; check before use"
            return
        found[plat] = field({"url": url, "handle": handle}, src, conf)

    if prof and prof.get("linkedin_url", {}).get("value"):
        u = prof["linkedin_url"]["value"]
        found["linkedin"] = field({"url": u, "handle": slug_of(u)}, "input or search", "high")
    for w in (prof or {}).get("websites", []):
        c = classify(w)
        if c:
            offer(c[0], w, c[1], "high", "listed on their LinkedIn profile")
        else:
            offer("website", w, host_of(w), "high", "listed on their LinkedIn profile")

    q_social = f'"{name}" (site:x.com OR site:twitter.com OR site:github.com OR site:youtube.com OR site:medium.com OR site:substack.com OR site:crunchbase.com)'
    q_web = f'"{name}" "{company}"' if company else f'"{name}"'
    mentions = []
    for step_q in (q_social, q_web):
        d = t.call("serp", "treg.google.serp.organic", body={"q": step_q, "country": country, "limit": 10},
                   headers={"X-Treg-Route-Prefer": "crawl4ai"})
        for r in ((d or {}).get("output") or {}).get("results") or []:
            url, title, snip = r.get("link") or "", r.get("title") or "", r.get("snippet") or ""
            if "google.com/goto" in url or "google.com/url" in url:
                mx = re.search(r"\(@([A-Za-z0-9_]{1,15})\) / X", title)
                if not mx:
                    continue  # a redirect we cannot read
                url = f"https://x.com/{mx.group(1)}"
            text = norm(f"{title} {snip}")
            has_name = bool(toks) and all(tk in norm(title) for tk in toks)
            ctx = any(c in text for c in context)
            c = classify(url)
            if c and has_name:
                offer(c[0], url, c[1], "high" if ctx else "medium", "web search")
                continue
            h = host_of(url)
            if step_q is not q_web or c or any(x in h for x in DATA_BROKERS + PERSONAL_SOCIAL) or "linkedin.com" in h:
                continue
            site = found.get("website", {}).get("value", {}).get("handle")
            if not any(x in h for x in NOT_PERSONAL_SITES) and any(tk in h.replace("-", "") for tk in toks) and not site:
                offer("website", f"https://{h}", h, "medium", "web search")
                site = h
            if site and h == site:
                continue  # their own site is listed once, above
            if all(tk in text for tk in toks):
                mentions.append({"title": title, "url": url, "source": r.get("sourceName") or h,
                                 "date": r.get("publishedUtc"), "snippet": snip[:220]})
    return found, mentions[:8]


# ---------------------------------------------------------------- report
def card(rec: dict) -> str:
    p, L = rec.get("person") or {}, []
    v = lambda k: (p.get(k) or {}).get("value") if isinstance(p.get(k), dict) else p.get(k)
    L.append(f"# {v('full_name') or rec['query'].get('name') or 'Unknown'}")
    role = ", ".join(x for x in [v("title"), v("company")] if x)
    L.append(" · ".join(x for x in [role, v("location")] if x))
    if v("headline") and v("headline") != v("title"):
        L.append(f"_{v('headline')}_")
    if p.get("other_current_roles"):
        L.append("Also: " + "; ".join(p["other_current_roles"]))
    L.append("")
    em = rec.get("work_email")
    L.append("## Contact")
    L.append(f"- Work email: **{em['value']}** ({em['confidence']} confidence; {em.get('note', '')}; found by {em['source']})" if em
             else "- Work email: not found")
    for e in p.get("listed_emails") or []:
        L.append(f"- Email shown on their LinkedIn profile: {e}")
    L.append("")
    L.append("## Public profiles")
    if rec.get("profiles"):
        L.append("| Platform | Profile | Confidence | Source |")
        L.append("|---|---|---|---|")
        for plat, f in rec["profiles"].items():
            note = f" ({f['note']})" if f.get("note") else ""
            L.append(f"| {plat} | [{f['value']['handle']}]({f['value']['url']}) | {f['confidence']}{note} | {f['source']} |")
    else:
        L.append("None found.")
    c = rec.get("company")
    if c:
        L.append("")
        L.append("## Company")
        L.append(" · ".join(str(x) for x in [c.get("name"), c.get("domain"), c.get("industry"), c.get("size"), c.get("headquarters")] if x))
        if c.get("description"):
            L.append(c["description"])
    if p.get("experience"):
        L.append("")
        L.append("## Career")
        for e in p["experience"][:6]:
            when = ", ".join(x for x in ["current" if e.get("current") else None, e.get("period")] if x)
            L.append(f"- {', '.join(x for x in [e.get('title'), e.get('company')] if x)}" + (f" ({when})" if when else ""))
    if p.get("education"):
        L.append("")
        L.append("## Education")
        for e in p["education"]:
            L.append(f"- {', '.join(x for x in [e.get('school'), e.get('degree')] if x)}" + (f" ({e['period']})" if e.get("period") else ""))
    if rec.get("mentions"):
        L.append("")
        L.append("## On the web")
        for m in rec["mentions"]:
            L.append(f"- [{m['title']}]({m['url']}), {m['source']}")
    L.append("")
    L.append(f"_Not collected by design: {', '.join(NOT_COLLECTED)}._")
    cost = rec["cost"]
    L.append(f"_Cost: US${cost['usd']:.4f} over {cost['paid_calls']} paid calls ({cost['cached']} from cache). {rec['generated_at']}._")
    return "\n".join(L)


# ---------------------------------------------------------------- main
def lookup(linkedin=None, name=None, email=None, company=None, domain=None, location=None, pick=None,
           budget=0.15, no_email=False, no_web=False, country=None, out=None, fresh=False, dry_run=False) -> dict:
    """Run one lookup. Returns {status, message, record, candidates, path, plan}.

    status is one of: ok, candidates (a name matched several people), suppressed,
    not_found, planned (dry run).
    """
    out = Path(out or HERE / "out")
    t = Treg(budget, out / "cache", fresh, dry_run)
    sup = load_suppression(HERE / "suppress.txt")
    q = {k: v for k, v in dict(linkedin=linkedin, name=name, email=email, company=company,
                               domain=domain, location=location).items() if v}
    hit = suppressed(sup, linkedin, name, email, domain, company)
    if hit:
        return {"status": "suppressed", "message": f"'{hit}' is on the suppression list; nothing looked up."}

    rec = {"query": q, "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "not_collected": NOT_COLLECTED}
    li = linkedin if (linkedin or "").startswith("http") else (f"https://www.linkedin.com/in/{linkedin}" if linkedin else None)

    def finish(status, message=None, **extra):
        res = {"status": status, "message": message, "record": rec,
               "cost": {"usd": round(t.spent, 5), "calls": t.ledger}, **extra}
        if dry_run:
            res.update(status="planned", plan=t.ledger)
        return res

    if not li and email:
        d = t.call("reverse_email", "treg.people.identity.resolve", body={"email": email})
        li = ((d or {}).get("output") or {}).get("linkedin_url")
        domain = domain or email.split("@", 1)[1]
    if not li and name:
        cands = search_candidates(t, name, company, location)
        rec["candidates"] = cands[:10]
        strong = [c for c in cands if c["score"] >= 5]
        if pick and 0 < pick <= len(cands):
            li = cands[pick - 1]["linkedin_url"]
        elif len(strong) == 1 or (cands and cands[0]["score"] >= 5 and (len(cands) == 1 or cands[1]["score"] < cands[0]["score"])):
            li = cands[0]["linkedin_url"]
        elif cands:
            return finish("candidates", f"More than one {name}. Pick one, or add a company or location.", candidates=cands[:10])

    prof = profile_from_linkedin(t, li) if li else None
    rec["person"] = prof
    name = ((prof or {}).get("full_name") or {}).get("value") or name
    company = ((prof or {}).get("company") or {}).get("value") or company
    hit = suppressed(sup, li, name)
    if hit:
        return {"status": "suppressed", "message": f"'{hit}' is on the suppression list; stopped."}
    if not name and dry_run:
        name = "(name from profile)"
    if not name:
        return finish("not_found", "Could not identify the person. Try a LinkedIn link, or a name with a company.")

    comp = company_info(t, prof, domain, company)
    rec["company"] = comp
    domain = domain or (comp or {}).get("domain")
    if domain and suppressed(sup, domain):
        return {"status": "suppressed", "message": f"The domain {domain} is on the suppression list; stopped before contact lookup."}
    rec["work_email"] = None if no_email else work_email(t, name, domain, li)
    country = (country or (prof or {}).get("country_code") or "au").lower()
    if no_web:
        rec["profiles"] = {"linkedin": field({"url": li, "handle": slug_of(li)}, "input or search")} if li else {}
        rec["mentions"] = []
    else:
        rec["profiles"], rec["mentions"] = public_profiles(t, prof, name, company, country)
    rec["cost"] = {"usd": round(t.spent, 5), "paid_calls": sum(1 for x in t.ledger if x["usd"] > 0),
                   "cached": sum(1 for x in t.ledger if x["note"] == "cache"), "calls": t.ledger}
    if dry_run:
        return finish("planned")
    out.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-z0-9]+", "-", norm(name)).strip("-") or "person"
    path = out / f"{stem}-{dt.date.today().isoformat()}.json"
    path.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    return finish("ok", path=str(path))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Find a person's professional profile, work email and public profiles.")
    src = ap.add_argument_group("who (one of)")
    src.add_argument("--linkedin", help="LinkedIn profile URL or handle")
    src.add_argument("--name", help="full name; add --company or --domain to pin it down")
    src.add_argument("--email", help="a work email to start from")
    ap.add_argument("--company", help="current employer, to pick the right person")
    ap.add_argument("--domain", help="company website domain, e.g. acme.com.au")
    ap.add_argument("--location", help="city or country, to pick the right person")
    ap.add_argument("--pick", type=int, help="use candidate N from a name search (1-based)")
    ap.add_argument("--budget", type=float, default=0.15, help="USD ceiling for this lookup (default 0.15)")
    ap.add_argument("--no-email", action="store_true", help="skip the work-email step")
    ap.add_argument("--no-web", action="store_true", help="skip web search for profiles and mentions")
    ap.add_argument("--country", help="search country code for web search (default: from their location, else au)")
    ap.add_argument("--out", default=str(HERE / "out"), help="folder for JSON results and cache")
    ap.add_argument("--fresh", action="store_true", help="ignore the cache")
    ap.add_argument("--dry-run", action="store_true", help="show the calls it would make; spend nothing")
    ap.add_argument("--json", action="store_true", help="print the JSON record instead of the card")
    a = ap.parse_args(argv)
    if not (a.linkedin or a.name or a.email):
        ap.error("give --linkedin, --name or --email")
    opts = {k: v for k, v in vars(a).items() if k != "json"}
    res = lookup(**opts)
    st = res["status"]
    if st == "suppressed":
        print(f"people_finder: {res['message']}", file=sys.stderr)
        return 3
    if st == "not_found":
        print(f"people_finder: {res['message']}", file=sys.stderr)
        return 1
    if st == "candidates":
        print(f"More than one {a.name}. Re-run with --pick N, or add --company or --location:\n", file=sys.stderr)
        for i, c in enumerate(res["candidates"], 1):
            print(f"  {i}. {c['name']} · {c['position'] or ''} · {c['location'] or ''}\n     {c['linkedin_url']}", file=sys.stderr)
        return 2
    if st == "planned":
        print("Planned calls (nothing spent):")
        for x in res["plan"]:
            print(f"  {x['step']:<14} {x['tool']:<40} {x['note']}")
        return 0
    rec = res["record"]
    print(json.dumps(rec, indent=1, ensure_ascii=False) if a.json else card(rec))
    print(f"\nSaved {res['path']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
