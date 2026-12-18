#!/usr/bin/env python3
"""Job-seeker finder: people looking for work, by role, place and experience.

  jobseekers.py "marketing people in Bangalore looking for jobs, max 3 years experience"
  jobseekers.py "product designers in London open to work" --count 50 --budget 0.3

LinkedIn search has no open-to-work filter, so the finder looks where job
seekers say so themselves:

  1. Headlines. It searches the phrases they put there ("seeking
     opportunities", "aspiring", "fresher", ...) with the role and place, and
     keeps people whose headline says they're looking and names the role.
     About US$0.0001 a person.
  2. Posts. It searches LinkedIn posts from the last 30 days in which someone
     says they're looking ("I'm open to work", "#opentowork") for the role.
     These are the freshest signals; the place is then checked on the profile.
  3. Profiles. It reads profiles (about US$0.002 each) to check the
     open-to-work badge, the real years of experience and the place.

Then it checks itself: a random sample of the matches it judged only from the
headline is read in full, and the share that still fits gives an estimate of
how many of all the matches are real.
"""
from __future__ import annotations

import random
import re
from concurrent.futures import ThreadPoolExecutor

import core
import prospect as ps

NAME = "jobseekers"
TITLE = "Job seekers"
EXAMPLES = [
    "marketing people in Bangalore looking for jobs, max 3 years experience",
    "product designers in London open to work",
    "data analysts in Texas looking for new roles",
    "freshers in Mumbai looking for sales jobs",
]
HINT = ("Name the role, the place and, if it matters, the most years of experience. It searches the headlines and posts "
        "job seekers write, reads profiles to check experience and place, then checks a random sample of the rest to say how many are real.")
BUDGET = 0.25
PROFILE = 0.0025  # what reading one profile costs, with a margin
MIN_SAMPLE = 8    # fewer profiles than this can't say how many matches are real
POST_PHRASES = ["open to work", "looking for opportunities", "#opentowork"]
FIRST_PERSON = re.compile(
    r"(?i)(\bi\s*(?:am|'m|’m)\s+(?:currently\s+|now\s+|actively\s+)*(?:looking|seeking|open|available|exploring|searching)"
    r"|#opentowork|\bopen\s+to\s+(?:work|new\s+(?:roles?|opportunities|positions))"
    r"|\bseeking\s+(?:new\s+|my\s+next\s+)?(?:opportunit|roles?\b|a\s+(?:new\s+)?(?:role|job|position))"
    r"|\blooking\s+for\s+(?:my\s+next|new|a\s+new|a)\s+(?:opportunit|role|job|position|challenge)"
    r"|\b(?:i\s+was|i've\s+been|i\s+have\s+been)\s+(?:laid\s+off|let\s+go|impacted\s+by))")
RECRUITER = re.compile(r"(?i)\b(recruit\w*|talent\s+acquisition|headhunt\w*|staffing|placements?|hr\s+(?:manager|executive|"
                       r"generalist|recruiter)|we(?:'re|\s+are)\s+hiring|#hiring|now\s+hiring|job\s+alert|vacanc\w+)\b")


def parse(text: str) -> dict:
    f = ps.parse_query(text)
    f["open_to_work"] = True
    return f


def reading(f: dict, geo: list[dict] | None = None) -> list[list[str]]:
    geo = geo if geo is not None else [{"title": p} for p in f.get("places") or []]
    r = [x for x in ps.reading(f, "sweep", geo) if x[0] not in ("Signals",)]
    r.insert(len(r) - 1, ["Looking for work", "badge, headline or a post from the last 30 days"])
    return r


