#!/usr/bin/env python3
"""Find people by criteria, written as a sentence.

  prospect.py "B2B marketing leaders in Texas"
  prospect.py "heads of sales at SaaS startups in Sydney who changed jobs recently" --count 50
  prospect.py "product designers in London open to work" --csv designers.csv

The sentence is read into filters: keywords, place, seniority, job function,
company size, years of experience and signals (changed jobs, posted on LinkedIn,
open to work, hiring, open profile). It then runs one of two LinkedIn searches
through treg:

  quick     LinkedIn people search: keywords, one place, a company name.
            About US$0.004 for 10 people.
  detailed  LinkedIn lead search (Sales Navigator filters): seniority, function,
            company size, experience, several places, changed jobs, posted.
            About US$0.025 for 25 people.

"auto" picks quick unless the sentence needs a detailed filter.

No search can filter on open to work or hiring, so those add a keyword
("seeking", "hiring") and then check each person's LinkedIn profile flag
(about US$0.002 a person). Rows say whether the flag was confirmed.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import people_finder as pf

HERE = Path(__file__).resolve().parent

SENIORITY = {"110": "Entry level", "120": "Senior", "200": "New manager", "210": "Experienced manager",
             "220": "Director", "300": "Vice President", "310": "CXO", "320": "Owner or founder"}
FUNCTIONS = {"1": "Accounting", "2": "Administrative", "3": "Arts and design", "4": "Business development",
             "5": "Community and social services", "6": "Consulting", "7": "Education", "8": "Engineering",
             "9": "Entrepreneurship", "10": "Finance", "11": "Healthcare services", "12": "Human resources",
             "13": "Information technology", "14": "Legal", "15": "Marketing", "16": "Media and communication",
             "17": "Military and protective services", "18": "Operations", "19": "Product management",
             "20": "Program and project management", "21": "Purchasing", "22": "Quality assurance",
             "23": "Real estate", "24": "Research", "25": "Sales", "26": "Customer success and support"}
HEADCOUNT = {"A": "Self-employed", "B": "1-10", "C": "11-50", "D": "51-200", "E": "201-500", "F": "501-1,000",
             "G": "1,001-5,000", "H": "5,001-10,000", "I": "10,001+"}
HEAD_RANGE = {"B": (1, 10), "C": (11, 50), "D": (51, 200), "E": (201, 500), "F": (501, 1000),
              "G": (1001, 5000), "H": (5001, 10000), "I": (10001, 10**9)}
EXPERIENCE = {"1": "Under 1 year", "2": "1-2 years", "3": "3-5 years", "4": "6-10 years", "5": "Over 10 years"}
EXP_RANGE = {"1": (0, 0.99), "2": (1, 2), "3": (3, 5), "4": (6, 10), "5": (10.01, 99)}
SIGNALS = {"changed_jobs": "Changed jobs in the last 90 days", "posted_recently": "Posted on LinkedIn in the last 30 days",
           "open_to_work": "Open to work", "hiring": "Hiring", "open_profile": "Open profile (free InMail)"}
DETAILED_ONLY = ("headcount", "experience", "changed_jobs", "posted_recently", "open_profile")
PAGE = {"quick": 10, "detailed": 25, "sweep": 10}
SWEEP_ROUNDS = 10  # pages per phrase per call; "load more" continues
MAX_COUNT = 500

# ------------------------------------------------------------------ places
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "Washington DC",
}
CODES = {**{k: v for k, v in US_STATES.items()}, "US": "United States", "USA": "United States",
         "UK": "United Kingdom", "UAE": "United Arab Emirates", "NZ": "New Zealand", "NSW": "New South Wales",
         "QLD": "Queensland", "VIC": "Victoria, Australia", "TAS": "Tasmania", "ACT": "Australian Capital Territory",
         "NYC": "New York City Metropolitan Area", "SF": "San Francisco Bay Area", "LA": "Los Angeles Metropolitan Area",
         "DFW": "Dallas-Fort Worth Metroplex", "APAC": "Asia Pacific", "EMEA": "EMEA", "LATAM": "Latin America",
         "ANZ": ["Australia", "New Zealand"], "DACH": ["Germany", "Austria", "Switzerland"]}
NAMES = {  # lower-case phrase -> LinkedIn search text (or a list of them)
    **{v.lower(): v for k, v in US_STATES.items() if k != "DC"},
    "washington dc": "Washington DC", "washington d.c.": "Washington DC", "d.c.": "Washington DC",
    "washington state": "Washington", "the us": "United States", "the u.s.": "United States", "u.s.": "United States",
    "u.s.a.": "United States", "united states": "United States", "america": "United States", "the states": "United States",
    "the uk": "United Kingdom", "u.k.": "United Kingdom", "united kingdom": "United Kingdom", "britain": "United Kingdom",
    "great britain": "United Kingdom", "bay area": "San Francisco Bay Area", "silicon valley": "San Francisco Bay Area",
    "north america": "North America", "latin america": "Latin America", "south america": "South America",
    "middle east": "Middle East", "asia pacific": "Asia Pacific", "nordics": ["Sweden", "Norway", "Denmark", "Finland"],
    "benelux": ["Belgium", "Netherlands", "Luxembourg"], "new south wales": "New South Wales",
    "western australia": "Western Australia", "south australia": "South Australia",
    "northern territory": "Northern Territory", "gold coast": "Gold Coast", "sunshine coast": "Sunshine Coast",
    "new york city": "New York City Metropolitan Area", "hong kong": "Hong Kong", "tel aviv": "Tel Aviv",
    "cape town": "Cape Town", "mexico city": "Mexico City", "buenos aires": "Buenos Aires", "sao paulo": "Sao Paulo",
    "são paulo": "Sao Paulo", "abu dhabi": "Abu Dhabi", "salt lake city": "Salt Lake City",
    "kansas city": "Kansas City", "st. louis": "St. Louis", "st louis": "St. Louis", "las vegas": "Las Vegas",
    "los angeles": "Los Angeles Metropolitan Area", "san francisco": "San Francisco Bay Area",
    "san diego": "San Diego", "san jose": "San Jose", "san antonio": "San Antonio", "new orleans": "New Orleans",
    "south africa": "South Africa", "new zealand": "New Zealand", "saudi arabia": "Saudi Arabia",
    "south korea": "South Korea", "united arab emirates": "United Arab Emirates", "costa rica": "Costa Rica",
}
for one in ("""Australia Canada India Singapore Germany France Spain Italy Netherlands Ireland Sweden Norway Denmark
    Finland Switzerland Austria Belgium Poland Portugal Israel Japan China Brazil Mexico Argentina Chile Colombia
    Nigeria Kenya Egypt Qatar Philippines Indonesia Malaysia Thailand Vietnam Pakistan Bangladesh Turkey Greece
    Romania Ukraine Estonia Luxembourg Europe Asia Africa Oceania England Scotland Wales Queensland Victoria Tasmania
    Chicago Houston Dallas Austin Phoenix Philadelphia Seattle Denver Boston Atlanta Miami Nashville Charlotte
    Raleigh Minneapolis Detroit Portland Orlando Tampa Pittsburgh Columbus Indianapolis Baltimore Sacramento
    Toronto Vancouver Montreal Calgary Ottawa London Manchester Edinburgh Glasgow Dublin Paris Berlin Munich
    Hamburg Amsterdam Rotterdam Madrid Barcelona Milan Rome Stockholm Copenhagen Oslo Helsinki Zurich Geneva
    Lisbon Warsaw Prague Vienna Brussels Sydney Melbourne Brisbane Perth Adelaide Canberra Hobart Darwin
    Newcastle Wollongong Geelong Auckland Wellington Christchurch Tokyo Seoul Shanghai Beijing Shenzhen Bangalore
    Bengaluru Mumbai Delhi Hyderabad Chennai Pune Gurgaon Noida Dubai Riyadh Doha Johannesburg Lagos Nairobi
    Bogota Lima Santiago Jakarta Manila Bangkok Kuala Lumpur""").split():
    NAMES.setdefault(one.lower(), one)
PLACE_STOP = {"saas", "b2b", "b2c", "ai", "it", "hr", "pr", "tech", "fintech", "healthtech", "edtech", "proptech",
              "insurtech", "martech", "healthcare", "marketing", "sales", "finance", "linkedin", "web3", "crypto",
              "series", "seed", "enterprise", "the", "a", "an"}
PREP = r"(?:based\s+in|located\s+in|living\s+in|working\s+in|in|from|across|around|near|within|throughout)"


def _span_out(text: str, a: int, b: int) -> str:
    return text[:a] + " " * (b - a) + text[b:]


def find_places(text: str) -> tuple[list[str], str]:
    found, work = [], text
    # "Austin, TX" or "Portland, Oregon": one place
    states = "|".join(list(US_STATES) + [re.escape(v) for v in US_STATES.values()])
    for m in re.finditer(rf"(?:(?i:\b{PREP})\s+)?\b([A-Z][\w.'\-]*(?:\s+[A-Z][\w.'\-]*){{0,2}}),\s*({states})\b", work):
        st = US_STATES.get(m.group(2), m.group(2))
        found.append(f"{m.group(1)}, {st}")
        work = _span_out(work, m.start(), m.end())
    # spelled-out names, longest first
    for name in sorted(NAMES, key=len, reverse=True):
        for m in re.finditer(rf"(?i)(?:\b{PREP}\s+)?(?<![\w.])({re.escape(name)})(?![\w])", work):
            val = NAMES[name]
            if name in ("victoria", "georgia", "washington") and re.search(r"(?i)\b(british columbia|canada|tbilisi)\b", text):
                continue
            if name == "america" and re.search(r"(?i)\bof\s+$", work[:m.start(1)]):
                continue
            found += val if isinstance(val, list) else [val]
            work = _span_out(work, m.start(), m.end())
    # upper-case codes after a preposition, a comma, a slash, "and" or "or"
    for code in sorted(CODES, key=len, reverse=True):
        rx = rf"(?:(?i:\b(?:{PREP}|and|or)\s+)|,\s*|/\s*)(?:the\s+)?({code})\b"
        if code in ("US", "USA", "UK", "UAE", "NYC", "APAC", "EMEA", "LATAM", "ANZ", "DACH", "DFW", "NSW", "QLD"):
            rx = rf"(?:(?i:\b{PREP}\s+)(?:the\s+)?)?\b({code})\b"
        for m in re.finditer(rx, work):
            val = CODES[code]
            found += val if isinstance(val, list) else [val]
            work = _span_out(work, m.start(), m.end())
    return list(dict.fromkeys(found)), work


def unknown_places(text: str) -> list[tuple[str, int, int]]:
    """Capitalised phrases after a preposition that the gazetteer does not know."""
    out = []
    for m in re.finditer(rf"(?i:\b{PREP})\s+([A-Z][\w.'\-]*(?:\s+[A-Z][\w.'\-]*){{0,2}})", text):
        phrase = m.group(1).strip(" .,")
        nxt = text[m.end():m.end() + 14].lower()
        if phrase.lower() in PLACE_STOP or re.match(r"\s*(companies|company|firms|startups|businesses|brands|agencies|industry|sector|space)\b", nxt):
            continue
        out.append((phrase, m.start(), m.end()))
    return out


# ------------------------------------------------------------------ reading a sentence
SENIORITY_RX = [
    (r"\b(c-?level|c-?suite|cxos?|chiefs?(?:\s+\w+)?\s+officers?|ceos?|cmos?|cfos?|ctos?|coos?|cros?|cios?|cpos?|chros?)\b", ["310"]),
    (r"\b(vps?|svps?|evps?|vice[- ]presidents?)\b", ["300"]),
    (r"\b(directors?|heads?\s+of|heads?)\b", ["220"]),
    (r"\b(managers?)\b", ["210", "200"]),
    (r"\b(founders?|co-?founders?|owners?|managing\s+partners?)\b", ["320"]),
    (r"\b(senior|sr\.?)\b", ["120"]),
    (r"\b(entry[- ]level|junior|jr\.?|graduates?|grads?|interns?)\b", ["110"]),
    (r"\b(leaders?|leadership|decision[- ]makers?|executives?|execs?)\b", ["220", "300", "310"]),
]
GENERIC_SENIORITY = re.compile(r"(?i)\b(leaders?|leadership|decision[- ]makers?|executives?|execs?)\b")
FUNCTION_RX = [  # matched case-sensitively: words carry (?i:), acronyms like IT and PR do not
    (r"(?i)\b(marketing|marketers?|cmos?|growth\s+marketing|demand\s+gen(?:eration)?|brand\s+managers?)\b", "15"),
    (r"(?i)\b(sales|sellers|account\s+executives?|aes|sdrs?|bdrs?|cros?|revenue)\b", "25"),
    (r"(?i)\b(business\s+development|biz\s*dev|partnerships)\b", "4"),
    (r"(?i)\b(engineering|engineers?|developers?|ctos?|software)\b", "8"),
    (r"\b((?i:information\s+technology|cios?)|IT)\b", "13"),
    (r"(?i)\b(finance|financial|cfos?|fp&a|controllers?)\b", "10"),
    (r"(?i)\b(accounting|accountants?)\b", "1"),
    (r"\b((?i:human\s+resources|people\s+ops|talent(?:\s+acquisition)?|recruiters?|recruiting|chros?)|HR)\b", "12"),
    (r"(?i)\b(operations|ops|coos?)\b", "18"),
    (r"(?i)\b(product\s+(?:managers?|management|leaders?|owners?)|cpos?)\b", "19"),
    (r"(?i)\b(legal|lawyers?|counsel|attorneys?)\b", "14"),
    (r"(?i)\b(customer\s+success|customer\s+support|support)\b", "26"),
    (r"(?i)\b(designers?|design)\b", "3"),
    (r"(?i)\b(researchers?|research)\b", "24"),
    (r"(?i)\b(consultants?|consulting)\b", "6"),
    (r"(?i)\b(procurement|purchasing|buyers?)\b", "21"),
    (r"\b((?i:communications|comms|public\s+relations)|PR)\b", "16"),
    (r"(?i)\b(project\s+managers?|program\s+managers?)\b", "20"),
]
SIZE_WORDS = [
    (r"\b(start-?ups?)\b", "BCD"), (r"\b(small\s+(?:businesses|companies|firms)|smbs?|smes?)\b", "BCD"),
    (r"\b(mid-?market|mid-?sized?|medium-?sized?)\b(?:\s+(?:companies|firms|businesses))?", "DEF"),
    (r"\b(large\s+enterprises?|enterprises|enterprise\s+(?:companies|firms|organi[sz]ations|businesses)|large\s+companies|big\s+companies|fortune\s+500|corporates)\b", "GHI"),
    (r"\b(self-?employed|freelancers?|solopreneurs?)\b", "A"),
]
SIGNAL_RX = {
    "changed_jobs": r"\b(?:changed|switched|new)\s+(?:jobs?|roles?|positions?|companies)\b|\b(?:recently|just)\s+(?:joined|hired|started|moved|promoted)\b|\bnew\s+in\s+(?:the\s+|their\s+)?(?:role|job)\b|\bjob\s+changers?\b",
    "posted_recently": r"\b(?:posted|posting|post|posts)\s+(?:on|to)\s+linkedin\b|\bactive\s+on\s+linkedin\b|\b(?:recently\s+posted|posting\s+recently|who\s+post(?:s|ed)?)\b",
    "open_to_work": r"\bopen\s+to\s+(?:work|new\s+(?:roles?|opportunities|jobs?))\b|#?opentowork\b|\bjob\s*seekers?\b|\b(?:looking|searching|seeking)\s+(?:for\s+)?(?:work|(?:a\s+)?(?:new\s+)?(?:jobs?|roles?|positions?|opportunit(?:y|ies)|employment))\b|\bjob\s+hunting\b|\bunemployed\b|\bavailable\s+for\s+hire\b",
    "hiring": r"(?:\b(?:who\s+are|are|currently|actively)\s+)?#?\bhiring\b(?!\s+managers?)",
    "open_profile": r"\bopen\s+profiles?\b|\bfree\s+inmails?\b|\binmail\s+for\s+free\b",
}
FILLER = re.compile(r"(?i)\b(find|get|show|list|give|search|look(?:ing)?\s+for|me|us|who|whom|that|which|are|is|were|have|has|with|"
                    r"work(?:s|ing)?|based|located|living|people|persons?|profiles?|contacts?|leads?|prospects?|"
                    r"professionals?|folks|individuals|someone|anyone|all|any|some|the|a|an|in|at|on|from|of|for|"
                    r"to|and|or|companies|company|firms?|businesses|employees|staff|linkedin|currently|recently|"
                    r"within|across|around|near|between|over|under|greater|area|region|metro|metropolitan|guys|peeps)\b")


VOCAB = """marketing marketer sales seller engineering engineer developer designer design finance financial accounting
    accountant operations product manager management director founder cofounder owner recruiter recruiting consultant
    consulting analyst executive leadership leader customer success support research researcher scientist startup
    enterprise experience opportunities opportunity seeking looking hiring employees companies company business
    development partnerships growth brand content digital performance demand generation communications strategy
    strategist specialist coordinator associate senior junior fresher graduate intern officer president vice head
    software data analytics insurance healthcare fintech""".split()


def fix_typos(text: str) -> tuple[str, list[list[str]]]:
    """Correct misspelt domain words ('makreting' -> 'marketing'). Lower-case words only, so names stay."""
    fixes = []
    def sub(m):
        w = m.group(0)
        if len(w) < 6 or w in VOCAB or singular(w) in VOCAB or w in NAMES:
            return w
        hit = difflib.get_close_matches(w, VOCAB, 1, 0.84)
        if hit and hit[0] != w:
            fixes.append([w, hit[0]])
            return hit[0]
        return w
    return re.sub(r"\b[a-z]{6,}\b", sub, text), fixes


def parse_query(text: str) -> dict:
    """Read a sentence into filters. Pure: no network."""
    f = {"text": text.strip(), "keywords": "", "places": [], "company": None, "seniority": [], "functions": [],
         "headcount": [], "experience": [], "count": 25, "mode": "auto",
         **{k: False for k in SIGNALS}}
    fixed, f["_corrections"] = fix_typos(text.strip())
    work = " " + fixed + " "

    m = re.match(r"(?i)\s*(?:please\s+)?(?:find|get|show|list|give|search\s+for)?\s*(?:me\s+)?(?:the\s+)?(?:top\s+)?(\d{1,3})\b(?!\s*(?:\+|-|–|to)?\s*\d*\s*(?:employees|staff|people\s+compan|years?|yrs?))", work)
    if m:
        f["count"] = max(1, min(int(m.group(1)), MAX_COUNT))
        work = _span_out(work, m.start(1), m.end(1))

    for m in re.finditer(r"(?i)\b(?:looking|searching|seeking|hunting)\s+(?:for\s+)?(?:a\s+|an\s+)?(?:new\s+)?((?:[a-z&-]+\s+){1,2}?)(?:jobs?|roles?|positions?|openings?|opportunit(?:y|ies)|employment|work)\b", work):
        f["open_to_work"] = True
        mid = m.group(1)
        work = work[:m.start()] + " " + mid + " " * (m.end() - m.start() - len(mid) - 1) + work[m.end():]
    for key, rx in SIGNAL_RX.items():
        for m in re.finditer(rx, work, re.I):
            f[key] = True
            work = _span_out(work, m.start(), m.end())

    hc = set()
    num = r"(\d[\d,]*)\s*(k)?"
    staff = r"\s*(?:employees|staff|people|headcount|person|ftes?)\b"
    for m in re.finditer(rf"(?i)(?:with\s+)?{num}\s*(?:-|–|to)\s*{num}{staff}", work):
        lo = int(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        hi = int(m.group(3).replace(",", "")) * (1000 if m.group(4) else 1)
        hc |= {c for c, (a, b) in HEAD_RANGE.items() if max(lo, a) < min(hi, b) or a <= lo <= b and a <= hi <= b}
        work = _span_out(work, m.start(), m.end())
    for m in re.finditer(rf"(?i)(?:with\s+)?(?:under|fewer\s+than|less\s+than|<)\s*{num}{staff}", work):
        hi = int(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        hc |= {c for c, (a, b) in HEAD_RANGE.items() if a < hi}
        work = _span_out(work, m.start(), m.end())
    for m in re.finditer(rf"(?i)(?:with\s+)?(?:(?:over|more\s+than|>)\s*{num}|{num}\s*\+){staff}", work):
        g = [x for x in m.groups() if x is not None]
        lo = int(g[0].replace(",", "")) * (1000 if len(g) > 1 and g[1] else 1)
        hc |= {c for c, (a, b) in HEAD_RANGE.items() if b > lo}
        work = _span_out(work, m.start(), m.end())
    for rx, codes in SIZE_WORDS:
        for m in re.finditer(rx, work, re.I):
            hc |= set(codes)
            work = _span_out(work, m.start(), m.end())
    f["headcount"] = sorted(hc)

    ex = set()
    for m in re.finditer(r"(?i)(?:with\s+)?(?:(?:over|more\s+than)\s*(\d+)|(\d+)\s*\+|(\d+)\s*(?:-|–|to)\s*(\d+))\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|exp)\b", work):
        a, b, c, d = m.groups()
        lo, hi = (float(a or b), 99) if (a or b) else (float(c), float(d))
        ex |= {k for k, (x, y) in EXP_RANGE.items() if max(lo, x) <= min(hi, y)}
        work = _span_out(work, m.start(), m.end())
    for m in re.finditer(r"(?i)(?:with\s+)?(?:(max(?:imum)?|up\s+to|under|less\s+than|at\s+most|no\s+more\s+than|fewer\s+than|<)|(min(?:imum)?|at\s+least|over|more\s+than))\s*(\d+)\s*(?:years?|yrs?)(?:\s+of)?(?:\s+(?:experience|exp))?\b", work):
        n = float(m.group(3))
        if m.group(1):
            hi = n - 0.01 if re.match(r"(?i)under|less|fewer|<", m.group(1)) else n
            ex |= {k for k, (x, y) in EXP_RANGE.items() if x <= hi}
            f["experience_max"] = hi
        else:
            ex |= {k for k, (x, y) in EXP_RANGE.items() if y >= n}
        work = _span_out(work, m.start(), m.end())
    for m in re.finditer(r"(?i)\b(freshers?|fresh\s+graduates?|new\s+grads?|recent\s+graduates?)\b", work):
        ex |= {"1", "2"}
        f["experience_max"] = f.get("experience_max") or 2
        work = _span_out(work, m.start(), m.end())
    f["experience"] = sorted(ex, key=int)

    m = re.search(r"(?:\bat|@)\s+([A-Z][\w&.\-]*(?:\s+(?:(?:of|and|the|for|de|&)\s+)?[A-Z][\w&.\-]*){0,4})\b(?!\s+(?:companies|company|firms|startups|businesses|brands|agencies))", work)
    if m and m.group(1).lower() not in PLACE_STOP and m.group(1).lower() not in NAMES:
        f["company"] = m.group(1).strip()
        work = _span_out(work, m.start(), m.end())

    places, work = find_places(work)
    f["places"] = places
    f["_unknown_places"] = [p for p, _, _ in unknown_places(work)]  # checked against LinkedIn at search time

    for rx, ids in SENIORITY_RX:
        if re.search(rx, work, re.I):
            f["seniority"] += [i for i in ids if i not in f["seniority"]]
    for rx, fid in FUNCTION_RX:
        if re.search(rx, work) and fid not in f["functions"]:
            f["functions"].append(fid)

    kw = GENERIC_SENIORITY.sub(" ", work)
    kw = re.sub(r"(?i)\b(industry|sector|space)\b", " ", kw)
    kw = FILLER.sub(" ", kw)
    kw = re.sub(r"[^\w&+#./' -]", " ", kw)
    words = [singular(w) for w in kw.split()]
    f["keywords"] = " ".join(w for i, w in enumerate(words) if w.lower() not in {x.lower() for x in words[:i]}).strip(" -,.")
    return f


KEEP_S = {"sales", "saas", "ops", "devops", "news", "series", "aws", "ads", "paas", "iaas", "ehs", "hcps", "kpis"}


def singular(w: str) -> str:
    """Job titles are singular on LinkedIn: 'Heads' -> 'Head', 'CMOs' -> 'CMO', 'agencies' -> 'agency'."""
    lw = w.lower()
    if len(w) < 4 or lw in KEEP_S or w.isupper() or not lw.endswith("s") or lw.endswith(("ss", "us", "is", "ics", "ions", "ces", "ses", "xes")):
        return w
    if lw.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    return w[:-1]


def detailed_keywords(f: dict) -> str:
    """Keywords for lead search: drop words that became seniority or function filters."""
    kw = f.get("keywords") or ""
    if f.get("seniority"):
        for rx, _ in SENIORITY_RX:
            kw = re.sub(rx, " ", kw, flags=re.I)
    if f.get("functions"):
        for rx, _ in FUNCTION_RX:
            kw = re.sub(rx, " ", kw)
    return re.sub(r"\s+", " ", kw).strip()


def choose_mode(f: dict) -> tuple[str, list[str]]:
    need = [SIGNALS.get(k, {"headcount": "company size", "experience": "years of experience"}.get(k, k))
            for k in DETAILED_ONLY if f.get(k)]
    if len(f.get("places") or []) > 1:
        need.append("several places")
    if f.get("mode") in ("quick", "detailed", "sweep"):
        return f["mode"], need
    blockers = [k for k in ("headcount", "changed_jobs", "posted_recently", "open_profile") if f.get(k)]
    if f.get("open_to_work") and not blockers and len(f.get("places") or []) <= 1:
        return "sweep", []  # job seekers say so in their headline; experience is checked afterwards
    return ("detailed" if need else "quick"), need


def reading(f: dict, mode: str, geo: list[dict]) -> list[list[str]]:
    r = []
    for a, b in f.get("_corrections") or []:
        r.append(["Read", f"{a} as {b}"])
    kw = f["keywords"] if mode in ("quick", "sweep") else detailed_keywords(f)
    if kw:
        r.append(["Keywords", kw])
    if geo:
        r.append(["Place", "; ".join(g["title"] for g in geo)])
    if f.get("company"):
        r.append(["Company", f["company"]])
    if f.get("seniority"):
        r.append(["Seniority", ", ".join(SENIORITY[s] for s in f["seniority"] if s in SENIORITY)])
    if f.get("functions"):
        r.append(["Function", ", ".join(FUNCTIONS[x] for x in f["functions"] if x in FUNCTIONS)])
    if f.get("headcount"):
        r.append(["Company size", ", ".join(HEADCOUNT[c] for c in f["headcount"] if c in HEADCOUNT)])
    if f.get("experience"):
        r.append(["Experience", ", ".join(EXPERIENCE[e] for e in f["experience"] if e in EXPERIENCE)
                  + (f" (then checked: at most {f['experience_max']:g} years)" if f.get("experience_max") else "")])
    sig = [v for k, v in SIGNALS.items() if f.get(k)]
    if sig:
        r.append(["Signals", ", ".join(sig)])
    r.append(["How many", str(f.get("count", 25))])
    return r


# ------------------------------------------------------------------ searching
def resolve_places(t: pf.Treg, f: dict) -> list[dict]:
    """Turn place names into LinkedIn location ids (free). A capitalised word the
    reader only guessed was a place counts once LinkedIn knows it; it then leaves the keywords."""
    out, guesses = [], list(f.pop("_unknown_places", None) or [])
    for name in list(f.get("places") or []) + guesses:
        d = t.call("geo", "harvestapi.linkedin.geo.search", query={"search": name})
        els = (d or {}).get("elements") or []
        if not els:
            continue
        top = els[0]
        if name in guesses:
            if not top.get("title", "").lower().startswith(name.lower()):
                continue
            f["places"] = list(f.get("places") or []) + [name]
            f["keywords"] = re.sub(r"\s+", " ", re.sub(rf"(?i)\b{re.escape(name)}\b", " ", f.get("keywords") or "")).strip()
        if not any(g["geoId"] == str(top["geoId"]) for g in out):
            out.append({"name": name, "geoId": str(top["geoId"]), "title": top.get("title") or name})
    return out


def _quick_row(e: dict) -> dict | None:
    url = e.get("linkedinUrl") or (f"https://www.linkedin.com/in/{e['publicIdentifier']}" if e.get("publicIdentifier") else None)
    if e.get("hidden") or not url:
        return None
    loc = e.get("location")
    return {"name": e.get("name"), "headline": e.get("position"), "title": None, "company": None,
            "location": loc.get("linkedinText") if isinstance(loc, dict) else loc, "linkedin_url": url}


def _detailed_row(e: dict) -> dict | None:
    if not e.get("linkedinUrl"):
        return None
    cur = next((p for p in e.get("currentPositions") or [] if p.get("current", True)), {}) or {}
    ten = cur.get("tenureAtPosition") or {}
    months = (ten.get("numYears") or 0) * 12 + (ten.get("numMonths") or 0) if ten else None
    loc = e.get("location")
    return {"name": " ".join(x for x in [e.get("firstName"), e.get("lastName")] if x), "headline": None,
            "title": cur.get("title"), "company": cur.get("companyName"),
            "company_linkedin": cur.get("companyLinkedinUrl"),
            "location": loc.get("linkedinText") if isinstance(loc, dict) else loc,
            "linkedin_url": e["linkedinUrl"], "months_in_role": months,
            "open_profile": bool(e.get("openProfile")), "premium": bool(e.get("premium"))}


def run_page(t: pf.Treg, f: dict, mode: str, geo: list[dict], page: int) -> tuple[list[dict], int | None]:
    extra = [w for w, on in (("seeking opportunities", f.get("open_to_work")), ("hiring", f.get("hiring"))) if on]
    if mode == "quick":
        q = {"page": str(page)}
        kw = " ".join([f.get("keywords") or ""] + extra).strip()
        if kw:
            q["search"] = kw
        if geo:
            q["geoId"] = geo[0]["geoId"]
        if f.get("company"):
            q["keywordsCompany"] = f["company"]
        d = t.call("search_quick", "harvestapi.linkedin.profile.search", query=q)
        total = ((d or {}).get("pagination") or {}).get("totalResultCount")
        return [r for r in map(_quick_row, (d or {}).get("elements") or []) if r], total
    q = {"page": str(page)}
    kw = " ".join([detailed_keywords(f), f.get("company") or ""] + extra).strip()
    if kw:
        q["search"] = kw
    if geo:
        q["geoIds"] = ",".join(g["geoId"] for g in geo)
    for key, param in (("seniority", "seniorityLevelIds"), ("functions", "functionIds"),
                       ("headcount", "companyHeadcount"), ("experience", "yearsOfExperienceIds")):
        if f.get(key):
            q[param] = ",".join(f[key])
    if f.get("changed_jobs"):
        q["recentlyChangedJobs"] = "true"
    if f.get("posted_recently"):
        q["postedOnLinkedin"] = "true"
    d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query=q)
    total = ((d or {}).get("pagination") or {}).get("totalElements")
    rows = [r for r in map(_detailed_row, (d or {}).get("elements") or []) if r]
    if f.get("open_profile"):
        rows = [r for r in rows if r.get("open_profile")]
    return rows, total


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def career_years(exp: list[dict]) -> float | None:
    """Years since the earliest job start on the profile."""
    starts = []
    for e in exp:
        sd = e.get("startDate") or {}
        y = sd.get("year")
        if isinstance(y, int) and 1950 < y <= dt.date.today().year:
            starts.append(y * 12 + MONTHS.get(str(sd.get("month") or "jan")[:3].lower(), 1) - 1)
    if not starts:
        return None
    t = dt.date.today()
    return round(max(0, (t.year * 12 + t.month - 1) - min(starts)) / 12, 1)


OTW_HEADLINE = re.compile(r"(?i)\b(seeking|looking\s+for|open\s+to\s+(?:work|new|opportunit\w*)|#?opentowork|available\s+for"
                          r"|career\s+break|between\s+roles|in\s+transition|actively\s+looking|job\s+hunting)\b")
HIRING_HEADLINE = re.compile(r"(?i)(#hiring\b|\bwe'?re\s+hiring\b|\bnow\s+hiring\b|\bhiring\b(?!\s+managers?))")


def verify(t: pf.Treg, rows: list[dict], f: dict) -> None:
    """Check each person's open-to-work and hiring flags; fill in headline and public URL.

    Evidence is either the LinkedIn badge (the profile flag) or the person's own
    headline. People who show open to work only to recruiters are invisible to both."""
    def one(r):
        slug = pf.slug_of(r["linkedin_url"])
        key = "profileId" if (slug or "").startswith("ACwAA") else "publicIdentifier"
        d = t.call("verify", "harvestapi.linkedin.user.profile", query={key: slug})
        el = (d or {}).get("element") or {}
        if not el:
            return
        yrs = career_years(el.get("experience") or [])
        r["years_experience"] = yrs if yrs is not None else 0.0  # a checked profile with no jobs listed
        r["open_to_work"] = bool(el.get("openToWork"))
        r["hiring"] = bool(el.get("hiring"))
        r["checked"] = True
        r["headline"] = r.get("headline") or el.get("headline")
        loc = el.get("location") or {}
        r["location"] = r.get("location") or (loc.get("linkedinText") if isinstance(loc, dict) else loc)
        cur = next(iter(el.get("experience") or []), {}) or {}
        r["profile_title"], r["profile_company"] = cur.get("position"), cur.get("companyName")
        if el.get("linkedinUrl"):
            r["linkedin_url"] = el["linkedinUrl"].rstrip("/")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, rows))
    for r in rows:
        for key, rx in (("open_to_work", OTW_HEADLINE), ("hiring", HIRING_HEADLINE)):
            if r.get(key):
                r[key + "_evidence"] = "LinkedIn badge"
            elif not r.get(key + "_evidence") and rx.search(r.get("headline") or ""):
                r[key + "_evidence"] = "headline"


SEEKER_PHRASES = ["seeking opportunities", "looking for opportunities", "actively looking", "aspiring", "fresher",
                  "graduate seeking"]
ASPIRING_HL = re.compile(r"(?i)\b(aspiring|freshers?|immediate\s+joiner|open_to_work)\b")
ROLE_HL = {
    "15": r"marketing|marketer|seo|sem|smm|social\s+media|content|brand(?:ing)?|growth|digital|performance|ppc|advertising"
          r"|campaigns?|communications?|pr|media|e-?commerce|crm|market\s+research|copywrit\w*",
    "25": r"sales|business\s+development|bd[er]?|account\s+(?:executive|manager)|sdr|bdr|inside\s+sales|pre-?sales",
    "8": r"engineer\w*|developer|software|programmer|sde",
    "3": r"design\w*|ux|ui|product\s+design",
    "12": r"hr|human\s+resources|talent|recruit\w*|people",
    "10": r"finance|financial|analyst|accounts?|ca\b|cfa",
}
SENIOR_HL = re.compile(r"(?i)\b(senior|sr\.?|lead|head|manager|director|vp|vice\s+president|chief|cmo|founder|co-?founder|"
                       r"principal)\b|\b(?:[4-9]|[1-3]\d)\s*\+?\s*(?:years?|yrs?)\b")
JUNIOR_HL = re.compile(r"(?i)\b(freshers?|students?|interns?|internship|trainee|graduates?|grad|aspiring|entry[- ]level|junior|jr\.?|"
                       r"mba|bba|pgdm|pgpm|b\.?com|bcom|undergrad\w*|20(?:2[5-9]|3\d))\b|\b[0-3]\s*\+?\s*(?:years?|yrs?)\b")


def experience_hint(headline: str) -> str | None:
    """A guess from the headline, used only where the profile was not checked."""
    sen, jun = bool(SENIOR_HL.search(headline or "")), bool(JUNIOR_HL.search(headline or ""))
    return "junior" if jun and not sen else "senior" if sen and not jun else None


def role_regex(f: dict):
    parts = [ROLE_HL[x] for x in f.get("functions") or [] if x in ROLE_HL]
    if not parts:
        toks = [re.escape(w) for w in (f.get("keywords") or "").lower().split() if len(w) > 2]
        parts = ["|".join(toks)] if toks else []
    return re.compile(rf"(?i)\b({'|'.join(parts)})\b") if parts else None


def _quick(t: pf.Treg, kw: str, geo: list[dict], company: str | None, page: int):
    q = {"page": str(page), "search": kw}
    if geo:
        q["geoId"] = geo[0]["geoId"]
    if company:
        q["keywordsCompany"] = company
    d = t.call("search_quick", "harvestapi.linkedin.profile.search", query=q)
    return [r for r in map(_quick_row, (d or {}).get("elements") or []) if r], ((d or {}).get("pagination") or {}).get("totalResultCount")


def seeker_sweep(t: pf.Treg, f: dict, geo: list[dict], start: int, want: int, sup: set):
    """People looking for work say so in their headline. Search the phrases they use, page by page,
    until enough headlines confirm it. Costs about US$0.0001 a person."""
    base = (f.get("keywords") or "").strip()
    role = role_regex(f)
    active = {p: True for p in SEEKER_PHRASES}
    rows, seen, best_total, hidden, page = [], set(), 0, 0, start
    with ThreadPoolExecutor(4) as ex:
        while page < start + SWEEP_ROUNDS and any(active.values()):
            phrases = [p for p, on in active.items() if on]
            got = list(ex.map(lambda p: (p, _quick(t, f"{base} {p}".strip(), geo, f.get("company"), page)), phrases))
            for p, (rs, tot) in got:
                best_total = max(best_total, tot or 0)
                if len(rs) < 8:
                    active[p] = False
                for r in rs:
                    k = (pf.slug_of(r["linkedin_url"]) or r["linkedin_url"]).lower()
                    if k in seen:
                        continue
                    seen.add(k)
                    if pf.suppressed(sup, r["linkedin_url"], r.get("name")):
                        hidden += 1
                        continue
                    hl = r.get("headline") or ""
                    r["matched_phrase"] = p
                    if OTW_HEADLINE.search(hl):
                        r["open_to_work_evidence"] = "headline"
                    elif ASPIRING_HL.search(hl):
                        r["open_to_work_evidence"] = "headline: aspiring or fresher"
                    r["role_in_headline"] = bool(role.search(hl)) if role else None
                    r["experience_hint"] = experience_hint(hl)
                    rows.append(r)
            page += 1
            if sum(1 for r in rows if r.get("open_to_work_evidence") and r.get("role_in_headline") is not False) >= want:
                break
    return rows, best_total, (page if any(active.values()) else None), hidden


def finalize(rows: list[dict], f: dict) -> None:
    """Say why each row is or isn't a match, and put matches first."""
    cap = f.get("experience_max")
    for r in rows:
        why = []
        if f.get("open_to_work") and not r.get("open_to_work_evidence"):
            why.append("no sign they're looking for work")
        if f.get("hiring") and not r.get("hiring_evidence"):
            why.append("no sign they're hiring")
        if r.get("role_in_headline") is False:
            why.append("role not in headline")
        if cap is not None and r.get("years_experience") is not None:
            r["over_experience"] = r["years_experience"] > cap + 0.5
            if r["over_experience"]:
                why.append(f"{r['years_experience']:g} years experience")
        elif cap is not None and r.get("experience_hint") == "senior":
            why.append("headline suggests more experience")
        elif cap is not None and r.get("experience_hint") is None:
            why.append("experience not checked, and the headline gives no clue")
        r["experience_basis"] = ("checked" if r.get("years_experience") is not None
                                 else f"headline: {r['experience_hint']}" if r.get("experience_hint") else "") if cap is not None else ""
        r["why_not"] = "; ".join(why)
        r["unconfirmed"] = bool(why)
    rows.sort(key=lambda r: (r["unconfirmed"], r.get("open_to_work_evidence") != "LinkedIn badge",
                             r.get("years_experience") is None, r.get("years_experience") or 0))


