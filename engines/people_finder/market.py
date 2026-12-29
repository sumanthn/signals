"""Market map: a category's providers, the kinds of customers they serve, companies of each kind
and size, and a simple set of leads.

Give it a company's website or a category, and a country: "propheus.com, United States".
  1. Providers. Claude lists the providers of products and solutions in the category; web searches
     and a lookalike database add more. Each candidate is checked from its company record (free)
     and kept only if it sells in the category, with its type.
  2. Customer types. The top providers' industry, solution and customer pages are read (about
     US$0.00025 a page). Claude turns what they say into segments (CRE, retail, logistics...), each
     with its LinkedIn industries, buyer titles, the providers that serve it and the customers they name.
  3. Companies by segment and size. LinkedIn company search for each segment and size band (small
     11-200 staff, mid 201-1,000, large over 1,000; US$0.004 for 50), with the providers' named
     customers first. Claude checks each company would buy for that segment's use.
  4. Leads. One LinkedIn lead search per segment (US$0.10 for 25) with its buyer titles, at most two
     people a company, each title checked by Claude.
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
import prospect as ps
import seller

NAME = "market"
TITLE = "Market map"
EXAMPLES = ["propheus.com, United States", "location intelligence in the United States", "acme.com, United Kingdom, 3 per size"]
HINT = ("Give your website or your category, and a country. It finds the providers in your category, the kinds of customers "
        "they serve (CRE, retail, logistics...), small, mid-sized and large companies of each kind, and one or two "
        "decision makers at each. Say \"3 per size\" to change how many companies it picks in each segment and size.")
BUDGET = 0.8
BANDS = {"small": ["11-50", "51-200"], "mid": ["201-500", "501-1000"], "large": ["1001-5000", "5001-10000", "10001+"]}
BAND_OF = {s: b for b, ss in BANDS.items() for s in ss}
MICRO = "1-10"  # staff. Counted as small only for kinds that are mostly this size, such as cafes and sole traders
BAND_LABEL = {"small": "small (11-200)", "mid": "mid-sized (201-1,000)", "large": "large (1,000+)"}


# ---------------------------------------------------------------- the brief
def parse(text: str) -> dict:
    found = seller.domains_in(text)
    domain = found[0][0] if found else None
    rest = text
    for d, s, e in sorted(found, key=lambda x: -x[1]):
        rest = rest[:s] + " , " + rest[e:]
    m = re.search(r"(?i)\b(\d{1,2})\s+(?:per|a|each)\s+(?:size|cell|band|segment)\b", rest)
    per = int(m.group(1)) if m else 5
    if m:
        rest = rest[:m.start()] + " " + rest[m.end():]
    q = ps.parse_query(rest) if rest.strip(" ,") else {}
    places = q.get("places") or []
    cat = rest
    for p in places:
        cat = re.sub(rf"(?i)\b(in|across|for)?\s*(the\s+)?{re.escape(p)}\b", " ", cat)
    cat = re.sub(r"(?i)\b(market|map|providers?|customers?|leads?|find|for|my|our|company)\b", " ", cat)
    cat = re.sub(r"\s+", " ", re.sub(r"[,;]+", " ", cat)).strip(" .-")
    return {"mode": "market", "domain": domain, "category": cat or None, "places": places, "per_cell": max(1, min(per, 10)),
            "text": text}


def reading(f: dict, icp: dict | None = None) -> list[list[str]]:
    out = []
    if f.get("domain"):
        out.append(["Your company", f["domain"]])
    out.append(["Category", (icp or {}).get("category") or f.get("category") or "from your website"])
    out.append(["Where", ", ".join(f.get("places") or []) or "anywhere"])
    out.append(["Companies", f"{f.get('per_cell', 5)} per segment and size (small, mid-sized, large)"])
    return out


# ---------------------------------------------------------------- 1. providers
LIST_SCHEMA = {"type": "object", "properties": {"providers": {"type": "array", "items": {
    "type": "object", "properties": {"name": {"type": "string"}, "domain": {"type": "string"}},
    "required": ["name", "domain"]}}}, "required": ["providers"]}
CLASSIFY_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "provider": {"type": "boolean", "description": "True only if it sells products or services in "
                                                                                 "the category itself. False if it only uses them, or sells something unrelated."},
                                     "type": {"type": "string", "description": "What kind of seller it is, in two to four words, "
                                                                               "such as 'review software', 'data provider' or 'robot maker'."},
                                     "closeness": {"type": "string", "enum": ["direct", "adjacent", "far"],
                                                   "description": "direct: sells for the same job as the seller, to the same "
                                                                  "buyers; adjacent: related tools or data the same buyers also use; "
                                                                  "far: the same broad field but another job or buyer."},
                                     "offer": {"type": "string", "description": "What it sells, at most 12 words."}},
    "required": ["n", "provider", "type", "closeness", "offer"]}}}, "required": ["items"]}


def _serp(t, q):
    d = t.call("web_search", "treg.google.serp.organic", body={"q": q, "num": 20}, est=0.003)
    o = (d or {}).get("output") or {}
    return [f"- {r.get('title')} | {r.get('snippet') or r.get('description') or ''} | {r.get('url') or r.get('link')}"
            for r in o.get("results") or o.get("organic") or []]


def providers(t: core.Treg, category: str, me: dict | None, domain: str | None, notes: list, fresh: bool,
              sells: str = "", similar: bool = True, skip: str = "") -> list[dict]:
    """`skip` is a site to leave out before anything is looked up, so that its address goes nowhere."""
    who = f"{me['name']} ({domain})" if me and domain else domain or "-"
    with ThreadPoolExecutor(6) as ex:
        f_known = ex.submit(llm.ask, f"Category: {category}\nA company in it: {who}\n\nList 35-45 companies that sell products or "
                            "services in this category, large and small, long established and new. Real companies only, each with "
                            "its web domain.", LIST_SCHEMA,
                            "You know business markets well. Answer in the JSON schema.", fresh=fresh)
        qs = [f"{category} companies", f"top {category} vendors", f"{category} vendors comparison",
              f"{category} suppliers", f"best {category} 2026"]
        f_serp = [ex.submit(_serp, t, q) for q in qs]
        f_look = ex.submit(seller.lookalikes, t, [domain]) if domain else None
        known = f_known.result().get("providers") or []
        serp = [x for f in f_serp for x in f.result()]
        look = f_look.result() if f_look else []
    from_web = []
    if serp:
        from_web = llm.ask(f"Category: {category}\n\nSearch results:\n" + "\n".join(serp[:120])
                           + "\n\nList every company these results name that sells products or solutions in this category, "
                           "with its web domain when you know it. Leave out publishers, review sites and directories.",
                           LIST_SCHEMA, "You extract vendors from search results. Answer in the JSON schema.",
                           fresh=fresh).get("providers") or []
    seeds = [seller.domain_of(p.get("domain")) for p in known[:9]]
    seeds = [s for s in seeds if s] if similar else []
    with ThreadPoolExecutor(3) as ex:
        look += [c for g in ex.map(lambda g: seller.lookalikes(t, g), [seeds[i:i + 3] for i in range(0, len(seeds), 3)]) for c in g]
    cands = {}
    for src, items in (("Claude", known), ("web search", from_web), ("similar companies", look)):
        for p in items:
            d = seller.domain_of(p.get("domain"))
            if not d or d in (domain, skip):
                continue
            c = cands.setdefault(d, {"name": p.get("name"), "domain": d, "sources": [], "description": p.get("description") or ""})
            if src not in c["sources"]:
                c["sources"].append(src)
    ids = seller.identify(t, list(cands))
    for d, c in cands.items():
        r = ids.get(d) or {}
        c.update({"name": r.get("name") or c["name"], "linkedin_url": r.get("linkedin_url"), "size": A._size(r.get("size")),
                  "industries": r.get("industries") or [], "description": r.get("description") or c["description"],
                  "founded": r.get("founded")})
    pool = list(cands.values())

    def classify(batch):
        lines = [f"{i}. {c['name']} ({c['domain']}) | {c.get('size') or '?'} staff | {(c.get('description') or '')[:240]}"
                 for i, c in enumerate(batch, 1)]
        ans = llm.ask(f"Category: {category}\nThe seller: {sells or category}\n\nCompanies:\n" + "\n".join(lines), CLASSIFY_SCHEMA,
                      "For each company say whether it sells products or services in the category, and what kind of seller it "
                      "is. Answer in the JSON schema, by number.", fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(provider=it["provider"], type=it["type"], closeness=it["closeness"], offer=it["offer"].strip().rstrip("."))

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(classify, [pool[i:i + 60] for i in range(0, len(pool), 60)]))
    keep = [c for c in pool if c.get("provider") and c.get("closeness") in ("direct", "adjacent")]
    order = {"large": 0, "mid": 1, "small": 2}
    keep.sort(key=lambda c: (c["closeness"] != "direct", -len(c["sources"]), order.get(BAND_OF.get(c.get("size") or ""), 3),
                             c["name"] or ""))
    nd = sum(1 for c in keep if c["closeness"] == "direct")
    notes.append(f"Providers: {nd} direct competitors and {len(keep) - nd} adjacent providers, from {len(pool)} candidates "
                 f"({len(known)} from Claude, {len(from_web)} from {len(serp)} search results{f', {len(look)} similar companies' if similar else ''}); "
                 f"{sum(1 for c in pool if c.get('closeness') == 'far')} further afield left out.")
    return keep


# ---------------------------------------------------------------- 2. customer types
SERVES_SCHEMA = {"type": "object", "properties": {
    "segments": {"type": "array", "items": {"type": "string"}, "description": "The kinds of customer it says it serves."},
    "customers": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "domain": {"type": "string"}, "kind": {"type": "string"},
        "page": {"type": "string", "description": "The URL of the page that names it, copied from the === headers."}},
        "required": ["name", "kind", "page"]}}},
    "required": ["segments", "customers"]}
TAXONOMY_SCHEMA = {"type": "object", "properties": {
    "segments": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string", "description": "Short, e.g. 'Restaurants', 'Retail banks', 'Car part makers'."},
        "use": {"type": "string", "description": "What this kind of customer uses the category for, one sentence."},
        "industries": {"type": "array", "items": {"type": "string"}, "description": "1-4 labels copied exactly from the LinkedIn outline, the narrowest that cover this segment."},
        "titles": {"type": "array", "items": {"type": "string"}, "description": "6-10 job titles that choose or use it here."},
        "providers": {"type": "array", "items": {"type": "string"}}},
        "required": ["name", "use", "industries", "titles", "providers"]}},
    "assign": {"type": "array", "items": {"type": "object", "properties": {
        "customer": {"type": "string"}, "segment": {"type": "string"}}, "required": ["customer", "segment"]}}},
    "required": ["segments", "assign"]}


def customer_types(t: core.Treg, provs: list[dict], category: str, notes: list, fresh: bool, n: int = 15, least: int = 6, most: int = 12):
    direct = [p for p in provs if p.get("closeness") == "direct"]
    top = (direct if len(direct) >= 6 else provs)[:n]
    with ThreadPoolExecutor(4) as ex:
        pages = list(ex.map(lambda p: seller.read_site(t, p["domain"], 3), top))

    def serves(p, pg):
        if not pg:
            return p, {"segments": [], "customers": []}
        text = "\n".join(f"=== {x['url']} ===\n{x['text'][:6000]}" for x in pg)
        return p, llm.ask(f"Company: {p['name']} ({p['domain']}), a {category} provider.\n\n{text}\n\nWhich kinds of customer does it "
                          "say it serves (industries, sectors, roles), and which customers does it name? Leave out partners, "
                          "investors and media.", SERVES_SCHEMA, "You read vendor websites. Answer in the JSON schema.", fresh=fresh)

    with ThreadPoolExecutor(5) as ex:
        got = list(ex.map(lambda x: serves(*x), zip(top, pages)))
    named = []
    pg_of = {p["name"]: (pg[0]["url"] if pg else None) for p, pg in zip(top, pages)}
    for p, s in got:
        p["serves"] = s.get("segments") or []
        for c in s.get("customers") or []:
            named.append({**c, "provider": p["name"], "domain": seller.domain_of(c.get("domain")),
                          "page": c.get("page") if (c.get("page") or "").startswith("http") else (pg_of.get(p["name"]) or None)})
    tx = llm.ask(f"Category: {category}\n\nWhat each provider says it serves:\n"
                 + "\n".join(f"- {p['name']}: {', '.join(p['serves']) or '?'}" for p, _ in got)
                 + "\n\nCustomers they name (name | kind):\n" + "\n".join(f"- {c['name']} | {c['kind']}" for c in named[:300])
                 + f"\n\nGroup the kinds of customer into {least}-{most} segments that a seller would target separately: an industry, or a kind "
                 "of organization with its own use for it. Leave out academia, nonprofits and other vendors in the category unless "
                 "several providers focus on them. Never join two kinds that use it for different things. Order by how many providers serve each. For titles, name the people in that "
                 "segment who choose this kind of product, pay for it or work with it every day, not every manager there. Then "
                 "assign each named customer to one segment."
                 "\n\nLinkedIn industries, as an outline. A label also covers everything indented under it, so a broad one brings in companies that "
                 "don't belong: 'Consumer Services' covers non-profits, and 'Technology, Information and Internet' covers news sites. Pick the narrowest "
                 "that fit, and copy them without the dashes:\n" + seller.industry_outline(),
                 TAXONOMY_SCHEMA, "You are a go-to-market analyst. Answer in the JSON schema.", fresh=fresh)
    segs = tx.get("segments") or []
    for s in segs:
        s["industry_ids"] = seller.industry_ids(s.get("industries") or [])
    seg_of = {core.norm(a["customer"]): a["segment"] for a in tx.get("assign") or []}
    for c in named:
        c["segment"] = seg_of.get(core.norm(c["name"]))
    notes.append(f"Customer types: read {sum(len(p) for p in pages)} pages of {len(top)} providers; they name {len(named)} "
                 f"customers; {len(segs)} segments: {', '.join(s['name'] for s in segs)}.")
    return segs, named


# ---------------------------------------------------------------- 3. companies by segment and size
FIT_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "fit": {"type": "integer", "minimum": 0, "maximum": 3},
                                     "reason": {"type": "string", "description": "At most 10 plain words."}},
    "required": ["n", "fit", "reason"]}}}, "required": ["items"]}


def band_for(size: str | None, tiny: bool = False) -> str | None:
    return BAND_OF.get(size or "") or ("small" if tiny and size == MICRO else None)


def companies(t: core.Treg, segs: list[dict], named: list[dict], geo_id: str | None, provider_domains: set, fresh: bool,
              category: str, sells: str, judge_per_cell: int = 15, page: int = 1) -> list[dict]:
    """LinkedIn lists the most followed companies first. A later `page` gives ordinary ones, which is what a fair sample needs."""
    qs, same, tiny = [], Counter(), {s["name"] for s in segs if s.get("tiny")}
    for si, s in enumerate(segs):
        ids = [i for i, _ in s["industry_ids"]][:4]
        if not ids:
            continue
        turn = same[tuple(sorted(ids))]  # kinds that share an industry read different pages, or the first would be given every company
        same[tuple(sorted(ids))] += 1
        for band, sizes in BANDS.items():
            q = {"industryId": ",".join(ids), "companySize": ",".join([MICRO, *sizes] if band == "small" and s["name"] in tiny else sizes)}
            if geo_id:
                q["geoId"] = geo_id
            qs.append((si, band, q, turn))

    def search(x):
        find = lambda n: t.call("company_search", "harvestapi.linkedin.company.search", query={**x[2], **({"page": str(n)} if n > 1 else {})}, est=0.005)
        d = find(page + x[3])
        if page + x[3] > 1 and d and not d.get("elements"):  # fewer pages than that: take one from the middle
            last = (d.get("pagination") or {}).get("totalPages") or 1
            d = find(min(last, max(1, last // 2 + x[3])))
        return x[0], x[1], d

    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(search, qs))
    out, lists = {}, []
    for si, band, d in res:
        total = ((d or {}).get("pagination") or {}).get("totalResultCount")
        segs[si].setdefault("totals", {})[band] = total  # every company of this kind and size that LinkedIn lists
        lists.append((si, band, iter([e for e in (d or {}).get("elements") or [] if e.get("id")])))
    while lists:  # one each in turn, so a company that several kinds turned up doesn't always go to the first
        for x in list(lists):
            si, band, rest = x
            e = next((e for e in rest if str(e["id"]) not in out), None)
            if e is None:
                lists.remove(x)
                continue
            k = str(e["id"])
            out.setdefault(k, {"name": e.get("name"), "linkedin_id": k, "linkedin_url": core.clean_url(e.get("linkedinUrl")),
                               "industry": e.get("industry"), "hq": (e.get("location") or {}).get("linkedinText")
                               if isinstance(e.get("location"), dict) else None, "description": e.get("summary") or "",
                               "followers": core.parse_count(e.get("followers") or ""), "segment": segs[si]["name"],
                               "band": band, "uses": []})
    # the providers' named customers, placed in their segment
    by_dom = seller.identify(t, [c["domain"] for c in named if c.get("domain") and c.get("segment")])
    by_name = seller.identify(t, names=[c["name"] for c in named if not c.get("domain") and c.get("segment")])
    for c in named:
        if not c.get("segment"):
            continue
        hit = by_dom.get(c.get("domain")) if c.get("domain") else by_name.get(c["name"])
        if not hit or not hit.get("linkedin_id") or not A._size(hit.get("size")) or hit.get("domain") in provider_domains:
            continue
        band = band_for(A._size(hit.get("size")), c["segment"] in tiny)
        if not band:
            continue
        a = out.setdefault(hit["linkedin_id"], {"name": hit["name"], "linkedin_id": hit["linkedin_id"],
                                                "linkedin_url": core.clean_url(hit.get("linkedin_url")), "domain": hit.get("domain"),
                                                "industry": (hit.get("industries") or [None])[0], "hq": None,
                                                "description": hit.get("description") or "", "followers": None,
                                                "segment": c["segment"], "band": band, "uses": []})
        a.setdefault("said", f"{c['name']}, {c['kind']}")
        a.setdefault("called", []).append(c["name"])  # as each seller writes it, which is often shorter than the record's name
        if c["provider"] not in a["uses"]:
            a["uses"].append(c["provider"])
            a.setdefault("uses_src", {})[c["provider"]] = c.get("page")
    accts = [a for a in out.values() if core.host_of(a.get("domain") or "") not in provider_domains]
    by_seg = {}
    for a in accts:
        by_seg.setdefault(a["segment"], []).append(a)
    seg = {s["name"]: s for s in segs}

    def judge(name_batch):
        name, batch = name_batch
        s = seg.get(name) or {"use": ""}
        lines = [f"{i}. {a['name']} | {a.get('industry') or '?'} | {a.get('hq') or '?'} | "
                 + (f"customer of {', '.join(a['uses'])} | " if a["uses"] else "") + (a.get("description") or "")[:200]
                 for i, a in enumerate(batch, 1)]
        ans = llm.ask(f"Seller: {sells}\nCategory: {category}\nSegment: {name}: {s['use']}\n\nCompanies:\n" + "\n".join(lines),
                      FIT_SCHEMA, "For each company, say how likely it is to buy this category for the segment's use: 3 "
                      "clearly, 2 likely, 1 weak, 0 no (a vendor in the category, a company with no use for it, or one that "
                      "isn't really in this segment). Answer in the JSON schema, by number.", fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(fit=it["fit"], reason=it["reason"].strip().rstrip("."))

    top = []
    for name, lst in by_seg.items():
        for band in BANDS:
            cell = sorted([a for a in lst if a["band"] == band], key=lambda a: (-bool(a["uses"]), -(a.get("followers") or 0)))
            top += cell[:judge_per_cell]
    by_seg = {}
    for a in top:
        by_seg.setdefault(a["segment"], []).append(a)
    jobs = [(name, lst[i:i + 70]) for name, lst in by_seg.items() for i in range(0, len(lst), 70)]
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(judge, jobs))
    for a in accts:
        if a.get("fit") is None:
            a.update(fit=None, reason="not judged")
    return accts


def reband(t: core.Treg, accts: list[dict], tiny: set = frozenset()) -> int:
    """LinkedIn's size filter is loose: check each likely buyer's company record (free) and move it to its real size."""
    todo = [a for a in accts if (a.get("fit") or 0) >= 2 and a.get("linkedin_url")]
    ids = seller.identify(t, urls=[a["linkedin_url"] for a in todo])
    by_id = {v.get("linkedin_id"): v for v in ids.values() if v.get("linkedin_id")}
    moved = 0
    for a in todo:
        hit = ids.get(a["linkedin_url"]) or by_id.get(a.get("linkedin_id"))
        if not hit:
            continue
        a["domain"] = a.get("domain") or hit.get("domain")
        size = A._size(hit.get("size"))
        a["size"] = size
        band = band_for(size, a.get("segment") in tiny)
        if band and band != a["band"]:
            a["band"] = band
            moved += 1
        elif not band and size in ("1-10", "2-10", "1"):
            a["fit"], a["reason"] = 0, f"too small ({size} staff)"
    return moved


def pick(accts: list[dict], per: int) -> list[dict]:
    cells = {}
    for a in accts:
        if (a.get("fit") or 0) >= 2:
            cells.setdefault((a["segment"], a["band"]), []).append(a)
    out = []
    for lst in cells.values():
        lst.sort(key=lambda a: (-bool(a["uses"]), -a["fit"], -(a.get("followers") or 0)))
        out += lst[:per]
    return out


# ---------------------------------------------------------------- 4. leads
SMALL_TITLES = ["Owner", "Founder", "Co-Founder", "CEO", "President", "COO", "Chief Operating Officer", "General Manager",
                "Managing Director", "Director of Operations"]
PEOPLE_SCHEMA = A.PEOPLE_SCHEMA


def leads(t: core.Treg, chosen: list[dict], segs: list[dict], geo: list[dict], sells: str, fresh: bool) -> list[dict]:
    """One lead search per segment for its large and mid-sized companies (segment titles) and one for its small
    ones (owners and leaders); at most two people a company; each checked by Claude against the segment's use."""
    seg = {s["name"]: s for s in segs}
    groups = []
    for name in dict.fromkeys(a["segment"] for a in chosen):
        big = [a for a in chosen if a["segment"] == name and a["band"] != "small"]
        small = [a for a in chosen if a["segment"] == name and a["band"] == "small"]
        for lst, titles in ((big, seg[name]["titles"]), (small, seg[name]["titles"][:6] + SMALL_TITLES)):
            for i in range(0, len(lst), 25):
                groups.append((name, lst[i:i + 25], titles))

    def one(g):
        name, lst, titles = g
        q = {"currentCompanies": ",".join(a["linkedin_id"] for a in lst),
             "currentJobTitles": ",".join(re.sub(r"[,;]", " ", x) for x in titles[:25])}
        if geo:
            q["geoIds"] = ",".join(x["geoId"] for x in geo)
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query=q, est=0.11)
        rows = [r for r in (L.lead_row(e, "lead search") for e in (d or {}).get("elements") or []) if r]
        by_id = {a["linkedin_id"]: a for a in lst}
        by_name = {core.norm(a["name"]): a for a in lst}
        out = []
        for r in rows:
            a = by_id.get(r.get("company_id") or "") or by_name.get(core.norm(r.get("company")))
            if a:
                r["account"] = a
                r["_rank"] = A.title_rank(r.get("title"), titles)
                out.append(r)
        return out

    with ThreadPoolExecutor(4) as ex:
        rows = [r for rs in ex.map(one, groups) for r in rs]
    rows.sort(key=lambda r: -r["_rank"])
    per, kept, names = Counter(), [], set()
    for r in rows:
        k = r["account"]["linkedin_id"]
        nk = (core.norm(r.get("name")), k)
        if nk in names:
            continue
        names.add(nk)
        if per[k] < 2:
            per[k] += 1
            kept.append(r)

    def judge(name):
        batch = [r for r in kept if r["account"]["segment"] == name]
        if not batch:
            return
        s = seg[name]
        lines = [f"{i}. {r.get('title')} | {r.get('company')} ({BAND_LABEL[r['account']['band']]}) | {r.get('location') or '?'}"
                 for i, r in enumerate(batch, 1)]
        ans = llm.ask(f"Seller: {sells}\nSegment: {name}: {s['use']}\nTypical buyer titles: {', '.join(s['titles'])}\n\n"
                      "People:\n" + "\n".join(lines), PEOPLE_SCHEMA,
                      "For each person, say whether they would choose or champion this purchase at their company for the "
                      "segment's use. fit 3: owns the decision; 2: close to it or a strong champion (at a small company the "
                      "owner or a top leader counts); 1: involved but junior or tangential; 0: another function, or the "
                      "company isn't really a buyer. Answer in the JSON schema, by number.", fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update(buyer_fit=it["fit"], buyer_reason=it["reason"].strip().rstrip("."))

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(judge, list(seg)))
    return kept