# ---------------------------------------------------------------- sources
def seeker_posts(t: core.Treg, f: dict, sup: set) -> list[dict]:
    """People who posted in the last 30 days that they're looking, for this role."""
    role = ps.role_regex(f)
    kw = (f.get("keywords") or "").strip()
    place = (f.get("places") or [None])[0]

    def one(phrase):
        # the place goes in the text: LinkedIn's author-keyword filter returns nothing once a place is in it
        q = {"search": " ".join(x for x in [kw, phrase, place] if x), "postedLimit": "month", "page": "1"}
        return phrase, (t.call("posts", "harvestapi.linkedin.post.search", query=q) or {}).get("elements") or []

    out = {}
    with ThreadPoolExecutor(3) as ex:
        for phrase, els in ex.map(one, POST_PHRASES):
            for e in els:
                a = e.get("author") or {}
                if a.get("type") != "profile" or not a.get("publicIdentifier"):
                    continue
                text, hl = e.get("content") or "", a.get("info") or ""
                if RECRUITER.search(hl) or RECRUITER.search(text[:400]) or not FIRST_PERSON.search(text):
                    continue
                if role and not (role.search(hl) or role.search(text)):
                    continue
                url = "https://www.linkedin.com/in/" + a["publicIdentifier"]
                if core.suppressed(sup, url, a.get("name")):
                    continue
                date = ((e.get("postedAt") or {}).get("date") or "")[:10]
                k = url.lower()
                if k in out and (out[k]["post_date"] or "") >= date:
                    continue
                out[k] = {"name": a.get("name"), "headline": hl, "linkedin_url": url, "location": None,
                          "open_to_work_evidence": "post", "matched_phrase": f"post: {phrase}",
                          "post_url": core.clean_url(e.get("linkedinUrl")), "post_date": date,
                          "post_text": re.sub(r"\s+", " ", text).strip()[:280],
                          "role_in_headline": True, "experience_hint": ps.experience_hint(hl), "source": "post"}
    return list(out.values())


# ---------------------------------------------------------------- judging
def judge(rows: list[dict], f: dict, terms: list[str]) -> None:
    """Why each row is or isn't a match; then the common row fields and a score."""
    ps.finalize(rows, f)
    for r in rows:
        why = [w for w in (r.get("why_not") or "").split("; ") if w]
        if terms:
            ok = core.in_place(r.get("location"), terms)
            r["place_ok"] = ok
            if ok is False:
                why.append(f"lives in {r['location']}")
            elif ok is None:
                why.append("place not checked yet")
        r["why_not"] = "; ".join(why)
        r["unconfirmed"] = bool(why)
        to_common(r, f)


def to_common(r: dict, f: dict) -> None:
    r.update({"url": r["linkedin_url"], "platform": "linkedin", "subtitle": r.get("headline"),
              "id": core.row_key(r["linkedin_url"])})
    r.setdefault("title", None)
    r.setdefault("company", None)
    for k, v in core.ROW.items():
        r.setdefault(k, list(v) if isinstance(v, list) else v)
    r["signals"] = []
    ev = r.get("open_to_work_evidence")
    if r.get("open_to_work"):
        core.add_signal(r, "open_to_work", "Open to work (LinkedIn badge)", strength="high")
    if r.get("post_date"):
        core.add_signal(r, "post", f"Posted that they're looking, {core.nice_date(r['post_date'])}", r["post_date"],
                        r.get("post_url"), "high")
    if ev == "headline":
        core.add_signal(r, "headline", "Says so in their headline", strength="medium")
    elif ev == "headline: aspiring or fresher":
        core.add_signal(r, "headline", "Aspiring or fresher, by headline", strength="low")
    if r.get("years_experience") is not None:
        core.add_signal(r, "experience", f"{r['years_experience']:g} years since first job (checked)", strength="medium")
    elif r.get("experience_hint") == "junior" and f.get("experience_max") is not None:
        core.add_signal(r, "experience", "Junior, by headline", strength="low")
    s = {"LinkedIn badge": 30, "post": 30, "headline": 20, "headline: aspiring or fresher": 10}.get(ev, 0)
    if r.get("open_to_work") and ev != "LinkedIn badge":
        s += 15
    if r.get("post_date"):
        age = core.age_days(r["post_date"]) or 30
        s += 15 if age <= 7 else 8 if age <= 14 else 3
    if f.get("experience_max") is not None:
        s += 20 if r.get("years_experience") is not None and not r.get("over_experience") else 8 if r.get("experience_hint") == "junior" else 0
    s += 10 if r.get("role_in_headline") else 0
    s += 5 if r.get("place_ok") else 0
    r["score"] = s
    r["why_not"] = r.get("why_not") or ""