def search(filters: dict | None = None, text: str | None = None, page: int = 1, budget: float = 0.5,
           out: str | None = None, fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(filters) if filters else parse_query(text or "")
    if filters and text and not filters.get("text"):
        f["text"] = text
    f["count"] = max(1, min(int(f.get("count") or 25), MAX_COUNT))
    outp = Path(out or HERE / "out")
    t = pf.Treg(budget, outp / "cache", fresh, dry_run)
    sup = pf.load_suppression(HERE / "suppress.txt")
    mode, need = choose_mode(f)
    geo = resolve_places(t, f)
    notes = []
    if f.get("places") and not geo and not dry_run:
        notes.append("Could not match the place on LinkedIn; searched everywhere.")
    if mode == "quick":
        dropped = [n for n, on in (("seniority", f.get("seniority")), ("function", f.get("functions"))) if on]
        if dropped:
            notes.append(f"Quick search has no {' or '.join(dropped)} filter, so those words stay as keywords. Use detailed for exact filters.")
        if len(geo) > 1:
            notes.append(f"Quick search takes one place; used {geo[0]['title']}.")
    elif need and f.get("mode") != "detailed":
        notes.append("Detailed search because of: " + ", ".join(need) + ".")
    if mode == "detailed" and f.get("company"):
        notes.append("Detailed search matches the company name as a keyword.")
    if f.get("open_to_work") or f.get("hiring"):
        notes.append("No LinkedIn search filters on open to work or hiring. Added the keyword "
                     + " and ".join(repr(w) for w, on in (("seeking opportunities", f.get("open_to_work")), ("hiring", f.get("hiring"))) if on)
                     + ", then checked each person's LinkedIn badge and headline. People who show it only to recruiters can't be seen.")

    if mode == "sweep":
        notes = [n for n in notes if not n.startswith(("No LinkedIn search filters", "Quick search has no"))]
        rows, total, next_page, hidden = seeker_sweep(t, f, geo, page, f["count"], sup)
        notes.append("Job-seeker sweep: searched the phrases people use in their headline when looking for work ("
                     + ", ".join(f"'{p}'" for p in SEEKER_PHRASES) + "), and kept people whose headline says so and names the role.")
        if f.get("experience_max") is not None and rows and not dry_run:
            fits = [r for r in rows if r.get("open_to_work_evidence") and r.get("role_in_headline") is not False]
            order = sorted(fits, key=lambda r: {None: 0, "junior": 1, "senior": 2}[r.get("experience_hint")])
            n = max(0, int((t.budget - t.spent) / 0.0025))
            check = [r for r in order if r.get("experience_hint") != "senior"][:n]
            if check:
                verify(t, check, f)
            notes.append(f"Checked real experience on {len(check)} of {len(fits)} matches (about US$0.002 each, within the budget). "
                         "The rest are judged from their headline; \"Check experience\" on the page checks more.")
        finalize(rows, f)
        res = {"status": "planned" if dry_run else "ok", "filters": f, "mode": mode, "reading": reading(f, mode, geo),
               "notes": notes, "rows": rows, "total": total, "page": page, "next_page": next_page, "suppressed": hidden,
               "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
               "cost": {"usd": round(t.spent, 5), "paid_calls": sum(1 for x in t.ledger if x["usd"] > 0),
                        "cached": sum(1 for x in t.ledger if x["note"] == "cache"), "calls": t.ledger}}
        if dry_run:
            res["plan"] = t.ledger
        return res

    size = PAGE[mode]
    pages = list(range(page, page + math.ceil(f["count"] / size)))
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda p: run_page(t, f, mode, geo, p), pages))
    rows, seen, total, hidden = [], set(), None, 0
    for rs, tot in results:
        total = total or tot
        for r in rs:
            k = (pf.slug_of(r["linkedin_url"]) or r["linkedin_url"]).lower()
            if k in seen:
                continue
            seen.add(k)
            if pf.suppressed(sup, r["linkedin_url"], r.get("name")):
                hidden += 1
                continue
            rows.append(r)
    rows = rows[:f["count"]]
    if (f.get("open_to_work") or f.get("hiring") or f.get("experience_max") is not None) and rows and not dry_run:
        verify(t, rows, f)
    if f.get("open_to_work") or f.get("hiring") or f.get("experience_max") is not None:
        finalize(rows, f)
    last_full = results and len(results[-1][0]) >= size * 0.6
    res = {"status": "planned" if dry_run else "ok", "filters": f, "mode": mode, "reading": reading(f, mode, geo),
           "notes": notes, "rows": rows, "total": total, "page": page, "next_page": pages[-1] + 1 if last_full else None,
           "suppressed": hidden, "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "cost": {"usd": round(t.spent, 5), "paid_calls": sum(1 for x in t.ledger if x["usd"] > 0),
                    "cached": sum(1 for x in t.ledger if x["note"] == "cache"), "calls": t.ledger}}
    if dry_run:
        res["plan"] = t.ledger
    return res


