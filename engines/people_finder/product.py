"""Product users: who would use a product, from its page.

Give it the product's page and, if you like, a country: "https://propheus.com/digital-atlas, United States".
It reads the page and up to five pages it links to (about US$0.00025 a page); Claude says what the product does,
who uses it and for what, and which research it serves. Then four kinds of people:
  1. Practitioners who already work with AI assistants: LinkedIn lead search for the product's user titles with a
     word on the profile that shows AI use (MCP, Claude, LLM, AI agents; US$0.025 for 25); each profile is read to
     confirm the word is there (about US$0.002 each).
  2. People posting about the job with AI on LinkedIn in the last three months, and commenters on the busiest posts
     (US$0.004 a search).
  3. Builders: developers with public code for the same job, found by web search on GitHub; their GitHub profiles
     (about US$0.002 each).
  4. Academics: recent papers on the product's research topics from OpenAlex (free), their authors, and the
     commercial data they used (SafeGraph, Advan, foot traffic), which the product could stand in for.
Claude checks everyone: who they are (practitioner, builder, academic, vendor) and how likely they'd use it, 0-3.
Professional information only: titles, employers, institutions, papers, public code.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import core
import leads as L
import accounts as A
import llm
import prospect as ps
import seller

NAME = "product"
TITLE = "Product users"
EXAMPLES = ["https://propheus.com/digital-atlas, United States", "https://propheus.com/digital-atlas, academics only",
            "acme.com/api, builders and practitioners, 30 each"]
HINT = ("Give a product's page, and a country if it only works in some. It finds practitioners who already work with AI "
        "assistants, people posting about the job, developers building the same thing, and academics publishing on it. "
        "Say \"academics only\", \"builders\" or \"30 each\" to narrow it.")
BUDGET = 0.5
AUDIENCES = ["practitioners", "posts", "builders", "academics"]
AUD_LABEL = {"practitioners": "practitioner using AI", "posts": "posting about it", "builders": "builder",
             "academics": "academic"}
KINDS = ["practitioner", "builder", "academic", "vendor", "other"]
URL_RX = re.compile(r"(?i)\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(/[^\s,;\"'<>]*)?")
OPENALEX = "https://api.openalex.org"
OA_CACHE = core.OUT / "cache" / "openalex"


# ---------------------------------------------------------------- the brief
def parse(text: str) -> dict:
    m = URL_RX.search(text or "")
    url = None
    rest = text or ""
    if m:
        url = "https://" + m.group(1).lower() + (m.group(2) or "").rstrip("/.")
        rest = rest[:m.start()] + " , " + rest[m.end():]
    n = re.search(r"(?i)\b(\d{1,3})\s+(?:each|per\s+(?:group|kind|audience))\b", rest)
    each = int(n.group(1)) if n else 25
    if n:
        rest = rest[:n.start()] + " " + rest[n.end():]
    low = rest.lower()
    want = []
    if re.search(r"\b(leads?|buyers?|users?|practitioners?|customers?)\b", low):
        want += ["practitioners", "posts", "builders"]
    if re.search(r"\b(posts?|posting|talking|conversation)\b", low):
        want += ["posts"]
    if re.search(r"\b(builders?|developers?|devs?|engineers?|github)\b", low):
        want += ["builders"]
    if re.search(r"\b(academics?|researchers?|professors?|scholars?|universit(y|ies)|phd)\b", low):
        want += ["academics"]
    want = [a for a in AUDIENCES if a in want] or list(AUDIENCES)
    rest = re.sub(r"(?i)\b(only|and|also|find|me|who|may|might|would|use|its|it|the|mcp|leads?|academics?|researchers?|"
                  r"builders?|developers?|practitioners?|posts?|users?)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip(" ,.;")
    q = ps.parse_query(rest) if rest else {}
    return {"mode": "product", "url": url, "audiences": want, "each": max(5, min(each, 100)),
            "places": q.get("places") or [], "text": text}


def reading(f: dict, brief: dict | None = None) -> list[list[str]]:
    out = [["Product page", f.get("url") or "-"]]
    if brief:
        out.append(["The product", brief.get("what") or "-"])
    out.append(["Looking for", ", ".join(AUD_LABEL[a] for a in f.get("audiences") or AUDIENCES)])
    out.append(["Where", ", ".join(f.get("places") or []) or (", ".join((brief or {}).get("coverage") or []) or "anywhere")])
    out.append(["How many", f"up to {f.get('each', 25)} of each"])
    return out


# ---------------------------------------------------------------- 1. read the product
BRIEF_SCHEMA = {"type": "object", "properties": {
    "product": {"type": "string"},
    "company": {"type": "string", "description": "The company that makes it."},
    "vendors": {"type": "array", "items": {"type": "string"},
                "description": "10-20 companies that sell the same kind of product (competitors), by the name people use."},
    "what": {"type": "string", "description": "What it does, one plain sentence."},
    "interfaces": {"type": "array", "items": {"type": "string"}, "description": "How people use it: MCP, API, web app..."},
    "coverage": {"type": "array", "items": {"type": "string"}, "description": "Countries where its data is live today; leave out ones it calls planned, coming soon or in "
                                "progress. Empty if global."},
    "jobs": {"type": "array", "items": {"type": "string"}, "description": "5-10 questions or tasks people use it for."},
    "practitioner_titles": {"type": "array", "items": {"type": "string"},
                            "description": "10-20 job titles of people who would ask it those questions day to day. Titles specific "
                                           "to that work (e.g. site selection, real estate, GIS, market planning), not generic "
                                           "analytics, BI or IT titles."},
    "ai_words": {"type": "array", "items": {"type": "string"},
                 "description": "5-7 single words or short names that, on a LinkedIn profile, show someone works with AI "
                                "assistants or agents (e.g. MCP, Claude, LLM). Most telling first."},
    "post_queries": {"type": "array", "items": {"type": "string"},
                     "description": "6-8 short LinkedIn post searches (2-4 words) that find people discussing this job with "
                                    "AI assistants, agents or MCP, or the kind of data it gives."},
    "code_queries": {"type": "array", "items": {"type": "string"},
                     "description": "6-8 short web searches (2-4 words, no site: operator) that find code repositories for "
                                    "the same job, e.g. MCP servers, agents or notebooks that need this data."},
    "research_queries": {"type": "array", "items": {"type": "string"},
                         "description": "8-14 short paper searches (2-5 words) for academic research the product's data "
                                        "or tools would serve."},
    "data_terms": {"type": "array", "items": {"type": "string"},
                   "description": "6-12 names of datasets or data types researchers buy or license today that this "
                                  "product could stand in for (company datasets by name, e.g. SafeGraph)."},
    "fields": {"type": "array", "items": {"type": "string"}, "description": "Academic fields that would use it."},
    "not_users": {"type": "string", "description": "Who might look relevant but would not use it."}},
    "required": ["product", "company", "vendors", "what", "interfaces", "coverage", "jobs", "practitioner_titles", "ai_words", "post_queries",
                 "code_queries", "research_queries", "data_terms", "fields", "not_users"]}
BRIEF_SYSTEM = ("You read a product's web pages and describe who would use it, in the JSON schema. Be concrete. Titles are "
                "real LinkedIn job titles. Searches are short; long ones find nothing.")


def read_page(t: core.Treg, url: str, n: int = 5) -> list[dict]:
    home = seller._scrape(t, url, links=True)
    if not home:
        d = t.call("site", "treg.web.extract", body={"url": url}, est=0.01)
        text = ((d or {}).get("output") or {}).get("markdown") or ((d or {}).get("output") or {}).get("text")
        return [{"url": url, "text": seller._clean_md(text)[:12000]}] if text else []
    pages = [{"url": home.get("final_url") or url, "text": seller._clean_md(home["markdown"])[:12000]}]
    host = core.host_of(url)
    path = urllib.parse.urlparse(url).path.rstrip("/")
    links = ((home.get("parse") or {}).get("links") or {}).get("internal") or []
    hrefs = []
    for x in links:
        h = ((x.get("href") if isinstance(x, dict) else x) or "").split("#")[0].split("?")[0].rstrip("/")
        if not h or core.host_of(h) != host or h in hrefs or h.rstrip("/") == url.rstrip("/"):
            continue
        p = urllib.parse.urlparse(h).path
        if re.search(r"(?i)/(sign-?up|log-?in|pricing|legal|privacy|terms|careers|contact|blog/?$)", p):
            continue
        hrefs.append(h)
    # pages under the product's own path first, then ones that say how it is used
    rank = lambda h: (0 if path and urllib.parse.urlparse(h).path.startswith(path + "/") else
                      1 if re.search(r"(?i)mcp|api|docs|data|use-?case|research", h) else 2, h.count("/"), len(h))
    picks = [h for h in sorted(hrefs, key=rank) if rank(h)[0] < 2][:n]
    with ThreadPoolExecutor(4) as ex:
        for u, d in ex.map(lambda u: (u, seller._scrape(t, u)), picks):
            if d:
                pages.append({"url": u, "text": seller._clean_md(d["markdown"])[:5000]})
    return pages


def make_brief(pages: list[dict], extra: str, fresh: bool) -> dict:
    text = "\n".join(f"=== PAGE {p['url']} ===\n{p['text']}" for p in pages)
    if extra:
        text += f"\n=== The user adds ===\n{extra}"
    return llm.ask(text, BRIEF_SCHEMA, BRIEF_SYSTEM, fresh=fresh)


# ---------------------------------------------------------------- 2. practitioners who use AI
GENERIC = set("""a an and of the for to in at with senior sr junior jr associate assistant principal lead head chief officer
director manager management vice president vp svp evp avp executive specialist analyst consultant coordinator partner
founder owner global national regional business development strategy strategic operations data scientist engineer
product program project team group""".split())


def title_words(titles: list[str]) -> set[str]:
    """The words in the wanted titles that say what the work is: 'site', 'gis', 'real', 'estate', 'planning'."""
    return {w for x in titles for w in re.findall(r"[a-z]+", x.lower()) if w not in GENERIC and len(w) > 2} | \
        {w for x in titles for w in re.findall(r"\b[A-Z]{2,4}\b", x) for w in [w.lower()]}


AI_CTX = re.compile(r"(?i)\b(AI|agents?|agentic|LLMs?|servers?|protocol|Claude|GPT|ChatGPT|Copilot|Cursor|tools?|"
                    r"models?|automation|Anthropic|OpenAI|integrations?)\b")


def practitioners(t: core.Treg, b: dict, geo: list[dict], want: int) -> list[dict]:
    titles = ",".join(dict.fromkeys(re.sub(r"[,;]", " ", x).strip() for x in b["practitioner_titles"]))[:2000]
    words = [w for w in b.get("ai_words") or [] if 2 <= len(w) <= 30][:6] or ["MCP", "Claude", "LLM"]
    deep = 3 if want > 25 else 2
    jobs = [(w, p) for i, w in enumerate(words) for p in (range(1, deep + 1) if i < 3 else (1,))]

    def search_page(wp):
        w, p = wp
        q = {"search": f"\"{w}\"", "currentJobTitles": titles, "page": str(p)}
        if geo:
            q["geoIds"] = ",".join(g["geoId"] for g in geo)
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query=q, est=0.03)
        return w, ((d or {}).get("pagination") or {}).get("totalElements"), (d or {}).get("elements") or []

    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(search_page, jobs))
    tw = title_words(b["practitioner_titles"])
    rows, seen = [], set()
    for w, _, els in res:
        for e in els:
            r = L.lead_row(e, "lead search")
            if r and r["id"] not in seen and set(re.findall(r"[a-z]+", (r.get("title") or "").lower())) & tw:
                seen.add(r["id"])
                r["_word"] = w
                rows.append(r)
    rows = rows[:max(want * 3, 60)]
    rx = {w: re.compile(rf"(?i)(?<![\w-]){re.escape(w)}(?![\w-])") for w in words}

    def check(r):
        qd = core.profile_query(r)
        d = t.call("verify", "harvestapi.linkedin.user.profile", query=qd, est=0.003) if qd else None
        el = (d or {}).get("element") or {}
        if not el:
            return
        r["checked"] = True
        if el.get("linkedinUrl"):
            r["public_url"] = core.clean_url(el["linkedinUrl"])
        loc = el.get("location") or {}
        r["location"] = (loc.get("linkedinText") if isinstance(loc, dict) else loc) or r.get("location")
        text = " ".join(str(el.get(k) or "") for k in ("headline", "about"))
        text += " " + " ".join(f"{x.get('position') or ''} {x.get('description') or ''}" for x in (el.get("experience") or [])[:4])
        text += " " + " ".join(str((s or {}).get("name") or "") for s in el.get("skills") or [])
        for nm in (r.get("name") or "").split():
            if len(nm) > 2:
                text = re.sub(rf"\b{re.escape(nm)}\b", " ", text)
        for w, x in rx.items():
            m = next((m for m in x.finditer(text) if len(w) > 4 or AI_CTX.search(text[max(0, m.start() - 90):m.end() + 90])), None)
            if m:
                s = re.sub(r"\s+", " ", text[max(0, m.start() - 70):m.end() + 70]).strip()
                core.add_signal(r, "uses_ai", f"Names {w} on their profile: “…{s}…”", None, r.get("public_url") or r["url"], "high")
                r["evidence_text"] = s
                break

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(check, rows))
    out = [r for r in rows if any(s["kind"] == "uses_ai" for s in r["signals"])]
    for r in out:
        r["audience"] = "practitioners"
    return out


# ---------------------------------------------------------------- 3. posts
POST_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "rel": {"type": "integer", "minimum": 0, "maximum": 2}},
    "required": ["n", "rel"]}}}, "required": ["items"]}


def judge_posts(posts: list[tuple], b: dict, fresh: bool) -> None:
    def one(batch):
        lines = [f"{i}. " + re.sub(r"\s+", " ", e.get("content") or "")[:300] for i, (_, e) in enumerate(batch, 1)]
        ans = llm.ask(f"Product: {b['product']}: {b['what']}\nPeople use it for: {'; '.join(b['jobs'][:8])}\n\nPosts:\n"
                      + "\n".join(lines), POST_SCHEMA,
                      "For each LinkedIn post, is it about the work this product helps with? 2: yes, doing that work "
                      "(with AI, agents, MCP or data like the product's), or asking for such a tool; 1: loosely related; 0: "
                      "not (another topic, job ads, generic AI hype). Answer in the JSON schema, by number.", fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1][1]["_rel"] = it["rel"]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [posts[i:i + 50] for i in range(0, len(posts), 50)]))


def posters(t: core.Treg, b: dict, fresh: bool = False, engager_posts: int = 3) -> list[dict]:
    qs = (b.get("post_queries") or [])[:8]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: (q, t.call("posts", "harvestapi.linkedin.post.search",
                                                query={"search": q, "scrapePostedLimit": "3months", "sortBy": "relevance"},
                                                est=0.005)), qs))
    rows, posts, seen = [], [], set()
    for q, d in res:
        for e in (d or {}).get("elements") or []:
            if e.get("id") and e["id"] not in seen:
                seen.add(e["id"])
                posts.append((q, e))
    judge_posts(posts, b, fresh)
    for q, e in posts:
        a = e.get("author") or {}
        if (e.get("_rel") or 0) >= 1 and a.get("type") == "profile" and a.get("publicIdentifier"):
            r = L.social_row(a.get("name"), f"https://www.linkedin.com/in/{a['publicIdentifier']}", a.get("info"), "post author")
            date = ((e.get("postedAt") or {}).get("date") or "")[:10]
            snippet = re.sub(r"\s+", " ", e.get("content") or "").strip()
            core.add_signal(r, "posted", f"Posted about “{q}”, {core.nice_date(date)}", date, core.clean_url(e.get("linkedinUrl")),
                            "high" if e["_rel"] == 2 else "medium")
            r["evidence_text"] = snippet[:300]
            r["audience"] = "posts"
            rows.append(r)
    eng = sorted((x for x in posts if x[1].get("_rel") == 2 and ((x[1].get("engagement") or {}).get("comments") or 0) >= 3),
                 key=lambda x: -((x[1].get("engagement") or {}).get("comments") or 0))[:engager_posts]
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(lambda x: (x, t.call("comments", "harvestapi.linkedin.post.comments",
                                                 query={"post": core.clean_url(x[1]["linkedinUrl"])}, est=0.005)), eng))
    for (q, e), d in got:
        for c in (d or {}).get("elements") or []:
            a = c.get("actor") or {}
            if a.get("type") != "profile" or not a.get("linkedinUrl") or a.get("author") is True:
                continue
            r = L.social_row(a.get("name"), a["linkedinUrl"], a.get("position"), "commenter")
            date = (c.get("createdAt") or "")[:10]
            core.add_signal(r, "commented", f"Commented on a post about “{q}”, {core.nice_date(date)}", date,
                            core.clean_url(c.get("linkedinUrl") or e.get("linkedinUrl")), "medium")
            r["evidence_text"] = re.sub(r"\s+", " ", c.get("commentary") or "").strip()[:300]
            r["audience"] = "posts"
            rows.append(r)
    return rows


# ---------------------------------------------------------------- 4. builders
GH_RX = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]+)")
GH_SKIP = {"topics", "search", "orgs", "features", "marketplace", "sponsors", "collections", "apps", "about", "enterprise"}


def builders(t: core.Treg, b: dict, want: int) -> list[dict]:
    qs = [f"site:github.com {q}" for q in (b.get("code_queries") or [])[:8]]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: (q, t.call("web_search", "treg.google.serp.organic", body={"q": q, "num": 20}, est=0.003)), qs))
    repos = {}
    for q, d in res:
        o = (d or {}).get("output") or {}
        for x in o.get("results") or o.get("organic") or []:
            m = GH_RX.match(x.get("url") or x.get("link") or "")
            if not m or m.group(1).lower() in GH_SKIP:
                continue
            owner, repo = m.group(1), m.group(2).removesuffix(".git")
            repos.setdefault(owner, []).append({"repo": f"{owner}/{repo}", "title": x.get("title") or "",
                                                "snippet": x.get("snippet") or x.get("description") or "", "query": q})
    owners = sorted(repos, key=lambda o: -len(repos[o]))[:want]

    def prof(o):
        return o, t.call("github", "scrapecreators.x.v1-github-user", query={"handle": o}, est=0.003)

    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(prof, owners))
    rows = []
    for o, d in got:
        p = d or {}
        p = p.get("data") if isinstance(p.get("data"), dict) else p
        if (p.get("type") or "").lower() == "organization":
            kind = "organization"
        else:
            kind = "person"
        rs = repos[o]
        r = core.new_row(name=p.get("name") or o, url=f"https://github.com/{o}",
                         title=(p.get("bio") or "").strip()[:160] or None,
                         company=(p.get("company") or "").lstrip("@").strip() or None, location=p.get("location"))
        r["subtitle"] = " · ".join(x for x in [r["title"], r["company"]] if x)
        r.update({"source": "GitHub", "public_url": f"https://github.com/{o}", "website": p.get("blog") or None,
                  "followers": p.get("followers"), "audience": "builders", "github_kind": kind,
                  "evidence_text": "; ".join(f"{x['repo']}: {x['snippet'][:120]}" for x in rs[:3])})
        uniq = list(dict.fromkeys(x["repo"] for x in rs))
        core.add_signal(r, "builds", f"Public code: {', '.join(uniq[:3])}" + (f" (and {len(uniq) - 3} more)" if len(uniq) > 3 else ""),
                        None, f"https://github.com/{uniq[0]}", "high")
        rows.append(r)
    return rows


# ---------------------------------------------------------------- 5. academics
def _oa(path: str, params: dict) -> dict:
    """OpenAlex is free and open; answers are cached for 30 days."""
    url = f"{OPENALEX}/{path}?" + urllib.parse.urlencode(params)
    OA_CACHE.mkdir(parents=True, exist_ok=True)
    cp = OA_CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if cp.exists() and (core.dt.datetime.now().timestamp() - cp.stat().st_mtime) < 30 * 86400:
        return json.loads(cp.read_text())
    req = urllib.request.Request(url, headers={"User-Agent": "signals-people-finder/1.0"})
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                d = json.loads(resp.read().decode())
            cp.write_text(json.dumps(d))
            return d
        except Exception:  # noqa: BLE001 - a miss is fine, the run carries on
            continue
    return {}


def _abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = sorted((i, w) for w, idx in inv.items() for i in idx)
    return " ".join(w for _, w in pos)


PAPER_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "fit": {"type": "integer", "minimum": 0, "maximum": 2},
                                     "use": {"type": "string", "description": "What the product would give this research, at most 10 words; empty if fit 0."}},
    "required": ["n", "fit", "use"]}}}, "required": ["items"]}


def academics(t: core.Treg, b: dict, countries: list[str], want: int, fresh: bool, years: int = 3,
              field: str | None = None) -> list[dict]:
    """Authors of recent papers the product would serve; with field, authors of recent papers in that field."""
    since = f"{core.today().year - years + 1}-01-01"
    flt = f"from_publication_date:{since},type:article|preprint|book-chapter"
    if countries:
        flt += ",authorships.institutions.country_code:" + "|".join(c.lower() for c in countries)
    sel = "id,doi,title,publication_year,publication_date,authorships,cited_by_count,abstract_inverted_index,primary_location"
    qs = (b.get("research_queries") or [])[:14]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: (q, _oa("works", {"search": q, "filter": flt, "per-page": 40, "select": sel})), qs))
    works = {}
    for q, d in res:
        for w in d.get("results") or []:
            if w.get("id") and w["id"] not in works:
                w["_query"] = q
                works[w["id"]] = w
    ws = list(works.values())
    terms = [x for x in b.get("data_terms") or [] if x]
    data_rx = re.compile("|".join(rf"(?<![\w-]){re.escape(x)}(?![\w-])" for x in terms), re.I) if terms else None
    for w in ws:
        ab = _abstract(w.get("abstract_inverted_index"))
        w["_abstract"] = ab
        w["_data"] = sorted({m.group(0) for m in data_rx.finditer(f"{w.get('title') or ''} {ab}")}, key=str.lower) if data_rx else []

    def judge(batch):
        lines = [f"{i}. {w.get('title')} ({w.get('publication_year')}) | {w['_abstract'][:260]}" for i, w in enumerate(batch, 1)]
        if field:
            ans = llm.ask(f"Field: {field}: {b['what']}\n\nPapers:\n" + "\n".join(lines), PAPER_SCHEMA,
                          "For each paper, is it research in this field? 2: squarely in it; 1: partly (uses its methods or "
                          "data for another subject); 0: no. In 'use', say what part of the field it is. Answer in the JSON "
                          "schema, by number.", fresh=fresh)
        else:
            ans = llm.ask(f"Product: {b['product']}: {b['what']}\nIt answers: {'; '.join(b['jobs'][:8])}\n\nPapers:\n" + "\n".join(lines),
                          PAPER_SCHEMA, "For each paper, would its research use this product's data or tools? 2: directly, the "
                          "paper works on exactly what it provides; 1: plausibly, as one input; 0: no. Answer in the JSON "
                          "schema, by number.", fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(_fit=it["fit"], _use=it["use"].strip().rstrip("."))

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(judge, [ws[i:i + 60] for i in range(0, len(ws), 60)]))
    good = [w for w in ws if (w.get("_fit") or 0) >= 1]
    by = defaultdict(lambda: {"works": [], "inst": Counter(), "corr": 0, "name": None})
    for w in good:
        aus = w.get("authorships") or []
        for k, a in enumerate(aus):
            au = a.get("author") or {}
            if not au.get("id"):
                continue
            insts = [i for i in a.get("institutions") or []]
            if countries and not any((i.get("country_code") or "").upper() in countries for i in insts):
                continue
            x = by[au["id"]]
            x["name"] = au.get("display_name")
            x["orcid"] = au.get("orcid")
            x["works"].append(w)
            for i in insts:
                x["inst"][i.get("display_name")] += 1
                x.setdefault("inst_id", {})[i.get("display_name")] = i.get("id")
            if a.get("is_corresponding") or (k == len(aus) - 1 and len(aus) > 1):
                x["corr"] += 1

    def weight(x):
        return (sum(w["_fit"] for w in x["works"]) + 0.5 * x["corr"] + (1.5 if any(w["_data"] for w in x["works"]) else 0)
                + 0.3 * max(int(w.get("publication_year") or 0) - core.today().year + years for w in x["works"]))

    top, per_paper = [], Counter()
    for k, x in sorted(by.items(), key=lambda kv: -weight(kv[1])):
        lead = max(x["works"], key=lambda w: (w["_fit"], w.get("publication_date") or ""))["id"]
        if per_paper[lead] >= 2:
            continue
        per_paper[lead] += 1
        top.append((k, x))
        if len(top) >= want:
            break
    ids = [k.rsplit("/", 1)[-1] for k, _ in top]
    meta = {}
    for i in range(0, len(ids), 50):
        d = _oa("authors", {"filter": "openalex:" + "|".join(ids[i:i + 50]), "per-page": 50,
                            "select": "id,display_name,orcid,works_count,cited_by_count,summary_stats,last_known_institutions,topics"})
        for a in d.get("results") or []:
            meta[a["id"]] = a
    inst_ids = list(dict.fromkeys(i for _, x in top for i in (x.get("inst_id") or {}).values() if i))
    homes = {}
    for i in range(0, len(inst_ids), 50):
        d = _oa("institutions", {"filter": "openalex:" + "|".join(k.rsplit("/", 1)[-1] for k in inst_ids[i:i + 50]),
                                 "per-page": 50, "select": "id,display_name,homepage_url"})
        for it in d.get("results") or []:
            homes[it["id"]] = core.host_of(it.get("homepage_url") or "").removeprefix("www.") or None
    rows = []
    for aid, x in top:
        m = meta.get(aid) or {}
        inst = next(iter(m.get("last_known_institutions") or []), {}) or {}
        inst_name = (x["inst"].most_common(1)[0][0] if x["inst"] else None) or inst.get("display_name")
        h = (m.get("summary_stats") or {}).get("h_index")
        topics = [tp.get("display_name") for tp in (m.get("topics") or [])[:3] if tp.get("display_name")]
        r = core.new_row(name=m.get("display_name") or x["name"], url=aid.replace("https://openalex.org/", "https://openalex.org/authors/"),
                         title=", ".join(topics) or None, company=inst_name)
        stage = None if h is None else "senior researcher" if h >= 20 else "mid-career researcher" if h >= 8 else "early-career researcher"
        r["subtitle"] = " · ".join(v for v in [inst_name, stage, f"h-index {h}" if h is not None else None,
                                               f"{m.get('works_count')} papers" if m.get("works_count") else None] if v)
        r["career_stage"] = stage
        r["company_domain"] = homes.get((x.get("inst_id") or {}).get(inst_name))
        ws_ = sorted(x["works"], key=lambda w: w.get("publication_date") or "", reverse=True)
        if x["corr"]:
            core.add_signal(r, "leads_research", f"Lead or senior author on {x['corr']} of these papers", None, None, "medium")
        r.update({"source": "OpenAlex", "audience": "academics", "public_url": r["url"], "orcid": m.get("orcid") or x.get("orcid"),
                  "h_index": h, "papers": len(ws_), "lead_author_papers": x["corr"],
                  "evidence_text": " | ".join(f"{w.get('title')} ({w.get('publication_year')})" for w in ws_[:3])})
        for w in ws_[:3]:
            link = w.get("doi") or ((w.get("primary_location") or {}).get("landing_page_url")) or w["id"]
            core.add_signal(r, "published", f"Published “{(w.get('title') or '')[:110]}”, {w.get('publication_year')}"
                            + (f" ({w['_use']})" if w.get("_use") else ""), w.get("publication_date"), link,
                            "high" if w["_fit"] == 2 else "medium")
        used = sorted({d for w in ws_ for d in w["_data"]}, key=str.lower)
        if used:
            w0 = next(w for w in ws_ if w["_data"])
            core.add_signal(r, "uses_data", f"Used {', '.join(used[:3])} in research ({w0.get('publication_year')})",
                            w0.get("publication_date"), w0.get("doi") or w0["id"], "high")
        r["score"] = round(weight(x) * 10)
        rows.append(r)
    return rows, {"queries": len(qs), "papers": len(ws), "relevant_papers": len(good), "authors": len(by)}


# ---------------------------------------------------------------- judging and the run
def merge_people(rows: list[dict]) -> tuple[list[dict], int]:
    """One row a person: the same LinkedIn member, or the same name at the same employer, across groups."""
    pri = {"practitioners": 0, "builders": 1, "academics": 2, "posts": 3}
    out, by, n = [], {}, 0
    for r in sorted(rows, key=lambda r: pri[r["audience"]]):
        nm, co = core.norm(r.get("name")), core.norm(r.get("company"))
        li = "linkedin.com/in/" in (r.get("url") or "")
        hit = None
        for o in by.get(nm, []):
            oco = core.norm(o.get("company"))
            if o["id"] == r["id"] or (li and "linkedin.com/in/" in (o.get("url") or "")) or \
                    (co and oco and (co in oco or oco in co)):
                hit = o
                break
        if not hit:
            by.setdefault(nm, []).append(r)
            out.append(r)
            continue
        n += 1
        for s in r["signals"]:
            core.add_signal(hit, s["kind"], s["label"], s["date"], s["source"], s["strength"], s["level"])
        if r["audience"] != hit["audience"] and AUD_LABEL[r["audience"]] not in hit.setdefault("also", []):
            hit["also"].append(AUD_LABEL[r["audience"]])
        for k in ("evidence_text", "location", "company_domain", "website", "public_url"):
            hit[k] = hit.get(k) or r.get(k)
    return out, n



WHO_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "kind": {"type": "string", "enum": KINDS},
                                     "fit": {"type": "integer", "minimum": 0, "maximum": 3},
                                     "reason": {"type": "string", "description": "At most 12 plain words."}},
    "required": ["n", "kind", "fit", "reason"]}}}, "required": ["items"]}
WHO_SYSTEM = ("You check who each person is and how likely they are to use the product themselves. kind: practitioner "
              "(does the work the product helps with, at a company or public body), builder (develops software or agents "
              "that would call it), academic (researcher, faculty or student), vendor (works for a company selling the same "
              "thing; a competitor), other. fit 3: would clearly use it for their work now; 2: likely; 1: possible; 0: no "
              "(a vendor, a recruiter, or unrelated work). For an academic: 3 if their recent papers work on what the "
              "product provides and they used a commercial dataset it could stand in for; 2 if their recent papers work on "
              "what it provides, in a country it covers; 1 if only one input among many. For a practitioner or builder, "
              "judge whether their work is about places (sites, markets, neighbourhoods, networks) and whether they already "
              "work with AI assistants or agents. Judge from the evidence given; answer in the JSON schema, by number.")


def judge_people(rows: list[dict], b: dict, fresh: bool) -> None:
    head = (f"Product: {b['product']}: {b['what']}\nUsed through: {', '.join(b.get('interfaces') or [])}\n"
            f"People use it for: {'; '.join(b['jobs'][:8])}\nNot users: {b.get('not_users') or '-'}")

    def one(batch):
        lines = [f"{i}. [{AUD_LABEL[r['audience']]}] {r.get('name')} | {r.get('subtitle') or r.get('title') or '?'} | "
                 f"{r.get('location') or '?'} | {(core.why_line(r, 2))[:200]} | {(r.get('evidence_text') or '')[:220]}"
                 for i, r in enumerate(batch, 1)]
        ans = llm.ask(f"{head}\n\nPeople:\n" + "\n".join(lines), WHO_SCHEMA, WHO_SYSTEM, fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(kind=it["kind"], user_fit=it["fit"], user_reason=it["reason"].strip().rstrip("."))

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [rows[i:i + 60] for i in range(0, len(rows), 60)]))


def run(text: str | None = None, brief: dict | None = None, budget: float = BUDGET, count: int | None = None,
        fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    if count:
        f["each"] = max(5, min(int(count), 100))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    llm.usage.update(calls=0, cached=0, usd=0.0)
    notes, stats = [], {}
    res = {"specialist": NAME, "text": f.get("text"), "brief": f, "rows": [], "generated_at": core.now_utc()}

    def done(status, b=None):
        res.update(status=status, reading=reading(f, b), notes=notes, stats=stats, cost=t.cost(), product=b)
        res["cost"]["claude_usd"] = round(llm.usage["usd"], 4)
        return res

    if not f.get("url"):
        notes.append("Give the product's page, e.g. https://propheus.com/digital-atlas.")
        return done("error")
    if not llm.available():
        notes.append("This needs the `claude` command (Claude Code), which isn't installed here.")
        return done("error")
    pages = read_page(t, f["url"])
    if dry_run:
        return done("planned")
    if not pages:
        notes.append(f"Couldn't read {f['url']}.")
        return done("error")
    try:
        b = make_brief(pages, "", fresh)
    except llm.LLMError as e:
        notes.append(f"Claude didn't answer: {e}.")
        return done("error")
    notes.append(f"Read {len(pages)} pages. Claude's reading: {b['what']} Used through {', '.join(b['interfaces']) or '?'}; "
                 f"data covers {', '.join(b['coverage']) or 'anywhere'}.")
    iso = {"united states": "US", "usa": "US", "us": "US", "america": "US", "united kingdom": "GB", "uk": "GB",
           "india": "IN", "canada": "CA", "singapore": "SG", "australia": "AU", "germany": "DE", "france": "FR",
           "indonesia": "ID", "malaysia": "MY", "japan": "JP", "united arab emirates": "AE", "uae": "AE"}
    full = {"US": "United States", "GB": "United Kingdom", "AE": "United Arab Emirates"}
    places = []
    for p in f.get("places") or b.get("coverage") or []:
        c = iso.get(re.sub(r"^the ", "", p.lower().replace(".", "").strip()))
        p = full.get(c, p)
        if p not in places:
            places.append(p)
    geo = ps.resolve_places(t, {"places": places[:3]}) if places else []
    countries = [iso[p.lower()] for p in places if p.lower() in iso]
    each, want = f["each"], f["audiences"]

    rows, sub = [], {}
    with ThreadPoolExecutor(4) as ex:
        jobs = {}
        if "practitioners" in want:
            jobs["practitioners"] = ex.submit(practitioners, t, b, geo, each)
        if "posts" in want:
            jobs["posts"] = ex.submit(posters, t, b, fresh)
        if "builders" in want:
            jobs["builders"] = ex.submit(builders, t, b, each)
        if "academics" in want:
            jobs["academics"] = ex.submit(academics, t, b, countries, each, fresh)
        for k, fut in jobs.items():
            try:
                got = fut.result()
            except llm.LLMError as e:
                notes.append(f"{AUD_LABEL[k].capitalize()}: Claude didn't answer ({e}).")
                continue
            if k == "academics":
                got, sub["academics"] = got
            rows += got
    if "academics" in sub:
        s = sub["academics"]
        notes.append(f"Academics: {s['queries']} searches of OpenAlex found {s['papers']} papers since "
                     f"{core.today().year - 2}; Claude judged {s['relevant_papers']} relevant, by {s['authors']} authors.")
    rows, n_merged = merge_people(rows)
    if n_merged:
        notes.append(f"{n_merged} people turned up in more than one group and were merged.")
    if rows:
        try:
            judge_people(rows, b, fresh)
        except llm.LLMError as e:
            notes.append(f"Claude didn't check the people: {e}.")
    # where the people from posts are, and who they work for now: read the profiles Claude kept (about US$0.002 each)
    pp = [r for r in rows if r["audience"] == "posts" and (r.get("user_fit") or 0) >= 2 and not r.get("checked")][:30]
    if pp:
        core.read_profiles(t, pp)
    vend = [v for v in (b.get("vendors") or []) if len(v) >= 3 and core.norm(v) != core.norm(b.get("company"))]
    vend_rx = re.compile(r"(?i)(?<![\w-])(" + "|".join(re.escape(v) for v in vend) + r")(?![\w-])") if vend else None
    maker_rx = re.compile(rf"(?i)(?<![\w-]){re.escape(b['company'])}(?![\w-])") if b.get("company") else None
    by_aud = Counter()
    for r in rows:
        uf = r.get("user_fit")
        co = r.get("company") or ""
        bonus = {"uses_ai": 25, "builds": 20, "uses_data": 20, "posted": 15, "commented": 8}
        r["score"] = ((r.get("score") or 0) + {3: 50, 2: 35, 1: 10}.get(uf, 0)
                      + max([bonus.get(s["kind"], 0) for s in r["signals"]] or [0]) + (10 if r.get("also") else 0))
        if r.get("github_kind") == "organization" and r.get("kind") != "vendor":
            r["kind"] = "organization"
            r["why_not"] = f"an organization's account, not a person: {r.get('user_reason') or ''}".rstrip(": ")
        elif r["audience"] != "academics" and maker_rx and co and maker_rx.search(co):
            r["kind"], r["why_not"] = "vendor", f"works at {b['company']}, the maker"
        elif r["audience"] != "academics" and vend_rx and co and vend_rx.search(co):
            r["kind"], r["why_not"] = "vendor", f"works at {vend_rx.search(co).group(1)}, which sells the same kind of product"
        elif r.get("kind") == "vendor":
            r["why_not"] = f"works for a vendor of the same thing: {r.get('user_reason') or ''}".strip(": ")
        elif uf is not None and uf < 2:
            r["why_not"] = f"probably not a user: {r.get('user_reason') or 'not enough to go on'}"
        elif places and r["audience"] == "posts" and r.get("kind") == "practitioner":
            c = A.country_of(r.get("location"))
            if c and c not in places:
                r["why_not"] = f"works outside where the data is live ({', '.join(places)}): {r.get('location')}"
    core.finish(rows)
    # keep up to `each` matches per audience, best first; the rest stay as non-matches
    for r in rows:
        if r["match"]:
            by_aud[r["audience"]] += 1
            if by_aud[r["audience"]] > each:
                r["match"] = False
                r["why_not"] = f"beyond the {each} asked for"
    order = {a: i for i, a in enumerate(AUDIENCES)}
    rows.sort(key=lambda r: (not r["match"], -(r.get("score") or 0)))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["audience_label"] = AUD_LABEL[r["audience"]]
        r["why"] = " · ".join(x for x in [r.get("user_reason"), core.why_line(r, 3),
                                          f"also {', '.join(r['also'])}" if r.get("also") else None] if x)
    m = [r for r in rows if r["match"]]
    cnt = Counter(r["audience"] for r in m)
    found = Counter(r["audience"] for r in rows)
    notes.append("Found " + "; ".join(f"{AUD_LABEL[a]}: {cnt.get(a, 0)} of {found.get(a, 0)} pass" for a in want if a in found or a in cnt) + ".")
    res["rows"] = rows
    stats.update({"found": len(rows), "matches": len(m), "by_audience": {a: cnt.get(a, 0) for a in want},
                  "by_kind": dict(Counter(r.get("kind") for r in m))})
    return done("ok", b)


EXPORT_EXTRA = ["audience_label", "also", "kind", "user_fit", "user_reason", "evidence_text", "career_stage", "orcid",
                "h_index", "papers", "lead_author_papers", "company_domain", "website", "public_url"]
FOLLOW_UPS = {"emails": {"label": "Find work emails", "each": 0.05,
                         "run": lambda rec, n=10, budget=None: L.find_emails(rec, n, budget)}}
