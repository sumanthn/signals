"""Read a company's website and work out who buys from it: its ideal customer profile (ICP).

The homepage and up to four more pages (customers, about, solutions, product, pricing) are read as
text, about US$0.00025 a page. The company is looked up for free (its LinkedIn page, size and
industry), and so are companies like it, which are mostly its competitors. Claude reads all of it
and answers: what it sells, which companies buy it, who signs, where, which customers it names, and
which competitors to leave out.
"""
from __future__ import annotations

import csv
import difflib
import re
from concurrent.futures import ThreadPoolExecutor

import core
import llm

PAGE = 0.0004
DOMAIN_RX = re.compile(r"(?i)\b(?:https?://)?(?:www\.)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,12})(?:/[^\s,;]*)?")
NOT_DOMAIN = {"e.g", "i.e", "etc.", "vs."}
PAGE_HINTS = [("customers", r"customer|case-stud|stories|success|clients|testimonial|who-we-serve|proof"),
              ("solutions", r"solution|industr|use-case|usecase|/for-|sector"),
              ("about", r"/about|/company(?:/|$)|/who-we-are"),
              ("product", r"product|platform|features|how-it-works"),
              ("pricing", r"pricing|plans")]
SKIP_PATH = re.compile(r"(?i)blog|legal|privacy|terms|careers|jobs|help|support|login|signin|sign-in|status|press|news|"
                       r"events|webinar|podcast|docs|developer|api|cookie|contact|demo|trial|signup|partners?/|\.pdf$")
SIZES = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1001-5000", "5001-10000", "10001+"]


def domain_of(text: str | None) -> str | None:
    m = DOMAIN_RX.search(text or "")
    if not m:
        return None
    d = m.group(1).lower().rstrip(".")
    return None if d in NOT_DOMAIN or "." not in d else d


def domains_in(text: str) -> list[tuple[str, int, int]]:
    out = []
    for m in DOMAIN_RX.finditer(text or ""):
        d = m.group(1).lower().rstrip(".")
        if d not in NOT_DOMAIN and not re.fullmatch(r"[\d.]+", d):
            out.append((d, m.start(), m.end()))
    return out


# ---------------------------------------------------------------- LinkedIn industries
_IND = None


def industries() -> list[dict]:
    global _IND
    if _IND is None:
        with open(core.HERE / "data" / "linkedin_industries.csv") as fh:
            _IND = list(csv.DictReader(fh))
    return _IND


def industry_outline() -> str:
    """LinkedIn's industries as an outline. Searching one also returns everything under it: "Consumer Services" brings in every non-profit."""
    return "\n".join("- " * r["hierarchy"].count(">") + r["label"] for r in sorted(industries(), key=lambda r: r["hierarchy"].split(" > ")))


def industry_ids(labels: list[str]) -> list[tuple[str, str]]:
    by = {r["label"].lower(): r for r in industries()}
    out = []
    for lab in labels or []:
        lab = lab.split(">")[-1].strip(" -")
        r = by.get(lab.lower())
        if not r:
            m = difflib.get_close_matches(lab.lower(), list(by), n=1, cutoff=0.75)
            r = by.get(m[0]) if m else None
        if r and (r["id"], r["label"]) not in out:
            out.append((r["id"], r["label"]))
    return out


# ---------------------------------------------------------------- the website
def _clean_md(md: str) -> str:
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", lambda m: f"[image: {m.group(1)}]" if m.group(1).strip() else "", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"https?://\S+", "", md)
    md = re.sub(r"[ \t]+", " ", md)
    out, seen = [], set()
    for line in md.splitlines():
        k = line.strip().lower()
        if len(k) > 25 and k in seen:
            continue
        seen.add(k)
        out.append(line)
    return re.sub(r"\n\s*\n+", "\n", "\n".join(out)).strip()


def _scrape(t: core.Treg, url: str, links: bool = False) -> dict | None:
    body = {"url": url, "format": "md", "timeout": 25}
    if links:
        body["parse"] = {"links": True, "metadata": True}
    d = t.call("site", "crawl4ai.web.scrape", body=body, est=PAGE)
    data = (d or {}).get("data") or {}
    if not data.get("markdown"):
        return None
    return data