def needs_check(r: dict, f: dict, terms: list[str]) -> bool:
    if r.get("checked") or not r.get("open_to_work_evidence") or r.get("role_in_headline") is False:
        return False
    if f.get("experience_max") is not None and r.get("experience_hint") == "senior":
        return False
    return (terms and r.get("place_ok") is None) or f.get("experience_max") is not None


def audit(t: core.Treg, rows: list[dict], f: dict, terms: list[str], n: int) -> dict | None:
    """Read a random sample of the matches judged only from what search showed. The share that
    still fits says how far to trust the rest."""
    pool = [r for r in rows if r.get("match") and not r.get("checked")]
    if not pool or n <= 0:
        return None
    sample = random.Random(len(rows) * 7919).sample(pool, min(n, len(pool), int(t.left / PROFILE)))
    if not sample:
        return None
    ps.verify(t, sample, f)
    judge(rows, f, terms)
    core.finish(rows)
    read = [r for r in sample if r.get("checked")]
    held = [r for r in read if r.get("match")]
    for r in sample:
        r["audited"] = True
    return {"sampled": len(read), "held": len(held), "precision": round(len(held) / len(read), 2) if read else None,
            "failed_on": sorted({w for r in read if not r.get("match") for w in r["why_not"].split("; ") if w})}


def stats(rows: list[dict], aud: dict | None) -> dict:
    m = [r for r in rows if r.get("match")]
    checked = [r for r in m if r.get("checked")]
    st = {"found": len(rows), "matches": len(m), "checked_matches": len(checked),
          "by_evidence": {}}
    for r in m:
        k = r.get("open_to_work_evidence") or "none"
        st["by_evidence"][k] = st["by_evidence"].get(k, 0) + 1
    if aud and aud.get("precision") is not None:
        st["audit"] = aud
        if aud["sampled"] >= MIN_SAMPLE:
            unchecked = len(m) - len(checked)
            lo, hi = core.wilson(aud["held"], aud["sampled"])
            st["estimated_real"] = int(round(len(checked) + aud["precision"] * unchecked))
            st["estimated_range"] = [int(len(checked) + lo * unchecked), int(round(len(checked) + hi * unchecked))]
    return st


