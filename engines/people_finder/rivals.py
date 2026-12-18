"""Customers of the competitors: companies that already pay for the category.

For each competitor it gathers evidence of who its customers are:
  - its own customers and case-study pages (about US$0.00025 a page); for a competitor you name,
    every case study linked from them too;
  - web searches for its case studies and for news of companies choosing it (about US$0.0004 each);
  - PredictLeads' record of websites that name it as a vendor (US$0.04 a competitor; noisy);
  - for a competitor you name: LinkedIn people outside it who list it on their profile, with the
    buyer titles (US$0.025 for 25), each confirmed by reading the profile (about US$0.0025 each).
Claude reads the page and search evidence and keeps the companies that are customers, with how
we know. Press citing a competitor's data ("according to Placer.ai") doesn't count.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

import core
import leads as L
import llm
import seller

CONN = 0.04
SERP = 0.003
PROFILE = 0.0025
CUST_RX = re.compile(r"(?i)customer|case-?stud|stories|story|success|clients|testimonial|proof|results|spotlight")

CUSTOMERS_SCHEMA = {"type": "object", "properties": {"customers": {"type": "array", "items": {
    "type": "object", "properties": {
        "name": {"type": "string"}, "domain": {"type": "string"},
        "evidence": {"type": "string", "enum": ["case study", "logo or quote", "news", "names it as a vendor", "other"]},
        "source": {"type": "string", "description": "The page URL the evidence came from, if any."}},
    "required": ["name", "evidence"]}}}, "required": ["customers"]}
CUSTOMERS_SYSTEM = ("You extract the customers of a company from evidence: its own pages, search results and a list of websites "
                    "that name it as a vendor. A customer pays for or uses its product. Leave out investors, partners, "
                    "resellers, data suppliers, integrations, event organisers, the company itself and its competitors. "
                    "Leave out media and analysts that only quote or cite its data ('according to X data'): citing is not "
                    "buying. Leave out names you can't tie to this company. Give each customer's web domain when you know "
                    "it. Answer in the JSON schema.")


def competitors(icp: dict, n: int = 6) -> list[dict]:
    out = []
    for c in icp.get("competitors") or []:
        d = seller.domain_of(c.get("domain"))
        if d and all(x["domain"] != d for x in out):
            out.append({"name": c["name"], "domain": d})
    return out[:n]


def name_rx(comp: dict) -> re.Pattern:
    words = [w for w in re.split(r"[\s.\-]+", comp["name"].lower()) if w]
    alts = {r"[\s.\-]?".join(map(re.escape, words)), re.escape(comp["domain"])}
    return re.compile(r"(?i)\b(" + "|".join(sorted(alts, key=len, reverse=True)) + r")\b")


# ---------------------------------------------------------------- evidence
def _serp(t: core.Treg, q: str) -> list[dict]:
    d = t.call("web_search", "treg.google.serp.organic", body={"q": q, "num": 20}, est=SERP)
    o = (d or {}).get("output") or {}
    return [{"title": r.get("title"), "snippet": r.get("snippet") or r.get("description"), "url": r.get("url") or r.get("link")}
            for r in o.get("results") or o.get("organic") or []]


def _links(page: dict, domain: str) -> list[str]:
    out = []
    for x in ((page.get("parse") or {}).get("links") or {}).get("internal") or []:
        h = ((x.get("href") if isinstance(x, dict) else x) or "").split("#")[0].split("?")[0].rstrip("/")
        host = core.host_of(h)
        if h and (host == domain or host.endswith("." + domain)) and h not in out:
            out.append(h)
    return out


def _path(u: str) -> str:
    return u.split(core.host_of(u), 1)[-1]


def site_pages(t: core.Treg, comp: dict, deep: bool) -> list[dict]:
    """Its homepage and customer pages; when deep, every case study they link to (up to 15)."""
    if not deep:
        return seller.read_site(t, comp["domain"], 3)
    d = comp["domain"]
    home = seller._scrape(t, f"https://{d}", links=True) or seller._scrape(t, f"https://www.{d}", links=True)
    if not home:
        return []
    pages = [{"url": home.get("final_url") or f"https://{d}", "kind": "home", "text": seller._clean_md(home["markdown"])[:7000]}]
    idx = sorted({h for h in _links(home, d) if CUST_RX.search(_path(h)) and not re.search(r"(?i)/blog/.+", _path(h))},
                 key=lambda h: (h.count("/"), len(h)))[:3]
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(lambda u: (u, seller._scrape(t, u, links=True)), idx))
    details = []
    for u, pg in got:
        if not pg:
            continue
        pages.append({"url": u, "kind": "customers", "text": seller._clean_md(pg["markdown"])[:40000]})
        for h in _links(pg, d):
            if h not in idx and h not in details and CUST_RX.search(_path(h)) and _path(h).count("/") >= 2 and \
                    any(_path(h).startswith(_path(i)) or CUST_RX.search(_path(h).split("/")[1]) for i in idx):
                details.append(h)
    with ThreadPoolExecutor(4) as ex:
        for u, pg in ex.map(lambda u: (u, seller._scrape(t, u)), details[:15]):
            if pg:
                pages.append({"url": u, "kind": "case study", "text": seller._clean_md(pg["markdown"])[:2500]})
    return pages


def _vendor_links(t: core.Treg, domain: str) -> list[str]:
    """Websites that list the competitor as a vendor: likely its customers."""
    d = t.call("connections", "predictleads.companies.connections",
               query={"company_id_or_domain": domain, "limit": "300"}, est=CONN)
    inc = {i["id"]: ((i.get("attributes") or {}).get("domain") or "").lower() for i in (d or {}).get("included") or []}
    out = []
    for x in (d or {}).get("data") or []:
        a = x.get("attributes") or {}
        if a.get("category") != "vendor":
            continue
        rel = x.get("relationships") or {}
        doms = [inc.get(((rel.get(k) or {}).get("data") or {}).get("id"), "") for k in ("company1", "company2")]
        other = [x for x in doms if x and x != domain]
        src = core.host_of(a.get("source_url") or "").removeprefix("www.")
        if other and (not src or src == other[0] or src.endswith("." + other[0])):
            out.append(other[0])
    return list(dict.fromkeys(out))


def evidence(t: core.Treg, comp: dict, connections: bool, deep: bool = False) -> dict:
    n, d = comp["name"], comp["domain"]
    qs = [f"site:{d} case study OR customer story", f"\"{n}\" selects OR partners OR chooses OR \"case study\" -site:{d}"]
    if deep:
        qs += [f"site:{d} testimonial OR \"success story\" OR webinar customer", f"\"{n}\" customer OR client -site:{d} -\"according to\"",
               f"\"partnership with {n}\" OR \"partnered with {n}\" OR \"teamed up with {n}\"", f"\"using {n}\" OR \"uses {n}\" -site:{d}"]
    with ThreadPoolExecutor(4) as ex:
        f_pages = ex.submit(site_pages, t, comp, deep)
        f_serp = [ex.submit(_serp, t, q) for q in qs]
        f_conn = ex.submit(_vendor_links, t, d) if connections else None
        pages = f_pages.result()
        serp, seen = [], set()
        for f in f_serp:
            for r in f.result():
                if r["url"] not in seen:
                    seen.add(r["url"])
                    serp.append(r)
        conn = f_conn.result() if f_conn else []
    return {**comp, "pages": pages, "serp": serp, "vendor_links": conn}


def extract(ev: dict, fresh: bool = False) -> list[dict]:
    parts = [f"Company: {ev['name']} ({ev['domain']})"]
    for p in ev["pages"]:
        if p["kind"] != "page" or CUST_RX.search(p["url"]):
            parts.append(f"\n=== PAGE {p['url']} ===\n{p['text']}")
    if ev["serp"]:
        parts.append("\n=== Search results ===\n" + "\n".join(f"- {r['title']} | {r.get('snippet') or ''} | {r['url']}"
                                                         for r in ev["serp"][:80]))
    if ev["vendor_links"]:
        parts.append("\n=== Websites that name it as a vendor (often small or unrelated; keep only real organisations) ===\n"
                     + ", ".join(ev["vendor_links"][:150]))
    ans = llm.ask("\n".join(parts)[:120000], CUSTOMERS_SCHEMA, CUSTOMERS_SYSTEM, fresh=fresh)
    out = []
    for c in ans.get("customers") or []:
        c["domain"] = seller.domain_of(c.get("domain"))
        c["competitor"] = ev["name"]
        out.append(c)
    return out


# ---------------------------------------------------------------- people who use it
def _snippet(text: str, m: re.Match) -> str:
    s = text[max(0, m.start() - 70):m.end() + 70]
    return re.sub(r"\s+", " ", re.sub(r"\\[nrt]", " ", s)).strip(" .,;")


def _strip(o):
    """Drop the parts of a profile that only repeat where someone worked (skills' positions, 'associated with')."""
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in ("positions", "associatedWith", "companyName",
                                                                    "companyLinkedinUrl", "companyUniversalName", "logo")}
    if isinstance(o, list):
        return [_strip(x) for x in o]
    return o