# ---------------------------------------------------------------- the run
def run(text: str | None = None, brief: dict | None = None, budget: float = BUDGET, count: int | None = None,
        fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    if count:
        f["per_cell"] = max(1, min(int(count), 10))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    llm.usage.update(calls=0, cached=0, usd=0.0)
    notes, stats = [], {}
    res = {"specialist": NAME, "text": f.get("text"), "brief": f, "rows": [], "accounts": [], "providers": [], "segments": [],
           "generated_at": core.now_utc()}

    def done(status, icp=None):
        res.update(status=status, reading=reading(f, icp), notes=notes, stats=stats, cost=t.cost())
        res["cost"]["claude_usd"] = round(llm.usage["usd"], 4)
        return res

    if not llm.available():
        notes.append("This needs the `claude` command (Claude Code), which isn't installed here.")
        return done("error")
    domain, me, icp = f.get("domain"), None, {}
    try:
        if domain:
            pages = seller.read_site(t, domain)
            me = seller.identify(t, [domain]).get(domain)
            if dry_run:
                return done("planned")
            icp = seller.make_icp(domain, pages, me, seller.lookalikes(t, [domain]), f.get("category") or "", fresh)
        elif dry_run:
            return done("planned")
        category = f.get("category") or icp.get("category")
        if not category:
            notes.append("Couldn't tell which category this is from the website. Add it in words, such as \"payroll software\".")
            return done("error")
        icp.setdefault("sells", category)
        icp.setdefault("company", domain or category)
        geo = ps.resolve_places(t, {"places": f.get("places") or []}) if f.get("places") else []

        provs = providers(t, category, me, domain, notes, fresh, icp.get("sells") or "")
        segs, named = customer_types(t, provs, category, notes, fresh)
        pdoms = {p["domain"] for p in provs} | ({domain} if domain else set())
        accts = companies(t, segs, named, geo[0]["geoId"] if geo else None, pdoms, fresh, category, icp.get("sells") or category)
    except llm.LLMError as e:
        notes.append(f"Claude didn't answer: {e}.")
        return done("error", icp)

    moved = reband(t, accts)
    chosen = pick(accts, f["per_cell"])
    cnt = Counter((a["segment"], a["band"]) for a in accts if (a.get("fit") or 0) >= 2)
    notes.append(f"Companies: {len(accts)} found across {len(segs)} segments and 3 sizes; Claude checked the top of each and "
                 f"judged {sum(cnt.values())} likely buyers; "
                 + (f"{moved} moved to their real size from the company record; " if moved else "sizes confirmed from company records; ")
                 + f"picked up to {f['per_cell']} in each segment and "
                 f"size, known customers of a provider first ({len(chosen)} in all).")
    rows = leads(t, chosen, segs, geo, icp.get("sells") or category, fresh)
    hire_titles = [x for x in (icp.get("hiring_titles") or []) if x][:3] or [s["titles"][0] for s in segs if s.get("titles")][:3]
    jobs = A.hiring(t, [a for a in chosen if a["linkedin_id"] in {r["account"]["linkedin_id"] for r in rows}], hire_titles,
                    [g["geoId"] for g in geo])
    jobs_by = {}
    for k, lst in jobs.items():
        jobs_by[k] = lst
    for r in rows:
        a = r.pop("account")
        r.pop("_rank", None)
        r.update({"segment": a["segment"], "size_band": BAND_LABEL[a["band"]], "account_fit": a["fit"], "account_reason": a["reason"],
                  "uses_competitor": ", ".join(a["uses"]) or None, "company_url": r.get("company_url") or a.get("linkedin_url"),
                  "company_domain": a.get("domain"), "company_industry": a.get("industry")})
        for prov in a["uses"]:
            src = (a.get("uses_src") or {}).get(prov)
            core.add_signal(r, "uses_competitor", f"Named as a customer by {prov}" + (f" ({core.host_of(src)})" if src else ""),
                            None, src, "high", "account")
        j = jobs_by.get(core.company_key(a.get("linkedin_url"), a.get("name")) or "") or \
            jobs_by.get(core.company_key(None, a.get("name")) or "")
        if j:
            titles = ", ".join(dict.fromkeys(x["title"] for x in j[:2] if x["title"]))
            core.add_signal(r, "hiring", f"{a['name']} is hiring: {titles}, {core.nice_date(j[0]['date'])}", j[0]["date"],
                            j[0]["url"], "high", "account")
            r["open_roles"] = len(j)
        mo = r.get("months_in_role")
        if mo is not None and mo <= 6:
            core.add_signal(r, "new_role", f"New in role: {mo} month{'s' if mo != 1 else ''}", None, r.get("url"),
                            "high" if mo <= 3 else "medium")
        bf = r.get("buyer_fit")
        r["why_not"] = "" if bf is None or bf >= 2 else f"probably not the buyer: {r.get('buyer_reason') or 'title'}"
        r["score"] = ({3: 40, 2: 25, 1: 8}.get(a.get("fit"), 0) + {3: 40, 2: 25, 1: 5}.get(bf, 0) + (20 if a["uses"] else 0)
                      + (15 if j else 0) + (10 if mo is not None and mo <= 6 else 0))
    core.finish(rows)
    order = {s["name"]: i for i, s in enumerate(segs)}
    band_order = {"large (1,000+)": 0, "mid-sized (201-1,000)": 1, "small (11-200)": 2}
    rows.sort(key=lambda r: (not r["match"], order.get(r["segment"], 99), band_order.get(r["size_band"], 3), -r["score"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["why"] = " · ".join(x for x in [f"{r['segment']}, {r['size_band']}", r.get("account_reason"),
                                          core.why_line(r, 3) or None] if x)
    m = [r for r in rows if r["match"]]
    sig = Counter(s["kind"] for r in m for s in r["signals"])
    notes.append(f"Leads: {len(rows)} people at {len({r['company'] for r in rows})} companies; Claude judged {len(m)} the buyer. "
                 f"Of those, {sig.get('uses_competitor', 0)} are at a provider's named customer, {sig.get('hiring', 0)} at a company "
                 f"hiring for {', '.join(hire_titles)} this month, and {sig.get('new_role', 0)} are new in their role.")

    res["providers"] = [{k: p.get(k) for k in ("name", "domain", "closeness", "type", "offer", "size", "linkedin_url", "sources",
                                               "serves")}
                        for p in provs]
    res["segments"] = [{"name": s["name"], "use": s["use"], "industries": s.get("industries"), "titles": s["titles"],
                        "providers": s["providers"], "companies": {b: cnt.get((s["name"], b), 0) for b in BANDS},
                        "leads": sum(1 for r in m if r["segment"] == s["name"])} for s in segs]
    res["accounts"] = [{k: a.get(k) for k in ("name", "domain", "linkedin_url", "segment", "band", "size", "fit", "reason", "uses",
                                              "uses_src", "industry", "hq")} for a in sorted(accts, key=lambda a: (a["segment"], a["band"], -(a.get("fit") or -1)))]
    res["named_customers"] = named
    res["rows"] = rows
    stats.update({"found": len(rows), "matches": len(m), "providers": len(provs), "segments": len(segs),
                  "by_signal": dict(sig),
                  "companies": len(accts), "likely_buyers": sum(cnt.values()), "picked": len(chosen)})
    return done("ok", icp)


EXPORT_EXTRA = ["segment", "size_band", "uses_competitor", "open_roles", "months_in_role", "account_fit", "account_reason",
                "buyer_fit", "buyer_reason", "company_industry", "company_domain", "public_url"]
FOLLOW_UPS = {"emails": {"label": "Find work emails", "each": 0.05,
                         "run": lambda rec, n=10, budget=None: L.find_emails(rec, n, budget)}}
