#!/usr/bin/env python3
"""Leads finder: buyers who fit your customer profile and have a reason to talk now.

  leads.py "heads of marketing at B2B SaaS companies in Texas that are hiring"
  leads.py "CMOs in London posting about marketing attribution"
  leads.py "founders of recently funded startups in the US" --budget 0.4
  leads.py "VPs of sales in Sydney who changed jobs recently" --emails 10

A signal is a public, dated fact that makes a conversation timely. The finder
reads the sentence into a buyer (role, seniority, place, company size,
industry words) and the signals to look for, then:

  1. Detects. Each signal has its own source:
       new in role   LinkedIn lead search, changed jobs in the last 90 days
       hiring        LinkedIn job posts from the last 30 days, by place and role,
                     or for the companies of people already found
       funding       a feed of funding rounds from US and European news
       posting       LinkedIn posts about your topic, and the people who
                     commented on the busiest of them
  2. Qualifies. Keeps people whose title fits the buyer; drops agencies,
     consultants and recruiters who post to the same crowd; checks the place.
  3. Rolls up. A company signal (hiring, funding) goes to every buyer found
     there; two independent signals beat one; fresher beats older.
  4. Hands back a ranked list, each row with its reason in one line and the
     source link. Work emails are a follow-up (--emails), up to US$0.05 each.

With no signal named it looks for new-in-role buyers and checks whether their
companies are hiring.
"""
from __future__ import annotations

import math
import random
import re
from concurrent.futures import ThreadPoolExecutor

import core
import people_finder as pf
import prospect as ps

NAME = "leads"
TITLE = "Leads"
EXAMPLES = [
    "acme.com",
    "acme.com, retail chains in the United States",
    "acme.com at stripe.com, plaid.com",
    "heads of marketing at B2B SaaS companies in Texas that are hiring",
    "CMOs in London posting about marketing attribution",
]
HINT = ("Best: give your website (acme.com). It reads the site to learn what you sell and who buys, finds your competitors' "
        "customers and companies like them, has Claude judge each company, then finds the people who choose and sign, ranked by "
        "fit and timing. Add words to steer it (\"retail chains in the US\"), \"at a.com, b.com\" for exact companies, or "
        "\"like a.com\" for more like them. Or describe the buyer and signal in a sentence, as before.")
BUDGET = 0.5
PROFILE = 0.0025
LEAD_PAGE = 0.10  # what a page of 25 leads costs (it was charged at 0.025 until December 2026)

# ---------------------------------------------------------------- reading the brief
STOP = set("""in at who that which with across near from based and or the last this within over under for by on to of
    companies company startups startup firms businesses teams team brands agencies across around""".split())
TOPIC_RX = re.compile(r"(?i)\b(?:who\s+(?:are\s+|is\s+)?|that\s+(?:are\s+)?)?(?:posting|posted|posts?|talking|talks?|writing|writes?|"
                      r"complaining|complains?|asking|asks?|discussing|engaging|engaged|commenting|comments?)\s+"
                      r"(?:about|on|regarding|with\s+posts?\s+about)\s+"
                      r"|\b(?:frustrated|struggling|unhappy)\s+with\s+|\b(?:switching|migrating|moving)\s+(?:away\s+)?from\s+"
                      r"|\balternatives?\s+to\s+")
HIRE_RX = re.compile(r"(?i)\b(?:that\s+are\s+|who\s+are\s+|which\s+are\s+|are\s+|currently\s+|actively\s+)?hiring\b(?:\s+(?:for|an?|new))?\s*")
FUND_RX = re.compile(r"(?i)\b(?:that\s+|which\s+|who\s+)?(?:have\s+|has\s+)?(?:recently\s+|just\s+|newly\s+)?"
                     r"(?:raised|funded|fundraised|backed)\b(?:\s+(?:a|an|their))?(?:\s+(?:pre-?seed|seed|series\s+[a-e])(?:\s+rounds?)?)?"
                     r"|\b(?:recently|newly|just)[- ](?:funded|raised)\b|\b(?:vc|venture)[- ]backed\b"
                     r"|\b(?:pre-?seed|seed|series\s+[a-e])(?:[- ](?:stage|funded|rounds?))?\b(?=.*\b(?:startups?|compan|firms?)\b|\s|$)"
                     r"|\b(?:funding\s+rounds?|new\s+funding|got\s+funding|with\s+funding)\b")
STAGE_RX = re.compile(r"(?i)\b(pre-?seed|seed|series\s+[a-e])\b")
MOVE_RX = re.compile(r"(?i)\b(?:who\s+(?:are|were|have|has)\s+|that\s+(?:have\s+)?)?(?:new\s+in\s+(?:the\s+|their\s+)?(?:role|job|seat|post)"
                     r"|recently\s+(?:joined|hired|promoted|appointed|moved|started)|changed\s+jobs?|(?:just|newly)\s+(?:joined|started|promoted|appointed|hired)"
                     r"|job\s+chang(?:es|ers?)|new\s+(?:hires?|joiners?|appointments?))\b")