def users(t: core.Treg, comp: dict, titles: list[str], pages: int = 4, verify: int = 100) -> tuple[list[dict], int]:
    """People outside the competitor who name it on their LinkedIn profile, in buyer roles. Each is
    confirmed by reading the profile: 'uses' when the profile mentions it, 'alumni' when they worked there."""
    q = {"search": f"\"{comp['name']}\"", "currentJobTitles": ",".join(dict.fromkeys(re.sub(r"[,;]", " ", x).strip() for x in titles))[:2000]}
    if comp.get("linkedin_id"):
        q["excludeCurrentCompanies"] = comp["linkedin_id"]

    def page(p):
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query={**q, "page": str(p)}, est=0.03)
        return ((d or {}).get("pagination") or {}).get("totalElements"), (d or {}).get("elements") or []

    rows, total = [], None
    with ThreadPoolExecutor(3) as ex:
        for tot, els in ex.map(page, range(1, pages + 1)):
            total = total or tot
            rows += [r for r in (L.lead_row(e, f"names {comp['name']} on LinkedIn") for e in els) if r]
    rows = list({r["id"]: r for r in rows}.values())
    rx, slug = name_rx(comp), (core.slug_of(comp.get("linkedin_url") or "") or "").lower()

    def check(r):
        qd = core.profile_query(r)
        d = t.call("verify", "harvestapi.linkedin.user.profile", query=qd, est=PROFILE) if qd else None
        el = (d or {}).get("element") or {}
        if not el:
            return
        r["checked"] = True
        loc = el.get("location") or {}
        r["location"] = (loc.get("linkedinText") if isinstance(loc, dict) else loc) or r.get("location")
        if el.get("linkedinUrl"):
            r["public_url"] = core.clean_url(el["linkedinUrl"])
        there, other = [], []
        for x in el.get("experience") or []:
            at = rx.search(x.get("companyName") or "") or (slug and slug in (x.get("companyLinkedinUrl") or "").lower())
            (there if at else other).append(x)
        if there:
            yrs = sorted({str((x.get(k) or {}).get("year")) for x in there for k in ("startDate", "endDate") if (x.get(k) or {}).get("year")})
            r["competitor_use"] = "alumni"
            r["competitor_note"] = f"Worked at {comp['name']}" + (f" ({yrs[0]}–{yrs[-1]})" if len(yrs) > 1 else f" ({yrs[0]})" if yrs else "")
        rest = _strip({k: v for k, v in el.items() if k != "experience"})
        text = json.dumps(rest, ensure_ascii=False) + " " + json.dumps(_strip(other), ensure_ascii=False)
        m = rx.search(text)
        if m:
            before = text[max(0, m.start() - 40):m.start()].lower()
            if re.search(r"(@|\bat|\bwith|\bjoined|\bformerly|\bpreviously|\bex-?)\s*$", before) or re.search(r"served as|worked at", before):
                r["competitor_use"] = r.get("competitor_use") or "alumni"
                r["competitor_note"] = r.get("competitor_note") or f"Worked at {comp['name']} (from their profile text)"
            else:
                r["competitor_use"] = "uses"
                r["competitor_note"] = f"Names {comp['name']} on their profile: “…{_snippet(text, m)}…”"

    todo = rows[:verify]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(check, todo))
    for r in rows:
        r["competitor"] = comp["name"]
    return [r for r in todo if r.get("competitor_use")], total or 0