def pick_pages(home: dict, domain: str, n: int = 4) -> list[str]:
    links = ((home.get("parse") or {}).get("links") or {}).get("internal") or []
    hrefs = []
    for x in links:
        h = (x.get("href") if isinstance(x, dict) else x) or ""
        h = h.split("#")[0].split("?")[0].rstrip("/")
        host = core.host_of(h)
        if not h or not (host == domain or host.endswith("." + domain)) or host.split(".")[0] in ("app", "help", "status", "docs"):
            continue
        path = h.split(host, 1)[-1]
        if not path or path == "/" or SKIP_PATH.search(path) or h in hrefs:
            continue
        hrefs.append(h)
    out = []
    for _, rx in PAGE_HINTS:
        cands = sorted([h for h in hrefs if re.search(rx, h.split(core.host_of(h), 1)[-1], re.I) and h not in out],
                       key=lambda h: (h.count("/"), len(h)))
        if cands:
            out.append(cands[0])
        if len(out) >= n:
            break
    return out


def read_site(t: core.Treg, domain: str, extra_pages: int = 4) -> list[dict]:
    home = _scrape(t, f"https://{domain}", links=True) or _scrape(t, f"https://www.{domain}", links=True)
    if not home:
        d = t.call("site", "treg.web.extract", body={"url": f"https://{domain}"}, est=0.01)
        text = ((d or {}).get("output") or {}).get("markdown") or ((d or {}).get("output") or {}).get("text")
        return [{"url": f"https://{domain}", "kind": "home", "text": _clean_md(text)[:9000]}] if text else []
    meta = (home.get("parse") or {}).get("metadata") or {}
    pages = [{"url": home.get("final_url") or f"https://{domain}", "kind": "home", "title": meta.get("title"),
              "description": meta.get("description"), "text": _clean_md(home["markdown"])[:9000]}]
    urls = pick_pages(home, core.host_of(home.get("final_url") or domain).removeprefix("www.") or domain, extra_pages)
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda u: (u, _scrape(t, u)), urls))
    for u, d in got:
        if d:
            pages.append({"url": u, "kind": "page", "text": _clean_md(d["markdown"])[:6000]})
    return pages


# ---------------------------------------------------------------- free company lookups
def identify(t: core.Treg, domains: list[str] = (), names: list[str] = (), urls: list[str] = ()) -> dict:
    """Domain, name or LinkedIn company URL -> {name, domain, linkedin_url, linkedin_id, size, industries, description}. Free."""
    out = {}
    for field, vals in (("domains", list(dict.fromkeys(domains))), ("names", list(dict.fromkeys(names))),
                        ("professional_network_profile_urls", list(dict.fromkeys(urls)))):
        for i in range(0, len(vals), 25):
            chunk = vals[i:i + 25]
            d = t.call("identify", "crustdata.companies.identify", body={field: chunk}, est=0)
            for item in d if isinstance(d, list) else []:
                m = (item.get("matches") or [{}])[0]
                b = (m.get("company_data") or {}).get("basic_info") or {}
                if not b or (m.get("confidence_score") or 0) < 0.6:
                    continue
                out[item.get("matched_on")] = {
                    "name": b.get("name"), "domain": (b.get("primary_domain") or "").lower() or None,
                    "linkedin_url": b.get("professional_network_url"), "linkedin_id": str(b.get("professional_network_id") or "") or None,
                    "size": b.get("employee_count_range"), "industries": b.get("industries") or [],
                    "description": (b.get("description") or "")[:400], "type": b.get("company_type"),
                    "founded": b.get("year_founded")}
    return out


def lookalikes(t: core.Treg, seeds: list[str], sizes: list[str] = (), countries: list[str] = ()) -> list[dict]:
    """Companies like the seed domains, 25 a call, US$0.0245 a call."""
    band = {"501-1000": "501-1K", "1001-5000": "1K-5K", "5001-10000": "5K-10K", "10001+": "over-10K"}
    body = {"domains": list(seeds)}
    if sizes:
        body["employeeRanges"] = [band.get(s, s) for s in sizes]
    if countries:
        body["locations"] = [{"id": c.upper(), "type": "country"} for c in countries]
    d = t.call("lookalikes", "leadsforge.companies.lookalike.preview", body=body, est=0.0245)
    return [{"domain": (c.get("domain") or "").lower(), "name": c.get("name"), "industry": c.get("industry"),
             "description": (c.get("description") or "")[:400], "keywords": (c.get("keywords") or [])[:12]}
            for c in (d or {}).get("companies") or [] if c.get("domain")]