WINDOW_RX = re.compile(r"(?i)\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+(\d+)\s+(days?|weeks?|months?)\b|\bthis\s+(week|month|quarter)\b")
INDUSTRY = set("""b2b b2c saas paas fintech healthtech edtech proptech insurtech martech adtech ai ml tech software startup startups
    enterprise ecommerce e-commerce d2c dtc healthcare retail manufacturing logistics cybersecurity security crypto web3
    media gaming biotech pharma legal real estate hospitality travel energy climate cleantech""".split())


def _grab(work: str, i: int, maxw: int = 6) -> tuple[str | None, int]:
    """The phrase starting at i: a quoted string, or words up to a stop word or punctuation."""
    s = work[i:]
    m = re.match(r"\s*[\"“'‘]([^\"”'’]{2,80})[\"”'’]", s)
    if m:
        return m.group(1).strip(), i + m.end()
    words, end = [], i
    for m in re.finditer(r"\s*([\w&+#./-]+)([,.;:!?]?)", s):
        w = m.group(1)
        if w.lower() in STOP or len(words) >= maxw:
            break
        words.append(w)
        end = i + m.end()
        if m.group(2):
            break
    return (" ".join(words) or None), end


def parse(text: str) -> dict:
    import accounts
    if accounts.is_domain_brief(text):
        return accounts.parse(text)
    work = " " + (text or "").strip() + " "
    b = {"topic": None, "hire_role": None, "hiring": False, "funding": False, "stage": None, "job_change": False,
         "window_days": 30, "funding_days": 90}
    m = WINDOW_RX.search(work)
    if m:
        if m.group(1):
            n, unit = int(m.group(1)), m.group(2).lower()
            b["window_days"] = n * (7 if unit.startswith("week") else 30 if unit.startswith("month") else 1)
        else:
            b["window_days"] = {"week": 7, "month": 30, "quarter": 90}[m.group(3).lower()]
        b["funding_days"] = max(b["window_days"], 30)
        work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]
    m = TOPIC_RX.search(work)
    if m:
        topic, end = _grab(work, m.end())
        if topic and not re.fullmatch(r"(?i)linkedin(?:\s+recently)?", topic):  # "posting on LinkedIn" is activity, not a topic
            b["topic"] = topic
            work = work[:m.start()] + " " * (end - m.start()) + work[end:]
    m = HIRE_RX.search(work)
    if m:
        b["hiring"] = True
        role, end = _grab(work, m.end(), 4)
        if role and not ps.find_places(role)[0]:
            b["hire_role"] = role
        else:
            end = m.end()
        work = work[:m.start()] + " " * (end - m.start()) + work[end:]
    for m in list(FUND_RX.finditer(work)):
        b["funding"] = True
        st = STAGE_RX.search(m.group(0))
        if st:
            b["stage"] = re.sub(r"(?i)series\s+([a-e])", lambda x: "Series " + x.group(1).upper(), st.group(1)).replace("pre-seed", "pre-seed")
        work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]
    for m in list(MOVE_RX.finditer(work)):
        b["job_change"] = True
        work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]
    f = ps.parse_query(re.sub(r"\s+", " ", work).strip())
    f["text"] = (text or "").strip()
    f.update(b)
    f["job_change"] = f["job_change"] or f.pop("changed_jobs", False)
    for k in ("open_to_work", "hiring_person"):
        f.pop(k, None)
    if not (f["topic"] or f["hiring"] or f["funding"] or f["job_change"]):
        f["default_signals"] = True  # nothing named: new in role, and whether their company is hiring
    return f


SEN_RX = {"310": r"chief|ceo|cmo|cto|cfo|coo|cro|cpo|cio|ciso|chro|cgo|c-?level|president",
          "300": r"vp|svp|evp|avp|vice\s+president", "220": r"director|head", "210": r"manager|head|lead",
          "200": r"manager|lead", "320": r"owner|founder|co-?founder|partner|proprietor|managing\s+director",
          "120": r"senior|sr|lead|principal|staff", "110": r"associate|executive|coordinator|specialist|analyst"}
FUNC_CX = {"15": r"cmo|chief\s+marketing|cgo|chief\s+growth", "25": r"cro|chief\s+(?:revenue|sales|commercial)|cso",
           "8": r"cto|chief\s+technology|vpe", "10": r"cfo|chief\s+financial", "12": r"chro|chief\s+(?:people|human)",
           "24": r"ceo|founder|co-?founder|owner|president|managing\s+director"}
FUNC_WORD = {"15": "marketing", "25": "sales", "8": "engineering", "3": "design", "12": "HR", "10": "finance",
             "4": "business development", "19": "product", "18": "operations", "13": "IT"}