def check_experience(file: str, n: int = 20, budget: float = 0.1) -> dict:
    """Check real experience for the next n matches in a saved search that haven't been checked."""
    path = HERE / "out" / "searches" / file
    rec = json.loads(path.read_text())
    f = rec["filters"]
    todo = [r for r in rec["rows"] if not r.get("checked") and r.get("open_to_work_evidence")
            and r.get("role_in_headline") is not False and r.get("experience_hint") != "senior"]
    todo.sort(key=lambda r: r.get("experience_hint") != "junior")  # confirm the likely matches first
    todo = todo[:n]
    t = pf.Treg(budget, HERE / "out" / "cache", False, False)
    if todo:
        verify(t, todo, f)
    finalize(rec["rows"], f)
    rec["cost"]["usd"] = round(rec["cost"]["usd"] + t.spent, 5)
    path.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    return {"checked": len(todo), "usd": round(t.spent, 5), "rows": rec["rows"], "cost": rec["cost"]}


EXPORT_COLS = ["rank", "match", "why_not", "open_to_work_evidence", "years_experience", "experience_basis", "name",
               "current_title", "current_company", "headline", "location", "linkedin_url", "matched_phrase",
               "months_in_role", "open_profile", "work_email", "email_confidence", "x", "website", "first_job_start",
               "past_roles", "education", "top_skills", "about"]