def customers_of(t: core.Treg, comps: list[dict], connections_for: int = 3, fresh: bool = False, deep: bool = False,
                 titles: list[str] = (), user_pages: int = 4, verify: int = 100) -> tuple[list[dict], list[dict], list[dict]]:
    """(customers, summary per competitor, people who use or used it)."""
    with ThreadPoolExecutor(3) as ex:
        evs = list(ex.map(lambda ic: evidence(t, ic[1], ic[0] < connections_for, deep), enumerate(comps)))
        f_users = [ex.submit(users, t, c, list(titles), user_pages, verify) for c in comps] if deep and titles else []
        found = list(ex.map(lambda e: extract(e, fresh), evs))
        us = [f.result() for f in f_users]
    people = [r for rs, _ in us for r in rs]
    summary = []
    for i, (e, f) in enumerate(zip(evs, found)):
        s = {"name": e["name"], "domain": e["domain"], "pages": len(e["pages"]),
             "case_studies": sum(1 for p in e["pages"] if p["kind"] == "case study"), "search_results": len(e["serp"]),
             "vendor_links": len(e["vendor_links"]), "customers": len(f)}
        if us:
            rs, tot = us[i]
            s.update({"linkedin_matches": tot, "users": sum(1 for r in rs if r["competitor_use"] == "uses"),
                      "alumni": sum(1 for r in rs if r["competitor_use"] == "alumni")})
        summary.append(s)
    return [c for f in found for c in f], summary, people