VENDOR = re.compile(r"(?i)\b(agency|agencies|consultan\w*|freelanc\w*|coach\w*|fractional|advis[oe]r|ghostwrit\w*|"
                    r"i\s+help|we\s+help|helping\s+(?:b2b|brands?|companies|founders|teams|businesses|startups|you)|recruit\w*|"
                    r"talent\s+acquisition|headhunt\w*|staffing|trainer|speaker|keynote|author\s+of|podcast\s+host|"
                    r"top\s+voice|influencer|creator)\b")
STAFFING = re.compile(r"(?i)\b(staffing|recruit\w*|talent|search\s+partners|headhunt\w*|manpower|placement|jobs?|careers|"
                      r"outsourc\w*|hr\s+services|workforce|hiring|consult\w*)\b")


def fit_check(f: dict):
    """A function that says whether a title or headline fits the buyer (True, False or None for no text)."""
    funcs = [x for x in f.get("functions") or []]
    func_rx = re.compile(r"(?i)\b(" + "|".join([ps.ROLE_HL[x] for x in funcs if x in ps.ROLE_HL] + [FUNC_CX[x] for x in funcs if x in FUNC_CX]) + r")\b") if funcs else None
    sen = [SEN_RX[s] for s in f.get("seniority") or [] if s in SEN_RX]
    sen_rx = re.compile(r"(?i)\b(" + "|".join(sen) + r")\b") if sen else None
    cx = re.compile(r"(?i)\b(" + "|".join(FUNC_CX[x] for x in funcs if x in FUNC_CX) + r")\b") if any(x in FUNC_CX for x in funcs) else None
    toks = [w for w in re.findall(r"[a-z][a-z&+-]+", (ps.detailed_keywords(f) or "").lower()) if w not in INDUSTRY and w not in STOP and len(w) > 2]
    kw_rx = re.compile(r"(?i)\b(" + "|".join(map(re.escape, toks)) + r")") if toks and not (func_rx or sen_rx) else None

    def fits(text: str | None):
        if not text:
            return None
        if cx and cx.search(text):
            return True  # 'CMO' is both the function and the seniority
        if func_rx and not func_rx.search(text):
            return False
        if sen_rx and not sen_rx.search(text):
            return False
        if kw_rx and not kw_rx.search(text):
            return False
        return True
    return fits


def reading(f: dict, geo: list[dict] | None = None) -> list[list[str]]:
    if f.get("mode") == "domain":
        import accounts
        return accounts.reading(f, f.get("icp"))
    geo = geo if geo is not None else [{"title": p} for p in f.get("places") or []]
    r = []
    for a, b in f.get("_corrections") or []:
        r.append(["Read", f"{a} as {b}"])
    buyer = []
    if f.get("seniority"):
        buyer.append(", ".join(ps.SENIORITY[s] for s in f["seniority"] if s in ps.SENIORITY))
    if f.get("functions"):
        buyer.append(", ".join(ps.FUNCTIONS[x] for x in f["functions"] if x in ps.FUNCTIONS))
    kw = ps.detailed_keywords(f)
    if kw:
        buyer.append(f"keywords: {kw}")
    r.append(["Buyer", " · ".join(buyer) or "anyone (name a role)"])
    if geo:
        r.append(["Place", "; ".join(g["title"] for g in geo)])
    if f.get("headcount"):
        r.append(["Company size", ", ".join(ps.HEADCOUNT[c] for c in f["headcount"] if c in ps.HEADCOUNT)])
    sig = []
    if f.get("job_change") or f.get("default_signals"):
        sig.append("new in role (last 90 days)")
    if f.get("hiring") or f.get("default_signals"):
        sig.append(f"hiring{(' ' + f['hire_role']) if f.get('hire_role') else ''} (last {f['window_days']} days)")
    if f.get("funding"):
        sig.append(f"raised {f['stage'] + ' ' if f.get('stage') else ''}money (last {f['funding_days']} days)")
    if f.get("topic"):
        sig.append(f"posting or commenting about “{f['topic']}” (last {f['window_days']} days)")
    if f.get("posted_recently"):
        sig.append("posted on LinkedIn in the last 30 days")
    r.append(["Signals", "; ".join(sig)])
    r.append(["How many", str(f.get("count", 25))])
    return r


# ---------------------------------------------------------------- sources
def lead_row(e: dict, source: str) -> dict | None:
    if not e.get("linkedinUrl"):
        return None
    cur = next((p for p in e.get("currentPositions") or [] if p.get("current", True)), {}) or {}
    ten = cur.get("tenureAtPosition") or {}
    months = (ten.get("numYears") or 0) * 12 + (ten.get("numMonths") or 0) if ten else None
    urn = ((cur.get("company") or {}).get("entityUrn") or "")
    loc = e.get("location")
    r = core.new_row(name=" ".join(x for x in [e.get("firstName"), e.get("lastName")] if x), url=e["linkedinUrl"],
                     title=re.sub(r"\s+", " ", cur.get("title") or "").strip() or None, company=cur.get("companyName"),
                     company_url=core.clean_url(cur.get("companyLinkedinUrl")) if "/company/" in (cur.get("companyLinkedinUrl") or "") else None,
                     location=loc.get("linkedinText") if isinstance(loc, dict) else loc)
    r["subtitle"] = r["title"] if r["title"] and r["company"] and r["company"].lower() in r["title"].lower() else \
        " at ".join(x for x in [r["title"], r["company"]] if x)
    r.update({"months_in_role": months, "company_id": urn.rsplit(":", 1)[-1] if urn[-1:].isdigit() else None,
              "source": source, "from_filters": True, "open_profile": bool(e.get("openProfile"))})
    return r