def export_csv(rows: list[dict], path) -> int:
    """Write rows to CSV, adding career, education, skills and About from any profile already in the cache."""
    prof = {}
    for c in (HERE / "out" / "cache").glob("*.json"):
        try:
            el = json.loads(c.read_text()).get("element")
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
        if isinstance(el, dict) and el.get("linkedinUrl"):
            prof[el["linkedinUrl"].rstrip("/").lower()] = el
            if el.get("publicIdentifier"):
                prof[el["publicIdentifier"].lower()] = el
    looked = {}
    for c in (HERE / "out").glob("*.json"):
        try:
            rec = json.loads(c.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        u = ((rec.get("person") or {}).get("linkedin_url") or {}).get("value")
        if u:
            looked[u.rstrip("/").lower()] = rec
    def when(e):
        return " - ".join(x for x in [(e.get("startDate") or {}).get("text"), (e.get("endDate") or {}).get("text")] if x)
    out = []
    for i, r in enumerate(rows, 1):
        u = r["linkedin_url"].rstrip("/").lower()
        el = prof.get(u) or prof.get(u.rsplit("/in/", 1)[-1]) or {}
        exp = el.get("experience") or []
        dated = [e for e in exp if isinstance((e.get("startDate") or {}).get("year"), int)]
        first = min(dated, key=lambda e: (e["startDate"]["year"], MONTHS.get(str(e["startDate"].get("month") or "jan")[:3].lower(), 1))) if dated else None
        row = {"rank": i, "match": "no" if r.get("unconfirmed") else "yes", "why_not": r.get("why_not") or "",
               "open_to_work_evidence": r.get("open_to_work_evidence") or "", "years_experience": r.get("years_experience", ""),
               "experience_basis": r.get("experience_basis") or "", "name": r.get("name"),
               "current_title": r.get("title") or (exp[0].get("position") if exp else "") or "",
               "current_company": r.get("company") or (exp[0].get("companyName") if exp else "") or "",
               "headline": r.get("headline") or el.get("headline") or "", "location": r.get("location") or "",
               "linkedin_url": r["linkedin_url"], "matched_phrase": r.get("matched_phrase") or "",
               "months_in_role": r.get("months_in_role", ""), "open_profile": "yes" if r.get("open_profile") else "",
               "first_job_start": first["startDate"].get("text") if first else "",
               "past_roles": " | ".join(f"{e.get('position') or ''} @ {e.get('companyName') or ''} ({when(e)})" for e in exp[:8]),
               "education": " | ".join(", ".join(x for x in [e.get("schoolName"), e.get("degree"), e.get("fieldOfStudy")] if x)
                                       for e in (el.get("education") or [])[:4]),
               "top_skills": ", ".join(s.get("name") for s in (el.get("skills") or [])[:15] if isinstance(s, dict) and s.get("name")),
               "about": re.sub(r"\s+", " ", el.get("about") or "").strip()}
        lk = looked.get(u) or {}
        em, pr = lk.get("work_email") or {}, lk.get("profiles") or {}
        row.update({"work_email": em.get("value") or "", "email_confidence": em.get("confidence") or "",
                    "x": ((pr.get("x") or {}).get("value") or {}).get("url") or "",
                    "website": ((pr.get("website") or {}).get("value") or {}).get("url") or ""})
        for k, v in row.items():  # a cell starting with = + - @ would run as a spreadsheet formula
            if isinstance(v, str) and v and v[0] in "=+-@":
                row[k] = "'" + v
        out.append(row)
    if hasattr(path, "write"):
        w = csv.DictWriter(path, fieldnames=EXPORT_COLS)
        w.writeheader()
        w.writerows(out)
    else:
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=EXPORT_COLS)
            w.writeheader()
            w.writerows(out)
    return len(out)