# ---------------------------------------------------------------- run
def run(text: str | None = None, brief: dict | None = None, budget: float = 0.5, count: int | None = None,
        audit_n: int = 10, posts: bool = True, fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    f["text"] = f.get("text") or text or ""
    f["open_to_work"] = True
    if count:
        f["count"] = count
    f["count"] = max(1, min(int(f.get("count") or 25), ps.MAX_COUNT))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    sup = core.load_suppression()
    geo = ps.resolve_places(t, f)
    terms = core.place_terms(f.get("places") or [], [g["title"] for g in geo])
    notes = []
    if not (f.get("keywords") or f.get("functions")):
        notes.append("No role named, so this finds job seekers of every kind. Name a role (\"marketing\", \"designers\") to narrow it.")
    if f.get("places") and not geo and not dry_run:
        notes.append("Could not match the place on LinkedIn; searched everywhere.")
    if len(geo) > 1:
        notes.append(f"The headline search takes one place; used {geo[0]['title']}.")

    rows, total, next_page, hidden = ps.seeker_sweep(t, f, geo[:1], 1, f["count"], sup)
    for r in rows:
        r["source"] = "headline search"
    notes.append("Searched headlines for the phrases job seekers use (" + ", ".join(f"'{p}'" for p in ps.SEEKER_PHRASES) + ").")
    if posts:
        by = {(core.slug_of(r["linkedin_url"]) or "").lower(): r for r in rows}
        got = seeker_posts(t, f, sup)
        added = 0
        for p in got:
            r = by.get((core.slug_of(p["linkedin_url"]) or "").lower())
            if r:
                r.update({k: p[k] for k in ("post_url", "post_date", "post_text")})
                r["open_to_work_evidence"] = "post" if r.get("open_to_work_evidence") != "LinkedIn badge" else r["open_to_work_evidence"]
            else:
                rows.append(p)
                added += 1
        notes.append(f"Searched LinkedIn posts from the last 30 days: {len(got)} people said they're looking, {added} not already found.")

    judge(rows, f, terms)
    reserve = audit_n * PROFILE
    todo = [r for r in rows if needs_check(r, f, terms)]
    free, todo = core.split_cached(t, todo)
    if free and not dry_run:
        ps.verify(t, free, f)  # read before, within 30 days: no charge
    todo.sort(key=lambda r: (r.get("source") != "post", r.get("experience_hint") != "junior"))
    n = max(0, int((t.left - reserve) / PROFILE)) if not dry_run else 0
    if todo and n:
        ps.verify(t, todo[:n], f)
    judge(rows, f, terms)
    if free or todo:
        notes.append(f"Checked {len(free) + min(n, len(todo))} of {len(free) + len(todo)} profiles that needed it (experience or place): "
                     f"{len(free)} already read before, at no charge, {min(n, len(todo))} new at about US${PROFILE:.4f} each."
                     + (" \"Check more\" reads the rest." if len(todo) > n else ""))
    core.finish(rows)
    aud = None if dry_run else audit(t, rows, f, terms, audit_n)
    st = stats(rows, aud)
    if aud and aud.get("precision") is not None:
        if aud["sampled"] >= MIN_SAMPLE:
            notes.append(f"Self-check: read {aud['sampled']} random matches that had not been checked; {aud['held']} still fit "
                         f"({aud['precision']:.0%}). Estimated real matches: {st['estimated_real']} "
                         f"(likely {st['estimated_range'][0]}–{st['estimated_range'][1]}) of {st['matches']}."
                         + (f" The misses: {', '.join(aud['failed_on'][:3])}." if aud["failed_on"] else ""))
        else:
            notes.append(f"Self-check: only {aud['sampled']} unchecked matches could be read within the budget, too few to estimate "
                         f"how many are real ({aud['held']} of {aud['sampled']} still fit). Raise the budget for a real check.")
    res = {"specialist": NAME, "status": "planned" if dry_run else "ok", "text": f["text"], "brief": f,
           "reading": reading(f, geo), "notes": notes, "rows": rows, "stats": st, "total": total,
           "next_page": next_page, "suppressed": hidden, "generated_at": core.now_utc(), "cost": t.cost()}
    return res


def check_more(rec: dict, n: int = 20, budget: float | None = None) -> dict:
    """Read the next n profiles that still need checking in a saved run."""
    f = rec["brief"]
    t = core.Treg(budget or n * PROFILE + 0.005, core.OUT / "cache", False, False)
    terms = core.place_terms(f.get("places") or [], [x[1] for x in rec.get("reading") or [] if x[0] == "Place"])
    todo = [r for r in rec["rows"] if needs_check(r, f, terms)]
    free, todo = core.split_cached(t, todo)
    if free:
        ps.verify(t, free, f)
    todo.sort(key=lambda r: (not r.get("match") and r.get("why_not") not in ("place not checked yet",), r.get("experience_hint") != "junior"))
    if todo:
        ps.verify(t, todo[:n], f)
    judge(rec["rows"], f, terms)
    core.finish(rec["rows"])
    rec["stats"] = stats(rec["rows"], (rec.get("stats") or {}).get("audit"))
    rec["cost"] = core.merge_cost(rec.get("cost"), t)
    return {"checked": min(n, len(todo)), "left": max(0, len(todo) - n), "usd": round(t.spent, 5)}


EXPORT_EXTRA = ["open_to_work_evidence", "years_experience", "experience_basis", "headline", "matched_phrase",
                "post_date", "post_url", "post_text", "profile_title", "profile_company", "linkedin_url", "source"]
FOLLOW_UPS = {"check": {"label": "Check more profiles", "each": PROFILE, "run": check_more}}