def lead_query(f: dict, geo: list[dict], keywords: bool = True, **extra) -> dict:
    q = {}
    kw = ps.detailed_keywords(f) if keywords else ""
    if kw:
        q["search"] = kw
    if geo:
        q["geoIds"] = ",".join(g["geoId"] for g in geo)
    for key, param in (("seniority", "seniorityLevelIds"), ("functions", "functionIds"), ("headcount", "companyHeadcount")):
        if f.get(key):
            q[param] = ",".join(f[key])
    q.update({k: v for k, v in extra.items() if v is not None})
    return q


def lead_pages(t: core.Treg, q: dict, pages: int, source: str) -> tuple[list[dict], int | None]:
    def one(p):
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query={**q, "page": str(p)}, est=LEAD_PAGE * 1.2)
        return ((d or {}).get("pagination") or {}).get("totalElements"), (d or {}).get("elements") or []
    rows, total = [], None
    with ThreadPoolExecutor(3) as ex:
        for tot, els in ex.map(one, range(1, pages + 1)):
            total = total or tot
            rows += [r for r in (lead_row(e, source) for e in els) if r]
    return rows, total


def job_rows(d: dict | None) -> list[dict]:
    out = []
    for e in (d or {}).get("elements") or []:
        c = e.get("company") or {}
        out.append({"title": e.get("title"), "date": (e.get("postedDate") or "")[:10], "id": e.get("id"),
                    "url": f"https://www.linkedin.com/jobs/view/{e['id']}" if e.get("id") else e.get("url"),
                    "company": c.get("name"), "company_url": core.clean_url(re.sub(r"/(life|jobs|about)/?$", "", c.get("linkedinUrl") or "")) or None,
                    "location": (e.get("location") or {}).get("linkedinText") if isinstance(e.get("location"), dict) else e.get("location")})
    return out


def group_jobs(jobs: list[dict]) -> dict:
    acc = {}
    for j in jobs:
        if not j["company"] or STAFFING.search(j["company"]):
            continue
        k = core.company_key(j["company_url"], j["company"])
        a = acc.setdefault(k, {"name": j["company"], "url": j["company_url"], "jobs": []})
        if not any(x["id"] == j["id"] for x in a["jobs"]):
            a["jobs"].append(j)
    for a in acc.values():
        a["jobs"].sort(key=lambda j: j["date"] or "", reverse=True)
    return acc


def hire_words(f: dict) -> str:
    if f.get("hire_role"):
        return f["hire_role"]
    w = [FUNC_WORD[x] for x in f.get("functions") or [] if x in FUNC_WORD]
    return w[0] if w else (ps.detailed_keywords(f) or "")


def hiring_by_place(t: core.Treg, f: dict, geo: list[dict], pages: int = 2) -> dict:
    """Companies with job posts for the role, in the place, lately."""
    q = {"search": hire_words(f), "postedLimit": "week" if f["window_days"] <= 7 else "month", "sortBy": "date"}
    if geo:
        q["geoId"] = geo[0]["geoId"]
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda p: t.call("jobs", "harvestapi.linkedin.search.jobs", query={**q, "page": str(p)}), range(1, pages + 1)))
    return group_jobs([j for d in res for j in job_rows(d)])


def hiring_by_company(t: core.Treg, f: dict, ids: list[str]) -> dict:
    """Open roles at companies already found, 25 companies a call."""
    out = {}
    q = {"postedLimit": "month", "sortBy": "date"}
    if f.get("hire_role"):
        q["search"] = f["hire_role"]
    batches = [ids[i:i + 25] for i in range(0, len(ids), 25)]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda b: t.call("jobs", "harvestapi.linkedin.search.jobs", query={**q, "companyId": ",".join(b)}), batches))
    for d in res:
        out.update(group_jobs(job_rows(d)))
    return out