def save(res: dict, file: str | None = None) -> str:
    d = HERE / "out" / "searches"
    d.mkdir(parents=True, exist_ok=True)
    if file and re.match(r"^[a-z0-9-]+\.json$", file) and (d / file).exists():
        old = json.loads((d / file).read_text())
        urls = {r["linkedin_url"] for r in old["rows"]}
        old["rows"] += [r for r in res["rows"] if r["linkedin_url"] not in urls]
        if any("why_not" in r for r in old["rows"]):
            finalize(old["rows"], old["filters"])
        old["next_page"] = res["next_page"]
        old["cost"]["usd"] = round(old["cost"]["usd"] + res["cost"]["usd"], 5)
        (d / file).write_text(json.dumps(old, indent=1, ensure_ascii=False))
        return file
    stem = re.sub(r"[^a-z0-9]+", "-", pf.norm(res["filters"].get("text") or "search"))[:60].strip("-") or "search"
    name = f"{stem}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    (d / name).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return name


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Find people on LinkedIn from a sentence describing them.")
    ap.add_argument("query", help='e.g. "B2B marketing leaders in Texas at companies with 50-200 staff"')
    ap.add_argument("--count", type=int, help="how many matching people to aim for (default 25, max 500)")
    ap.add_argument("--mode", choices=["auto", "quick", "detailed", "sweep"], default="auto")
    ap.add_argument("--show", type=int, default=40, help="rows to print (default 40; all are saved)")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--budget", type=float, default=0.5, help="USD ceiling for this search (default 0.50)")
    ap.add_argument("--csv", help="also write the rows to this CSV, with career, education and skills where known")
    ap.add_argument("--parse-only", action="store_true", help="show how the sentence was read; spend nothing")
    ap.add_argument("--dry-run", action="store_true", help="list the calls it would make; spend nothing")
    ap.add_argument("--fresh", action="store_true", help="ignore the cache")
    a = ap.parse_args(argv)
    f = parse_query(a.query)
    if a.count:
        f["count"] = a.count
    f["mode"] = a.mode
    if a.parse_only:
        mode, _ = choose_mode(f)
        for k, v in reading(f, mode, [{"title": p, "geoId": ""} for p in f["places"]]):
            print(f"{k:>16}: {v}")
        print(f"{'Search':>16}: {mode}")
        return 0
    res = search(f, page=a.page, budget=a.budget, fresh=a.fresh, dry_run=a.dry_run)
    for k, v in res["reading"]:
        print(f"{k:>16}: {v}")
    print(f"{'Search':>16}: {res['mode']}")
    for n in res["notes"]:
        print(f"  note: {n}")
    if a.dry_run:
        for x in res["plan"]:
            print(f"  {x['step']:<16} {x['tool']:<40} {x['note']}")
        return 0
    good = sum(1 for r in res["rows"] if not r.get("unconfirmed"))
    print(f"\nAbout {res['total'] or 0:,} match on LinkedIn; {len(res['rows'])} found, {good} fit every criterion.\n")
    for i, r in enumerate(res["rows"][:a.show], 1):
        role = ", ".join(x for x in [r.get("title"), r.get("company")] if x) or (r.get("headline") or "")[:90]
        tags = [f"{t} ({r[k + '_evidence']})" for k, t in (("open_to_work", "open to work"), ("hiring", "hiring"))
                if r.get(k + "_evidence")]
        tags += ["open profile"] if r.get("open_profile") else []
        tags += [f"{r['years_experience']:g} yrs experience"] if r.get("years_experience") is not None else []
        tags += [f"not a match: {r['why_not']}"] if r.get("why_not") else (["not confirmed"] if r.get("unconfirmed") else [])
        if r.get("months_in_role") is not None and r["months_in_role"] < 6:
            tags.append(f"{r['months_in_role']} months in role")
        print(f"{i:>3}. {r['name']} · {role} · {r.get('location') or ''}" + (f"  [{', '.join(tags)}]" if tags else ""))
        print(f"     {r['linkedin_url']}")
    name = save(res)
    if a.csv:
        export_csv(res["rows"], a.csv)
    c = res["cost"]
    print(f"\nCost US${c['usd']:.4f} over {c['paid_calls']} paid calls ({c['cached']} from cache). Saved out/searches/{name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
