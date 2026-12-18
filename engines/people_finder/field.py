"""People in a field, or more people like an example profile.

Two ways in:
  "urban analysts in the United States"          everyone who works in a field, and how many there are
  "like https://www.linkedin.com/in/<someone>"   more people like one example

A field: Claude writes what the field is: the titles people in it hold, the broad titles they also hold, phrases on
their profiles, look-alikes to leave out (Urban Outfitters is not urban analytics), descriptions for a semantic search,
and research topics. Then:
  1. LinkedIn lead search on the field's titles in the place (US$0.025 for 25). Its total says how many hold them.
  2. LinkedIn lead search on the broad titles, keeping profiles that use the field's phrases: a "Data Analyst" who
     does urban analytics.
  3. Exa and Parallel people search from the descriptions (about US$0.03 for 25; US$0.005 for 100): people whose
     titles no filter would guess, with their work and education history.
  4. Researchers: recent papers in the field from OpenAlex (free), and their authors.
Claude checks every person: in the field, near it, or not.

Like a profile: the example's LinkedIn profile is read (about US$0.004). Claude writes what makes them who they are at
work: the job and its title variants, years of experience, skills, the kind of employer, education. Then the same
searches, plus people in similar roles at their employer, people who held such roles there before, and the
"people also viewed" list on the profile. Claude rates each person's likeness to the example, 0-3, saying what is the
same and what differs; the closest whose history isn't known yet are read to confirm (about US$0.002 each).

Professional information only: titles, employers, education, skills, papers.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import accounts as A
import core
import leads as L
import llm
import product as P
import prospect as ps
import seller

NAME = "field"
TITLE = "Field and lookalikes"
EXAMPLES = ["urban analysts in the United States", "like https://www.linkedin.com/in/example-person",
            "urban data scientists in London, 100 people"]
HINT = ("Name a field or role, and a place, to find the people who work in it, practitioners and researchers, and how many "
        "there are. Or paste someone's LinkedIn profile to find more people like them; add a place or words such as "
        "\"more senior\" or \"in consulting\" to steer it. Say \"200 people\" for a longer list.")
BUDGET = 0.5
LI_RX = re.compile(r"(?i)\b(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/([A-Za-z0-9\-_%]+)/?")
ISO = {"united states": "US", "usa": "US", "us": "US", "united kingdom": "GB", "uk": "GB", "india": "IN", "canada": "CA",
       "singapore": "SG", "australia": "AU", "germany": "DE", "france": "FR", "indonesia": "ID", "malaysia": "MY",
       "japan": "JP", "united arab emirates": "AE", "uae": "AE", "netherlands": "NL", "spain": "ES", "italy": "IT",
       "ireland": "IE", "brazil": "BR", "mexico": "MX", "china": "CN", "south africa": "ZA", "new zealand": "NZ"}
FILLER = re.compile(r"(?i)\b(find|get|show|list|me|us|all|every(one|body)?|the|people|persons?|profiles?|folks|who|that|are|"
                    r"is|work(s|ing)?|in|on|at|field|domain|space|area|please|such|this|these|those|them|of)\b")


# ---------------------------------------------------------------- the brief
def _tidy(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[,;]+", " ", s)).strip(" .-")


def parse(text: str) -> dict:
    text = text or ""
    m = LI_RX.search(text)
    example, rest = None, text
    if m:
        example = f"https://www.linkedin.com/in/{m.group(1)}"
        rest = rest[:m.start()] + " , " + rest[m.end():]
    n = re.search(r"(?i)\b(\d{2,4})\s+(?:people|persons|profiles|results|names|of them)\b", rest)
    count = int(n.group(1)) if n else 50
    if n:
        rest = rest[:n.start()] + " , " + rest[n.end():]
    low = rest.lower()
    acad = None
    if re.search(r"\b(no|without|skip|exclude|not)\s+(academics?|researchers?)\b", low):
        acad = False
    elif re.search(r"\b(academics?|researchers?|professors?|scholars?)\b", low):
        acad = True
    rest = re.sub(r"(?i)\b(?:(?:no|without|skip|exclude|not|with|and|plus|including)\s+)?(academics?|researchers?|professors?|scholars?)\b",
                  " , ", rest)
    q = ps.parse_query(rest) if rest.strip(" ,.") else {}
    places = q.get("places") or []
    words = rest
    for p in places:
        words = re.sub(rf"(?i)\b(?:(?:in|across|from|based in|around)\s+)?(?:the\s+)?{re.escape(p)}\b", " , ", words)
    if example:
        steer = re.sub(r"(?i)\b(find|get|show|me|more\s+(?=(people|profiles|like|such)\b)|people|profiles|like|similar\s+to|"
                       r"such|this|these|him|her|them)\b", " ", words)
        return {"mode": "like", "example": example, "steer": _tidy(steer) or None, "field": None, "places": places,
                "count": max(10, min(count, 500)), "academics": acad, "text": text}
    field = _tidy(FILLER.sub(" ", words))
    return {"mode": "field", "example": None, "steer": None, "field": field or None, "places": places,
            "count": max(10, min(count, 500)), "academics": acad, "text": text}


def reading(f: dict, b: dict | None = None) -> list[list[str]]:
    out = []
    if f["mode"] == "like":
        out.append(["Like", f["example"]])
        if b:
            out.append(["Who they are", b.get("summary") or "-"])
        if f.get("steer"):
            out.append(["Steer", f["steer"]])
        out.append(["Where", ", ".join(f.get("places") or []) or ((b or {}).get("country") or "where they work")])
    else:
        out.append(["Field", (b or {}).get("name") or f.get("field") or "-"])
        if b:
            out.append(["What they do", b.get("what") or "-"])
        out.append(["Where", ", ".join(f.get("places") or []) or "anywhere"])
    out.append(["How many", f"up to {f.get('count', 50)}"])
    acad = f.get("academics")
    out.append(["Researchers", "yes" if acad else "no" if acad is False else "if the field has them"])
    return out


# ---------------------------------------------------------------- Claude's description
_ARR = lambda d: {"type": "array", "items": {"type": "string"}, "description": d}
FIELD_SCHEMA = {"type": "object", "properties": {
    "name": {"type": "string", "description": "The field, short."},
    "what": {"type": "string", "description": "What people in it do, one plain sentence."},
    "titles": _ARR("8-15 LinkedIn job titles for the role or field as named, and its close variants, most common first."),
    "wider_titles": _ARR("10-20 titles in the wider discipline around it (e.g. planners around urban analysts), not repeating "
                         "the first list."),
    "generic_titles": _ARR("5-10 broad titles people in the field often hold instead (e.g. Data Analyst, Planner)."),
    "phrases": _ARR("3-6 short phrases (1-3 words) specific to the field as named, found on its people's profiles, e.g. "
                    "'urban analytics'; not the wider discipline's ('urban planning')."),
    "exclude_titles": _ARR("Titles that share words with the field's titles but are not the field."),
    "exclude_companies": _ARR("Companies whose names share words with the field but are not it (e.g. Urban Outfitters)."),
    "descriptions": _ARR("2-3 one-sentence descriptions of such people for a semantic people search, naming the place if given."),
    "employer_types": _ARR("The kinds of employer."),
    "research_queries": _ARR("6-12 short paper searches (2-5 words) for research in the field; empty if it has no research "
                             "community.")},
    "required": ["name", "what", "titles", "wider_titles", "generic_titles", "phrases", "exclude_titles", "exclude_companies",
                 "descriptions", "employer_types", "research_queries"]}
FIELD_SYSTEM = ("You know how people describe their work on LinkedIn. Describe the field in the JSON schema. Titles are real "
                "LinkedIn titles. Phrases and searches are short; long ones find nothing.")
PERSONA_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string", "description": "Who they are at work, one sentence, without their name."},
    "name": {"type": "string", "description": "Their field, short."},
    "what": {"type": "string", "description": "What they do, one sentence."},
    "titles": _ARR("10-20 titles of people doing the same job, their own current title first."),
    "generic_titles": _ARR("4-8 broad titles people doing this job also hold."),
    "phrases": _ARR("3-6 short phrases (1-3 words) from their profile that define their work."),
    "experience_ids": {"type": "array", "items": {"type": "string", "enum": ["1", "2", "3", "4", "5"]},
                       "description": "LinkedIn years-of-experience bands for someone like them: their own and the one on "
                                      "either side. 1 under 1 year, 2 1-2 years, 3 3-5, 4 6-10, 5 over 10."},
    "traits": _ARR("3-6 things that make someone alike: the job, the kind of employer, skills, education, seniority."),
    "descriptions": _ARR("2-3 one-sentence descriptions of people like them for a semantic people search, naming the place."),
    "country": {"type": "string", "description": "The country they work in."},
    "industries": _ARR("1-3 LinkedIn industries of employers like theirs, copied exactly from the list given."),
    "exclude_companies": _ARR("Companies to leave out, if any (e.g. namesakes)."),
    "academic": {"type": "boolean", "description": "Whether they work in research or university teaching."},
    "research_queries": _ARR("6-10 short paper searches for their research; empty if they are not a researcher.")},
    "required": ["summary", "name", "what", "titles", "generic_titles", "phrases", "experience_ids", "traits", "descriptions",
                 "country", "industries", "exclude_companies", "academic", "research_queries"]}
PERSONA_SYSTEM = ("You read a LinkedIn profile and describe the person at work so that others like them can be found. Use only "
                  "professional facts: jobs, employers, education, skills, place. Answer in the JSON schema.")


def profile_text(el: dict) -> str:
    loc = el.get("location") or {}
    parts = [f"Headline: {el.get('headline') or ''}",
             f"Location: {(loc.get('linkedinText') if isinstance(loc, dict) else loc) or ''}"]
    if el.get("about"):
        parts.append("About: " + re.sub(r"\s+", " ", el["about"])[:1200])
    for x in (el.get("experience") or [])[:8]:
        when = x.get("period") or x.get("duration") or ""
        parts.append(f"Job: {x.get('position') or ''} at {x.get('companyName') or ''} ({when}) "
                     + re.sub(r"\s+", " ", x.get("description") or "")[:160])
    for x in (el.get("education") or [])[:4]:
        parts.append(f"Education: {x.get('degree') or ''} {x.get('fieldOfStudy') or ''}, {x.get('schoolName') or ''} "
                     f"({x.get('period') or ''})")
    sk = [s.get("name") for s in el.get("skills") or [] if isinstance(s, dict) and s.get("name")][:25]
    if sk:
        parts.append("Skills: " + ", ".join(sk))
    return "\n".join(p for p in parts if p.strip())


# ---------------------------------------------------------------- sources
def _slug_url(u: str | None) -> str | None:
    m = LI_RX.search(u or "")
    return f"https://www.linkedin.com/in/{m.group(1)}" if m else None


def li_titles(t, titles, geo, pages, source, exp_ids=None, exclude_titles=None, **extra):
    q = {"currentJobTitles": ",".join(dict.fromkeys(re.sub(r"[,;]", " ", x).strip() for x in titles if x))[:2000]}
    if geo:
        q["geoIds"] = ",".join(g["geoId"] for g in geo)
    if exp_ids:
        q["yearsOfExperienceIds"] = ",".join(exp_ids)
    if exclude_titles:
        q["excludeCurrentJobTitles"] = ",".join(re.sub(r"[,;]", " ", x) for x in exclude_titles)[:2000]
    q.update({k: v for k, v in extra.items() if v})
    rows, total = L.lead_pages(t, q, pages, source)
    return rows, total, q


def li_phrases(t, phrases, generic, geo, pages, source):
    ph = [p.strip() for p in phrases if p and 2 < len(p.strip()) <= 40][:5]
    if not ph or not generic:
        return [], None, None
    q = {"search": " OR ".join(f"\"{p}\"" for p in ph),
         "currentJobTitles": ",".join(re.sub(r"[,;]", " ", x) for x in generic)[:2000]}
    if geo:
        q["geoIds"] = ",".join(g["geoId"] for g in geo)
    rows, total = L.lead_pages(t, q, pages, source)
    for r in rows:
        r["_phrase"] = True
    return rows, total, q


def exa(t, descriptions, n_each) -> list[dict]:
    def one(desc):
        d = t.call("semantic", "exa.people.search", body={"query": desc, "category": "people", "numResults": n_each,
                                                            "includeDomains": ["linkedin.com"]}, est=0.007 + 0.001 * n_each)
        return desc, ((d or {}).get("results") or [])
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, descriptions[:3]))
    rows = []
    for desc, items in res:
        for e in items:
            url = _slug_url(e.get("url"))
            if not url:
                continue
            p = ((e.get("entities") or [{}])[0] or {}).get("properties") or {}
            wh = p.get("workHistory") or []
            cur = next((w for w in wh if not (w.get("dates") or {}).get("to")), wh[0] if wh else {})
            hist = "; ".join(f"{w.get('title')} at {(w.get('company') or {}).get('name')} "
                             f"({((w.get('dates') or {}).get('from') or '')[:4]}-{((w.get('dates') or {}).get('to') or '')[:4]})"
                             for w in wh[:4])
            edu = "; ".join(f"{x.get('degree') or ''}, {(x.get('institution') or {}).get('name') or ''}"
                            for x in (p.get("educationHistory") or [])[:2])
            r = core.new_row(name=p.get("name") or e.get("title"), url=url, title=cur.get("title"),
                             company=(cur.get("company") or {}).get("name"), location=p.get("location"))
            r["subtitle"] = " at ".join(x for x in [r["title"], r["company"]] if x)
            r.update({"source": "Exa", "from_filters": False, "public_url": url,
                      "history": " | ".join(x for x in [hist, edu] if x)})
            rows.append(r)
    return rows


def parallel(t, objective, n=100) -> list[dict]:
    d = t.call("semantic", "parallel.people.search", body={"entity_type": "people", "objective": objective,
                                                             "match_limit": max(5, min(n, 100))}, est=0.006)
    rows = []
    for e in (d or {}).get("entities") or []:
        url = _slug_url(e.get("url"))
        if not url:
            continue
        desc = re.sub(r"\s+", " ", e.get("description") or "")
        title = re.search(r"Title:\s*([^|]+)", desc)
        comp = re.search(r"Company Name:\s*([^|]+)", desc)
        r = core.new_row(name=e.get("name"), url=url, title=title.group(1).strip() if title else None,
                         company=comp.group(1).strip() if comp and comp.group(1).strip() else None)
        r["subtitle"] = " at ".join(x for x in [r["title"], r["company"]] if x) or desc[:120]
        r.update({"source": "Parallel", "from_filters": False, "public_url": url,
                  "history": re.sub(r"(Connection|Follower) Count: \d+ \|?", "", desc)[:400]})
        rows.append(r)
    return rows


def also_viewed(el: dict) -> list[dict]:
    rows = []
    for x in el.get("moreProfiles") or []:
        url = _slug_url(x.get("linkedinUrl")) or (f"https://www.linkedin.com/in/{x['publicIdentifier']}" if x.get("publicIdentifier") else None)
        if not url:
            continue
        r = L.social_row(" ".join(v for v in [x.get("firstName"), x.get("lastName")] if v), url,
                         re.sub(r"\s+", " ", x.get("position") or ""), "LinkedIn's people also viewed")
        rows.append(r)
    return rows


# ---------------------------------------------------------------- judging
FIT_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "place": {"type": "string", "enum": ["core", "near", "no"]},
                                     "fit": {"type": "integer", "minimum": 0, "maximum": 3},
                                     "reason": {"type": "string", "description": "At most 12 plain words."}},
    "required": ["n", "place", "fit", "reason"]}}}, "required": ["items"]}
FIT_SYSTEM = ("For each person, say whether they work in this field. core: their work is squarely in it; near: next to it, "
              "or it is one part of their job; no: another field, a namesake (a company or title that only shares a word), "
              "a recruiter, or a student who hasn't worked in it. fit 3: clearly in the field now; 2: likely; 1: weak; 0: no. "
              "Judge from title, employer, headline and history. Answer in the JSON schema, by number.")
SIM_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "sim": {"type": "integer", "minimum": 0, "maximum": 3},
                                     "same": {"type": "string", "description": "What is alike, at most 10 words."},
                                     "differs": {"type": "string", "description": "What differs, at most 10 words; empty if nothing."}},
    "required": ["n", "sim", "same", "differs"]}}}, "required": ["items"]}
SIM_SYSTEM = ("Rate how alike each person is to the example at work: the same kind of job, kind of employer, skills, "
              "seniority and education. 3: very alike, they could swap jobs; 2: alike on the main points; 1: some overlap; "
              "0: not alike (another job, a namesake, a vendor or recruiter). Honour what the user asks for when steering. "
              "Answer in the JSON schema, by number.")


def _line(i, r):
    bits = [r.get("subtitle") or " at ".join(x for x in [r.get("title"), r.get("company")] if x) or "?",
            r.get("location") or "?", (r.get("history") or r.get("evidence_text") or "")[:300]]
    return f"{i}. " + " | ".join(bits)


def judge_field(rows, b, fresh):
    head = f"Field: {b['name']}: {b['what']}\nTypical titles: {', '.join(b['titles'][:15])}"

    def one(batch):
        ans = llm.ask(f"{head}\n\nPeople:\n" + "\n".join(_line(i, r) for i, r in enumerate(batch, 1)), FIT_SCHEMA, FIT_SYSTEM,
                      fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(in_field=it["place"], fit=it["fit"], fit_reason=it["reason"].strip().rstrip("."))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [rows[i:i + 60] for i in range(0, len(rows), 60)]))


def judge_like(rows, b, example_text, steer, fresh):
    head = (f"The example: {b['summary']}\nWhat makes someone alike: {'; '.join(b['traits'])}\n"
            + (f"The user also asks for: {steer}\n" if steer else "") + f"\nThe example's profile:\n{example_text[:1800]}")

    def one(batch):
        ans = llm.ask(f"{head}\n\nPeople:\n" + "\n".join(_line(i, r) for i, r in enumerate(batch, 1)), SIM_SCHEMA, SIM_SYSTEM,
                      fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(sim=it["sim"], same=it["same"].strip().rstrip("."),
                                          differs=(it.get("differs") or "").strip().rstrip("."))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [rows[i:i + 50] for i in range(0, len(rows), 50)]))


# ---------------------------------------------------------------- merging, place, ranking
def merge(rows: list[dict]) -> list[dict]:
    """One row a person: the same LinkedIn URL, or the same name and employer, across sources."""
    out, by_id, by_name = [], {}, {}
    rank = {"lead search": 0, "Exa": 1, "Parallel": 2}
    for r in sorted(rows, key=lambda r: rank.get(r.get("source"), 3)):
        nm, co = core.norm(r.get("name")), core.norm(r.get("company"))[:14]
        hit = by_id.get(r["id"])
        if not hit and nm:
            for o in by_name.get(nm, []):
                oco = core.norm(o.get("company"))[:14]
                if not co or not oco or co == oco:
                    hit = o
                    break
        if not hit:
            r["sources"] = [r.get("source")]
            by_id[r["id"]] = r
            by_name.setdefault(nm, []).append(r)
            out.append(r)
            continue
        if r.get("source") not in hit["sources"]:
            hit["sources"].append(r.get("source"))
        for k in ("history", "public_url", "location", "title", "company", "evidence_text"):
            hit[k] = hit.get(k) or r.get(k)
        if r.get("_phrase"):
            hit["_phrase"] = True
        if "linkedin.com/in/AC" in (hit.get("url") or "") and r.get("public_url"):
            hit["public_url"] = r["public_url"]
    return out


COUNTRIES = set(ISO) | {"england", "scotland", "wales", "northern ireland", "pakistan", "bangladesh", "sri lanka", "nepal",
                        "nigeria", "kenya", "egypt", "ghana", "ethiopia", "morocco", "saudi arabia", "qatar", "kuwait", "oman",
                        "bahrain", "israel", "turkey", "türkiye", "iran", "iraq", "jordan", "lebanon", "russia", "ukraine",
                        "poland", "czechia", "czech republic", "austria", "switzerland", "belgium", "portugal", "greece",
                        "sweden", "norway", "denmark", "finland", "romania", "hungary", "argentina", "chile", "colombia",
                        "peru", "venezuela", "philippines", "vietnam", "thailand", "south korea", "korea", "taiwan",
                        "hong kong", "hong kong sar", "china", "india", "indonesia", "malaysia", "singapore", "japan"}


def out_of_place(loc: str | None, places: list[str], terms: list[str]) -> bool:
    """Only a location that names a country outside the place counts as outside; 'Columbus, Ohio Metropolitan Area'
    names none and stays in."""
    parts = [core.norm(p) for p in (loc or "").split(",") if p.strip()]
    if not parts or not places:
        return False
    last = parts[-1]
    if last not in COUNTRIES:
        return False
    if any(core.norm(p) in ISO for p in places):
        return ISO.get(last) not in {ISO[core.norm(p)] for p in places if core.norm(p) in ISO}
    return core.in_place(loc, terms) is False


def summarise(m: list[dict]) -> dict:
    def top(vals, n=8):
        return [[k, c] for k, c in Counter(v for v in vals if v).most_common(n)]
    city = lambda loc: (loc or "").split(",")[0].replace("Greater ", "").replace(" Metropolitan Area", "").replace(" Area", "").strip()
    return {"titles": top(re.sub(r"\s+", " ", (r.get("title") or "")).strip() for r in m),
            "employers": top(r.get("company") for r in m), "places": top(city(r.get("location")) for r in m)}


# ---------------------------------------------------------------- the run
def run(text: str | None = None, brief: dict | None = None, budget: float = BUDGET, count: int | None = None,
        fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    if count:
        f["count"] = max(10, min(int(count), 500))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    llm.usage.update(calls=0, cached=0, usd=0.0)
    notes, stats = [], {}
    res = {"specialist": NAME, "text": f.get("text"), "brief": f, "rows": [], "generated_at": core.now_utc()}

    def done(status, b=None):
        res.update(status=status, reading=reading(f, b), notes=notes, stats=stats, cost=t.cost(), field=b)
        res["cost"]["claude_usd"] = round(llm.usage["usd"], 4)
        return res

    if f["mode"] == "field" and not f.get("field"):
        notes.append("Name a field or role (\"urban analysts\"), or paste a LinkedIn profile to find people like them.")
        return done("error")
    if not llm.available():
        notes.append("This needs the `claude` command (Claude Code), which isn't installed here.")
        return done("error")
    like = f["mode"] == "like"
    el, example_text = {}, ""
    if like:
        d = t.call("verify", "harvestapi.linkedin.user.profile", query=core.profile_query({"url": f["example"]}), est=0.005)
        el = (d or {}).get("element") or {}
        if dry_run:
            return done("planned")
        if not el:
            notes.append(f"Couldn't read the example profile {f['example']}.")
            return done("error")
        example_text = profile_text(el)
    elif dry_run:
        return done("planned")
    try:
        if like:
            extra = f"\n\nThe user wants people like this, and adds: {f['steer']}" if f.get("steer") else ""
            places = f" They want people in: {', '.join(f['places'])}." if f.get("places") else ""
            labels = sorted({r["label"] for r in seller.industries()})
            b = llm.ask(example_text + extra + places + "\n\nLinkedIn industry list (copy labels exactly):\n" + "; ".join(labels),
                        PERSONA_SCHEMA, PERSONA_SYSTEM, fresh=fresh)
            b["industry_ids"] = [i for i, _ in seller.industry_ids(b.get("industries") or [])]
        else:
            where = f" in {', '.join(f['places'])}" if f.get("places") else ""
            b = llm.ask(f"The field: {f['field']}{where}", FIELD_SCHEMA, FIELD_SYSTEM, fresh=fresh)
    except llm.LLMError as e:
        notes.append(f"Claude didn't answer: {e}.")
        return done("error")
    places = list(f.get("places") or []) or ([b["country"]] if like and b.get("country") else [])
    geo = ps.resolve_places(t, {"places": places[:3]}) if places else []
    terms = core.place_terms(places, [g.get("title") or "" for g in geo])
    countries = [ISO[p.lower()] for p in places if p.lower() in ISO]
    want = f["count"]
    pages = max(1, min(math.ceil(want * 1.6 / 25), 20))
    acad = f.get("academics")
    acad = (b.get("academic") or False) if acad is None and like else (bool(b.get("research_queries")) if acad is None else acad)
    if like:
        notes.append(f"Read the example. Claude's reading: {b['summary']} Alike means: {'; '.join(b['traits'])}.")

    # gather
    state = {}
    with ThreadPoolExecutor(6) as ex:
        ind = ",".join(b.get("industry_ids") or []) if like else None
        jobs = {"titles": ex.submit(li_titles, t, b["titles"], geo, pages, "lead search",
                                    b.get("experience_ids") if like else None, b.get("exclude_titles"), industryIds=ind),
                **({"wider": ex.submit(li_titles, t, b["wider_titles"], geo, max(1, pages // 3), "lead search", None,
                                       b.get("exclude_titles"))} if not like and b.get("wider_titles") else {}),
                "phrases": ex.submit(li_phrases, t, b.get("phrases") or [], b.get("generic_titles") or [], geo,
                                     max(1, pages // 3), "lead search"),
                "exa": ex.submit(exa, t, b.get("descriptions") or [], min(50, max(15, want // 2))),
                "parallel": ex.submit(parallel, t, (b.get("descriptions") or [b["what"]])[0], min(100, want * 2))}
        if like:
            cur = next(iter(el.get("experience") or []), {}) or {}
            cid = cur.get("companyId") or (re.search(r"/company/(\d+)", cur.get("companyLinkedinUrl") or "") or [None, None])[1]
            if cid:
                jobs["colleagues"] = ex.submit(li_titles, t, b["titles"], [], 1, f"in a similar role at {cur.get('companyName')}",
                                               None, None, currentCompanies=cid)
                jobs["alumni"] = ex.submit(li_titles, t, b["titles"], [], 1, f"did similar work at {cur.get('companyName')}",
                                           None, None, pastCompanies=cid, excludeCurrentCompanies=cid)
        if acad:
            bb = {"product": b["name"], "what": b["what"], "jobs": [], "research_queries": b.get("research_queries") or [],
                  "data_terms": []}
            jobs["researchers"] = ex.submit(P.academics, t, bb, countries, min(40, max(10, want // 3)), fresh, 3, b["name"])
        got = {}
        for k, fut in jobs.items():
            try:
                got[k] = fut.result()
            except llm.LLMError as e:
                notes.append(f"{k}: Claude didn't answer ({e}).")
    rows = []
    sizes = {}
    for k in ("titles", "wider", "phrases", "colleagues", "alumni"):
        if k in got:
            rs, total, q = got[k]
            rows += rs
            sizes[k] = total
            if k == "titles":
                state = {"q": q, "next_page": pages + 1}
    for k in ("exa", "parallel"):
        rows += got.get(k) or []
    if like:
        rows += also_viewed(el)
    res_sub = None
    if "researchers" in got:
        rr, res_sub = got["researchers"]
        for r in rr:
            r["source"] = "OpenAlex"
        rows += rr
    by_src = Counter(r.get("source") for r in rows)
    me = core.norm(" ".join(x for x in [el.get("firstName"), el.get("lastName")] if x)) if like else None
    rows = [r for r in merge(rows) if not (me and core.norm(r.get("name")) == me)]

    # judge
    try:
        if like:
            judge_like(rows, b, example_text, f.get("steer"), fresh)
            # read the closest people whose history we don't have yet, and judge them again on it
            close = sorted([r for r in rows if (r.get("sim") or 0) >= 2 and not r.get("history") and r.get("source") != "OpenAlex"],
                           key=lambda r: -(r.get("sim") or 0))[:min(40, want)]
            if close:
                def read(r):
                    d = t.call("verify", "harvestapi.linkedin.user.profile", query=core.profile_query(r), est=0.005)
                    e2 = (d or {}).get("element") or {}
                    if e2:
                        r["history"] = profile_text(e2)[:700]
                        loc = e2.get("location") or {}
                        r["location"] = (loc.get("linkedinText") if isinstance(loc, dict) else loc) or r.get("location")
                        r["public_url"] = core.clean_url(e2.get("linkedinUrl")) or r.get("public_url")
                        r["checked"] = True
                with ThreadPoolExecutor(4) as ex:
                    list(ex.map(read, close))
                judge_like([r for r in close if r.get("checked")], b, example_text, f.get("steer"), fresh)
        else:
            judge_field(rows, b, fresh)
    except llm.LLMError as e:
        notes.append(f"Claude didn't check the people: {e}.")

    # rank and explain
    exc = [c for c in b.get("exclude_companies") or [] if len(c) >= 3]
    exc_rx = re.compile(r"(?i)(?<![\w-])(" + "|".join(re.escape(c) for c in exc) + r")(?![\w-])") if exc else None
    for r in rows:
        score = (r.get("sim") if like else r.get("fit"))
        r["score"] = ({3: 60, 2: 40, 1: 12}.get(score, 0) + 8 * (len(r.get("sources") or []) - 1) + (5 if r.get("checked") else 0)
                      + (10 if r.get("source") == "OpenAlex" and any(s["kind"] == "published" for s in r["signals"]) else 0)
                      + (r.get("score") or 0) // 10)
        if like:
            r["why"] = " · ".join(x for x in [f"Alike: {r['same']}" if r.get("same") else None,
                                              f"differs: {r['differs']}" if r.get("differs") else None,
                                              "found by " + ", ".join(s for s in r.get("sources") or [] if s)] if x)
        else:
            r["why"] = " · ".join(x for x in [r.get("fit_reason"), core.why_line(r, 2) or None,
                                              "found by " + ", ".join(s for s in r.get("sources") or [] if s)] if x)
        co = r.get("company") or ""
        r["group"] = "researcher" if r.get("source") == "OpenAlex" else (
            "same employer" if (r.get("source") or "").startswith(("in a similar role at", "did similar work at")) else "practitioner")
        if exc_rx and co and exc_rx.search(co):
            r["why_not"] = f"a namesake: works at {exc_rx.search(co).group(1)}"
        elif like and r.get("sim") is not None and r["sim"] < 2:
            r["why_not"] = f"not alike enough: {r.get('differs') or r.get('same') or 'few points in common'}"
        elif not like and r.get("fit") is not None and r["fit"] < 2:
            r["why_not"] = f"{'near the field' if r.get('in_field') == 'near' else 'not in the field'}: {r.get('fit_reason') or ''}".rstrip(": ")
        elif r.get("source") != "OpenAlex" and out_of_place(r.get("location"), places, terms):
            r["why_not"] = f"outside {', '.join(places)}: {r.get('location')}"
        r["match"] = not r.get("why_not")
    whys = {id(r): r["why"] for r in rows}
    core.finish(rows)
    for r in rows:
        r["why"] = whys[id(r)]
    qualify = sum(1 for r in rows if r["match"])
    quota = {"researcher": min(25, max(10, want // 3))}
    n, per_emp = Counter(), Counter()
    for r in rows:
        if not r["match"]:
            continue
        g = "researcher" if r["group"] == "researcher" else "people"
        emp = core.norm(r.get("company"))
        if like and emp and per_emp[emp] >= 3:
            r["match"], r["why_not"] = False, f"already 3 from {r.get('company')}"
            continue
        n[g] += 1
        per_emp[emp] += 1
        if n[g] > quota.get(r["group"], want):
            r["match"], r["why_not"] = False, f"beyond the {quota.get(r['group'], want)} asked for"
    rows.sort(key=lambda r: (not r["match"], -(r.get("score") or 0)))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    m = [r for r in rows if r["match"]]

    # notes
    srcs = ", ".join(f"{k} {v}" for k, v in by_src.most_common())
    where = f" in {', '.join(places)}" if places else ""
    if sizes.get("titles"):
        notes.append(f"Size: LinkedIn shows about {sizes['titles']:,} people{where} with "
                     + ("titles like the example's" + (" in their industries" if b.get("industry_ids") else "") if like
                        else f"the field's own titles ({', '.join(b['titles'][:4])}...)")
                     + (f"; about {sizes['wider']:,} more in the wider discipline ({', '.join(b['wider_titles'][:3])}...)"
                        if sizes.get("wider") else "")
                     + (f"; and about {sizes['phrases']:,} with broad titles whose profiles say "
                        + " or ".join(chr(34) + p + chr(34) for p in (b.get("phrases") or [])[:3]) if sizes.get("phrases") else "")
                     + ". The list is the best of what was searched; ask for more people, or use Find more, to go further "
                     "(about US$0.025 for each 25 more).")
    notes.append(f"Found {len(rows)} people ({srcs}); Claude judged {qualify} "
                 + ("alike enough" if like else "in the field") + f"; showing {len(m)}"
                 + (" (at most 3 from one employer)" if like else "") + ".")
    if res_sub:
        notes.append(f"Researchers: {res_sub['queries']} searches of OpenAlex found {res_sub['papers']} recent papers; "
                     f"Claude judged {res_sub['relevant_papers']} in the field.")
    sm = summarise([r for r in m if r.get("source") != "OpenAlex"])
    if sm["employers"]:
        notes.append("Most common employers: " + ", ".join(f"{k} ({c})" for k, c in sm["employers"][:6]) + ".")
    res["rows"] = rows
    res["summary"] = sm
    res["state"] = {**state, "mode": f["mode"], "brief": b, "example_text": example_text[:2500], "places": places,
                    "terms": terms}
    stats.update({"found": len(rows), "matches": len(m), "size": sizes, "by_source": dict(by_src),
                  "by_group": dict(Counter(r["group"] for r in m))})
    return done("ok", b)


# ---------------------------------------------------------------- follow-up: more from the title search
def more(rec: dict, n: int = 25, budget: float | None = None) -> dict:
    """The next pages of the title search, judged like the first, added to the run."""
    st = rec.get("state") or {}
    if not st.get("q"):
        return {"added": 0, "note": "nothing to continue"}
    pages = max(1, math.ceil(n / 25))
    t = core.Treg(budget or pages * 0.03 + 0.01, core.OUT / "cache", False, False)
    rows = []
    for p in range(st["next_page"], st["next_page"] + pages):
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query={**st["q"], "page": str(p)}, est=0.03)
        rows += [r for r in (L.lead_row(e, "lead search") for e in (d or {}).get("elements") or []) if r]
    st["next_page"] += pages
    have = {r["id"] for r in rec["rows"]} | {(core.norm(r.get("name")), core.norm(r.get("company"))[:14]) for r in rec["rows"]}
    new = [r for r in rows if r["id"] not in have and (core.norm(r.get("name")), core.norm(r.get("company"))[:14]) not in have]
    for r in new:
        r["sources"] = ["lead search"]
    b = st["brief"]
    if new:
        if st["mode"] == "like":
            judge_like(new, b, st.get("example_text") or "", None, False)
        else:
            judge_field(new, b, False)
    like = st["mode"] == "like"
    for r in new:
        score = r.get("sim") if like else r.get("fit")
        r["score"] = {3: 60, 2: 40, 1: 12}.get(score, 0)
        r["why"] = (f"Alike: {r.get('same')}" + (f" · differs: {r['differs']}" if r.get("differs") else "")) if like else (r.get("fit_reason") or "")
        if score is not None and score < 2:
            r["why_not"] = ("not alike enough: " + (r.get("differs") or "")) if like else ("not in the field: " + (r.get("fit_reason") or ""))
        elif out_of_place(r.get("location"), st.get("places") or [], st.get("terms") or []):
            r["why_not"] = f"outside {', '.join(st.get('places') or [])}"
        r["match"] = not r.get("why_not")
        r["group"] = "practitioner"
    rec["rows"] += new
    rec["rows"].sort(key=lambda r: (not r["match"], -(r.get("score") or 0)))
    for i, r in enumerate(rec["rows"], 1):
        r["rank"] = i
    rec["stats"]["found"] = len(rec["rows"])
    rec["stats"]["matches"] = sum(1 for r in rec["rows"] if r["match"])
    rec["cost"] = core.merge_cost(rec.get("cost"), t)
    return {"added": len(new), "matched": sum(1 for r in new if r["match"]), "usd": round(t.spent, 5)}


EXPORT_EXTRA = ["group", "sources", "in_field", "fit", "fit_reason", "sim", "same", "differs", "history", "career_stage",
                "h_index", "papers", "orcid", "company_domain", "public_url"]
FOLLOW_UPS = {"more": {"label": "Find more", "each": 0.0013, "run": lambda rec, n=25, budget=None: more(rec, n, budget)},
              "emails": {"label": "Find work emails", "each": 0.05,
                         "run": lambda rec, n=10, budget=None: L.find_emails(rec, n, budget)}}