COUNTRY = [("US", r"united states|usa|\bus\b|" + "|".join(v.lower() for v in ps.US_STATES.values())),
           ("IN", r"india|bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune|kolkata|gurgaon|gurugram|noida|ahmedabad"),
           ("GB", r"united kingdom|\buk\b|england|scotland|wales|london|manchester|birmingham|edinburgh"),
           ("CA", r"canada|toronto|vancouver|montreal"), ("AU", r"australia|sydney|melbourne|brisbane|perth"),
           ("DE", r"germany|berlin|munich|hamburg"), ("FR", r"france|paris"), ("NL", r"netherlands|amsterdam"),
           ("IE", r"ireland|dublin"), ("SG", r"singapore"), ("AE", r"united arab emirates|uae|dubai|abu dhabi"),
           ("ES", r"spain|madrid|barcelona"), ("SE", r"sweden|stockholm"), ("IL", r"israel|tel aviv")]


def countries_of(texts: list[str]) -> set[str]:
    t = " ".join(texts).lower()
    return {c for c, rx in COUNTRY if re.search(rf"(?i)({rx})", t)}


def funded(t: core.Treg, f: dict, geo: list[dict], limit: int) -> tuple[dict, int]:
    """Recent rounds from the funding feed, kept when the country, size and industry fit."""
    since = (core.today() - core.dt.timedelta(days=f["funding_days"])).isoformat()
    d = t.call("funding", "getleadsio.companies.funding.feed",
               query={"limit": str(limit), "since": since, "min_confidence": "0.6"}, est=limit * 0.000855 * 1.1)
    recs = (d or {}).get("data") or []
    want_c = countries_of((f.get("places") or []) + [g["title"] for g in geo])
    lo_hi = [ps.HEAD_RANGE[c] for c in f.get("headcount") or [] if c in ps.HEAD_RANGE]
    ind = [w for w in re.findall(r"[a-z0-9-]+", (f.get("keywords") or "").lower()) if w in INDUSTRY and w not in ("b2b", "b2c", "startup", "startups")]
    acc = {}
    for x in recs:
        c = x.get("company") or {}
        if want_c and c.get("countryIso") and c["countryIso"] not in want_c:
            continue
        try:
            emp = int(c.get("employeeCount") or 0)
        except ValueError:
            emp = 0
        if lo_hi and emp and not any(a <= emp <= b for a, b in lo_hi):
            continue
        if ind and not any(w.replace("-", "") in norm_desc(c.get("description")) for w in ind):
            continue
        if f.get("stage") and x.get("roundType") and f["stage"].replace("-", "") not in x["roundType"].lower().replace("-", ""):
            continue
        url = core.clean_url(c.get("linkedinUrl"))
        k = core.company_key(url, x.get("companyName"))
        src = next((s.get("url") for s in x.get("sources") or [] if s.get("url")), None)
        acc[k] = {"name": x.get("companyName"), "url": url, "domain": x.get("domain"), "amount": x.get("amountUsd"),
                  "round": x.get("roundType"), "date": x.get("announcedDate"), "source": src, "employees": emp or None,
                  "country": c.get("countryIso")}
    return acc, len(recs)


def norm_desc(s):
    return core.norm(s).replace(" ", "")


def people_at(t: core.Treg, f: dict, urls: list[str], source: str, pages: int = 1) -> list[dict]:
    """Buyers currently at these companies (50 companies a call)."""
    rows = []
    for i in range(0, len(urls), 50):
        q = lead_query(f, [], keywords=not (f.get("seniority") or f.get("functions")), currentCompanies=",".join(urls[i:i + 50]))
        got, _ = lead_pages(t, q, pages, source)
        rows += got
    return rows


HL_COMPANY = re.compile(r"(?:\bat\b|@)\s*([A-Z0-9][\w&.'’-]*(?:\s+[A-Z0-9&][\w&.'’-]*){0,3})")


def social_row(name, url, headline, source) -> dict:
    m = HL_COMPANY.search(headline or "")
    r = core.new_row(name=name, url=core.clean_url(url), subtitle=headline, company=m.group(1).strip() if m else None)
    r.update({"source": source, "from_filters": False, "public_url": core.clean_url(url)})
    return r