# ---------------------------------------------------------------- the profile
ICP_SCHEMA = {
    "type": "object",
    "properties": {
        "company": {"type": "string"},
        "sells": {"type": "string", "description": "What it sells, one plain sentence."},
        "buyer_companies": {"type": "string", "description": "Which companies buy it, one plain sentence."},
        "industries": {"type": "array", "items": {"type": "string"}, "description": "1-8 labels copied exactly from the LinkedIn industry list."},
        "sizes": {"type": "array", "items": {"type": "string", "enum": SIZES}},
        "countries": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "iso2": {"type": "string"}},
                                                     "required": ["name", "iso2"]},
                      "description": "Where its customers are. Empty when it sells everywhere."},
        "titles": {"type": "array", "items": {"type": "string"}, "description": "6-15 LinkedIn job titles of the people who choose and sign."},
        "practitioner_titles": {"type": "array", "items": {"type": "string"},
                                "description": "8-15 titles of the people who would use the product every day (analysts, managers)."},
        "customers": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "domain": {"type": "string"}},
                                                     "required": ["name"]}, "description": "Customers the site names (logos, case studies, quotes)."},
        "competitors": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "domain": {"type": "string"}},
                                                       "required": ["name", "domain"]},
                        "description": "Up to 10 direct competitors, most direct first: named on the site, in the similar-companies "
                                       "list, or well known in the category. Each with its web domain."},
        "category": {"type": "string", "description": "The product category in a few words, as buyers would name it."},
        "example_buyers": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "domain": {"type": "string"}},
                                                          "required": ["name", "domain"]},
                           "description": "5-8 real, well-known companies that fit the profile but aren't named on the site."},
        "hiring_titles": {"type": "array", "items": {"type": "string"},
                          "description": "2-4 short job titles whose openings suggest a company needs this now."},
        "not_buyers": {"type": "array", "items": {"type": "string"}, "description": "Kinds of company that look close but don't buy."},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "notes": {"type": "string"},
    },
    "required": ["company", "sells", "buyer_companies", "industries", "sizes", "countries", "titles", "customers",
                 "competitors", "example_buyers", "hiring_titles", "not_buyers", "confidence"],
}

ICP_SYSTEM = ("You are a B2B go-to-market analyst. From a company's own website you work out its ideal customer profile: "
              "who actually buys, not who reads the site. Be specific and conservative. Use only customer names the pages "
              "show. Answer in the JSON schema.")


def make_icp(domain: str, pages: list[dict], me: dict | None, peers: list[dict], extra: str = "",
             fresh: bool = False) -> dict:
    labels = sorted({r["label"] for r in industries()})
    parts = [f"Company website: {domain}"]
    if me:
        parts.append(f"Company record: {me.get('name')}; {me.get('size')} staff; industries {', '.join(me.get('industries') or [])}; "
                     f"{me.get('description')}")
    for p in pages:
        parts.append(f"\n=== PAGE {p['url']} ===\n" + (f"Title: {p.get('title')}\nDescription: {p.get('description')}\n" if p.get("title") else "")
                     + p["text"])
    if peers:
        parts.append("\n=== Companies a database calls similar (mostly competitors or peers; judge each) ===\n"
                     + "\n".join(f"- {c['name']} ({c['domain']}): {c['description'][:160]}" for c in peers[:25]))
    if extra:
        parts.append(f"\n=== The user adds (this overrides the site) ===\n{extra}")
    parts.append("\n=== LinkedIn industry list (copy labels exactly) ===\n" + "; ".join(labels))
    icp = llm.ask("\n".join(parts), ICP_SCHEMA, ICP_SYSTEM, fresh=fresh)
    icp["industry_ids"] = industry_ids(icp.get("industries") or [])
    icp["sizes"] = [s for s in icp.get("sizes") or [] if s in SIZES]
    return icp