def topic_signals(t: core.Treg, f: dict, fits, engager_posts: int = 3) -> list[dict]:
    """Authors of recent posts about the topic, and people who commented on the busiest of them."""
    # LinkedIn's author-keyword filter returns nothing once a place is in it, so the role is judged on each headline
    q = {"search": f["topic"], "postedLimit": "week" if f["window_days"] <= 7 else "month"}
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda p: t.call("posts", "harvestapi.linkedin.post.search", query={**q, "page": str(p)}), (1, 2)))
    posts = [e for d in res for e in (d or {}).get("elements") or []]
    rows = []
    for e in posts:
        a = e.get("author") or {}
        if a.get("type") != "profile" or not a.get("publicIdentifier"):
            continue
        r = social_row(a.get("name"), f"https://www.linkedin.com/in/{a['publicIdentifier']}", a.get("info"), "post author")
        date = ((e.get("postedAt") or {}).get("date") or "")[:10]
        snippet = re.sub(r"\s+", " ", e.get("content") or "").strip()[:140]
        core.add_signal(r, "posted", f"Posted about “{f['topic']}”, {core.nice_date(date)}", date,
                        core.clean_url(e.get("linkedinUrl")), "high")
        r["evidence_text"] = snippet
        rows.append(r)
    eng = (e for e in posts if ((e.get("engagement") or {}).get("comments") or 0) >= 3)
    top = sorted(eng, key=lambda e: -((e.get("engagement") or {}).get("comments") or 0))[:engager_posts]

    def comments(e):
        return e, t.call("comments", "harvestapi.linkedin.post.comments", query={"post": core.clean_url(e["linkedinUrl"])})
    with ThreadPoolExecutor(3) as ex:
        for e, d in ex.map(comments, top):
            for c in (d or {}).get("elements") or []:
                a = c.get("actor") or {}
                if a.get("type") != "profile" or not a.get("linkedinUrl") or a.get("author") is True:
                    continue
                if fits(a.get("position")) is False:
                    continue
                r = social_row(a.get("name"), a["linkedinUrl"], a.get("position"), "commenter")
                date = (c.get("createdAt") or "")[:10]
                core.add_signal(r, "commented", f"Commented on a post about “{f['topic']}”, {core.nice_date(date)}", date,
                                core.clean_url(c.get("linkedinUrl") or e.get("linkedinUrl")), "medium")
                r["evidence_text"] = re.sub(r"\s+", " ", c.get("commentary") or "").strip()[:140]
                rows.append(r)
    return rows


read_profiles = core.read_profiles


# ---------------------------------------------------------------- judging
def attach_accounts(rows: list[dict], accounts: dict) -> None:
    by_name = {core.company_key(None, a["name"]): a for a in accounts.values() if a.get("name")}
    for r in rows:
        a = accounts.get(core.company_key(r.get("company_url"), None) or "") or by_name.get(core.company_key(None, r.get("company")) or "")
        if not a:
            continue
        if a.get("jobs"):
            j = a["jobs"]
            titles = ", ".join(dict.fromkeys(x["title"] for x in j[:3] if x["title"]))
            core.add_signal(r, "hiring", f"{a['name']} is hiring: {len(j)} open role{'s' if len(j) > 1 else ''} ({titles}), latest {core.nice_date(j[0]['date'])}",
                            j[0]["date"], j[0]["url"], "high" if len(j) >= 3 or (core.age_days(j[0]["date"]) or 99) <= 7 else "medium", "account")
            r["open_roles"] = len(j)
        if a.get("amount") is not None or a.get("round"):
            amt = f"${core.fmt_count(a['amount'])}" if a.get("amount") else "money"
            core.add_signal(r, "funding", f"{a['name']} raised {amt}{' (' + a['round'] + ')' if a.get('round') else ''}, {core.nice_date(a['date'])}",
                            a["date"], a.get("source"), "high" if (core.age_days(a["date"]) or 999) <= 30 else "medium", "account")
            r["company_domain"] = r.get("company_domain") or a.get("domain")


def score(r: dict) -> int:
    sig = r["signals"]
    if not sig:
        return 0
    age = core.freshest(r)
    timing = 15 if age is None else 40 if age <= 7 else 30 if age <= 30 else 20 if age <= 90 else 10
    kinds, levels = {s["kind"] for s in sig}, {s["level"] for s in sig}
    strength = 15 * (len(kinds) - 1) + (10 if len(levels) == 2 else 0)
    quality = min(30, sum(core.STRENGTH[s["strength"]] * 4 for s in sig))
    senior = 5 if re.search(r"(?i)\b(chief|c[a-z]o|vp|vice\s+president|head|founder|owner|director)\b", r.get("title") or r.get("subtitle") or "") else 0
    return timing + strength + quality + senior


def judge(rows: list[dict], f: dict, fits, terms: list[str]) -> None:
    for r in rows:
        why = []
        role = r.get("title") or r.get("subtitle")
        trusted = r.get("from_filters") and (f.get("seniority") or f.get("functions"))  # LinkedIn's own role filters
        ok = True if trusted else fits(role)
        if ok is False:
            why.append(f"role doesn't fit ({(role or '')[:60]})")
        if not r.get("from_filters") and VENDOR.search(r.get("subtitle") or ""):
            why.append("sells to the same buyers (agency, consultant, recruiter or creator)")
        if terms:
            p = core.in_place(r.get("location"), terms)
            if p is False:
                why.append(f"based in {r['location']}")
            elif p is None and not r.get("from_filters"):
                why.append("place not checked yet")
        if r.get("months_in_role") is not None and r["months_in_role"] <= 3 and not any(s["kind"] == "new_role" for s in r["signals"]):
            started = core.today() - core.dt.timedelta(days=30 * r["months_in_role"])
            core.add_signal(r, "new_role", f"New in role: {r.get('title') or 'joined'} at {r.get('company') or 'a new company'}, "
                            f"{r['months_in_role']} month{'s' if r['months_in_role'] != 1 else ''} in",
                            started, r["url"], "high" if r["months_in_role"] <= 2 else "medium")
        if not r["signals"]:
            why.append("no buying signal found")
        r["why_not"] = "; ".join(why)
        r["score"] = score(r)


def merge(rows: list[dict]) -> list[dict]:
    out, by_name = {}, {}
    for r in rows:
        k = r["id"]
        nk = (core.norm(r.get("name")), core.company_key(None, r.get("company")) or "")
        hit = out.get(k) or by_name.get(nk)
        if not hit:
            out[k] = r
            by_name[nk] = r
            continue
        for s in r["signals"]:
            core.add_signal(hit, s["kind"], s["label"], s["date"], s["source"], s["strength"], s["level"])
        for key, v in r.items():
            if hit.get(key) in (None, "", []) and v not in (None, "", []):
                hit[key] = v
        hit["from_filters"] = hit.get("from_filters") or r.get("from_filters")
        hit["source"] = ", ".join(dict.fromkeys(filter(None, [hit.get("source"), r.get("source")])))
    return list(out.values())


# ---------------------------------------------------------------- run
def run(text: str | None = None, brief: dict | None = None, budget: float = 0.5, count: int | None = None,
        audit_n: int = 5, emails: int = 0, fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    f["text"] = f.get("text") or text or ""
    if f.get("mode") == "domain":
        import accounts
        return accounts.run(f, budget, count, fresh, dry_run)
    if count:
        f["count"] = count
    f["count"] = max(1, min(int(f.get("count") or 25), 300))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    sup = core.load_suppression()
    geo = ps.resolve_places(t, f)
    terms = core.place_terms(f.get("places") or [], [g["title"] for g in geo])
    fits = fit_check(f)
    notes, rows, accounts, stats = [], [], {}, {}
    if not (f.get("seniority") or f.get("functions") or ps.detailed_keywords(f)):
        notes.append("No buyer named, so anyone at the companies counts. Say who buys (\"heads of marketing\", \"founders\").")
    pages = max(1, min(4, math.ceil(f["count"] / 25)))

    # 1. new in role: the buyer, filtered, who changed jobs in the last 90 days
    if f.get("job_change") or f.get("default_signals"):
        got, total = lead_pages(t, lead_query(f, geo, recentlyChangedJobs="true"), pages, "new in role")
        for r in got:
            if r.get("months_in_role") is None or r["months_in_role"] > 3:
                core.add_signal(r, "new_role", f"Changed jobs in the last 90 days: {r.get('title') or ''} at {r.get('company') or ''}".strip(),
                                None, r["url"], "medium")
        rows += got
        stats["new_in_role_pool"] = total
        notes.append(f"New in role: {total or 0:,} buyers on LinkedIn changed jobs in the last 90 days; read {len(got)}.")
    if f.get("posted_recently"):
        got, _ = lead_pages(t, lead_query(f, geo, postedOnLinkedin="true"), 1, "posted on LinkedIn")
        for r in got:
            core.add_signal(r, "active", "Posted on LinkedIn in the last 30 days", None, r["url"], "low")
        rows += got

    # 2. hiring: companies posting jobs for the role in the place, then their buyers
    if f.get("hiring"):
        acc = hiring_by_place(t, f, geo)
        accounts.update(acc)
        top = sorted(acc.values(), key=lambda a: (len(a["jobs"]), a["jobs"][0]["date"] or ""), reverse=True)[:50]
        urls = [a["url"] for a in top if a.get("url")]
        rows += people_at(t, f, urls, "hiring company") if urls else []
        notes.append(f"Hiring: {len(acc)} companies posted “{hire_words(f)}” jobs{' in ' + geo[0]['title'] if geo else ''} "
                     f"in the last {'week' if f['window_days'] <= 7 else 'month'} (staffing firms left out); looked for buyers at {len(urls)}.")

    # 3. funding: recent rounds that fit, then their buyers
    if f.get("funding"):
        limit = max(20, min(200, int(min(t.left * 0.4, 0.2) / 0.000855)))
        acc, seen = funded(t, f, geo, limit)
        accounts.update(acc)
        urls = [a["url"] for a in acc.values() if a.get("url")][:50]
        rows += people_at(t, f, urls, "funded company") if urls else []
        notes.append(f"Funding: read the {seen} most recent rounds since {core.nice_date(core.today() - core.dt.timedelta(days=f['funding_days']))} "
                     f"(US and European news); {len(acc)} fit the place, size and industry. Looked for buyers at {len(urls)}.")

    # 4. posting: authors and commenters on the topic
    if f.get("topic"):
        got = topic_signals(t, f, fits)
        rows += got
        notes.append(f"Posting: {sum(1 for r in got if r['source'] == 'post author')} authors and "
                     f"{sum(1 for r in got if r['source'] == 'commenter')} commenters on recent posts about “{f['topic']}”.")

    rows = [r for r in rows if not core.suppressed(sup, r["url"], r.get("public_url"), r.get("name"))]
    rows = merge(rows)

    # account signals for buyers found by person signals: are their companies hiring?
    if f.get("default_signals") or (f.get("hiring") and f.get("job_change")):
        ids = list(dict.fromkeys(r["company_id"] for r in rows if r.get("company_id")))[:100]
        if ids:
            acc = hiring_by_company(t, f, ids)
            accounts.update(acc)
            notes.append(f"Checked whether {len(ids)} of their companies posted jobs in the last month: {len(acc)} did.")
    attach_accounts(rows, accounts)

    # qualify: posts and comments carry no place or current role, so read the likeliest profiles
    judge(rows, f, fits, terms)
    social = [r for r in rows if not r.get("from_filters") and not r.get("checked") and "role doesn't fit" not in r["why_not"]
              and "sells to the same" not in r["why_not"]]
    social.sort(key=lambda r: -r["score"])
    free, social = core.split_cached(t, social)
    if free and not dry_run:
        read_profiles(t, free)
    n = 0 if dry_run else max(0, int((t.left - audit_n * PROFILE - emails * 0.05) / PROFILE))
    if social and n:
        read_profiles(t, social[:n])
    judge(rows, f, fits, terms)
    if free or social:
        notes.append(f"Read {len(free) + min(n, len(social))} of {len(free) + len(social)} post authors' and commenters' profiles "
                     f"for place and current role ({len(free)} already read before, at no charge).")
    core.finish(rows)

    # self-check: are the people from lead search still in the role it shows?
    aud = None
    pool = [r for r in rows if r["match"] and r.get("from_filters") and not r.get("checked")]
    if pool and audit_n and not dry_run:
        sample = random.Random(len(rows) * 104729).sample(pool, min(audit_n, len(pool), int(t.left / PROFILE)))
        read_profiles(t, sample)
        read = [r for r in sample if r.get("checked")]
        held = [r for r in read if same_company(r.get("company"), r.get("profile_company"))]
        for r in read:
            r["audited"] = True
            r["still_there"] = same_company(r.get("company"), r.get("profile_company"))
        if read:
            aud = {"sampled": len(read), "held": len(held), "precision": round(len(held) / len(read), 2)}
            notes.append(f"Self-check: read {len(read)} random profiles from lead search; {len(held)} are still at the company it shows.")

    if emails and not dry_run:
        find_emails({"rows": rows, "brief": f, "cost": {}}, emails, t=t)

    m = [r for r in rows if r["match"]]
    stats.update({"found": len(rows), "matches": len(m), "accounts_with_signals": len(accounts),
                  "by_signal": {k: sum(1 for r in m if any(s["kind"] == k for s in r["signals"]))
                                for k in ("new_role", "hiring", "funding", "posted", "commented", "active")},
                  "two_or_more_signals": sum(1 for r in m if len({s["kind"] for s in r["signals"]}) >= 2)})
    if aud:
        stats["audit"] = aud
    return {"specialist": NAME, "status": "planned" if dry_run else "ok", "text": f["text"], "brief": f,
            "reading": reading(f, geo), "notes": notes, "rows": rows, "stats": stats,
            "accounts": list(accounts.values())[:200], "generated_at": core.now_utc(), "cost": t.cost()}


def same_company(a, b) -> bool:
    a, b = core.company_key(None, a) or "", core.company_key(None, b) or ""
    return bool(a and b and (a in b or b in a))


def find_emails(rec: dict, n: int = 10, budget: float | None = None, t: core.Treg | None = None) -> dict:
    """Work emails for the top n matches without one; each checked for deliverability (up to US$0.05 each)."""
    own = t is None
    t = t or core.Treg(budget or n * 0.05 + 0.01, core.OUT / "cache", False, False)
    todo = [r for r in rec["rows"] if r.get("match") and not r.get("email_checked")][:n]
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda r: (r, pf.work_email(t, r["name"], r.get("company_domain"), r.get("public_url") or r["url"])), todo))
    for r, e in res:
        r["email_checked"] = True
        if e:
            r["email"], r["email_source"] = e["value"], f"{e['source']}; {e.get('note') or ''}; confidence {e['confidence']}"
    if own:
        rec["cost"] = core.merge_cost(rec.get("cost"), t)
    return {"checked": len(todo), "found": sum(1 for _, e in res if e), "usd": round(t.spent, 5)}


EXPORT_EXTRA = ["months_in_role", "open_roles", "source", "evidence_text", "public_url", "profile_title", "profile_company",
                "still_there", "open_profile", "uses_competitor", "competitor_note", "account_fit", "account_reason", "buyer_fit", "buyer_reason", "company_size",
                "company_industry", "account_source"]
FOLLOW_UPS = {"emails": {"label": "Find work emails", "each": 0.05, "run": lambda rec, n=10, budget=None: find_emails(rec, n, budget)}}
