"""Leads from a domain: fit first, then the buyer, then timing.

Give it a company's website ("acme.com"). It reads the site and works out who buys (seller.py),
then:
  1. finds companies like the customers the site names (free lookalike search) and companies in the
     buyer industries, sizes and countries (LinkedIn company search, US$0.002 for 50);
  2. leaves out the seller, its competitors and the customers it already has;
  3. has Claude judge every company against the profile: buyer, competitor, partner or not a fit;
  4. finds the people with the buyer titles at the companies that fit (LinkedIn lead search,
     US$0.025 for 25), at most three a company, and has Claude check each title is really the buyer;
  5. adds timing: the company is hiring for a role that implies the need, or the buyer is new in role;
  6. ranks people by company fit, buyer fit and timing, each with its reason.

"at a.com, b.com" names target companies to search exactly; "like a.com, b.com" names companies
to find more of.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import core
import leads as L
import llm
import prospect as ps
import rivals
import seller

COMPANY_PAGE = 0.002
LEAD_PAGE = 0.025
JOBS = 0.0005
GROUP = 25          # companies in one lead search
PER_ACCOUNT = 3     # people kept at one company
LI_SIZE = {"1-10": "1-10", "11-50": "11-50", "51-200": "51-200", "201-500": "201-500", "501-1000": "501-1000",
           "1001-5000": "1001-5000", "5001-10000": "5001-10000", "10001+": "10001+"}
CRUST_SIZE = {"1-10": "1-10", "2-10": "1-10", "11-50": "11-50", "51-200": "51-200", "201-500": "201-500",
              "501-1,000": "501-1000", "501-1000": "501-1000", "1,001-5,000": "1001-5000", "1001-5000": "1001-5000",
              "5,001-10,000": "5001-10000", "5001-10000": "5001-10000", "10,001+": "10001+", "10001+": "10001+"}
RANK = [(r"\b(chief|c[mrst]o|ceo|president|founder|co-?founder|owner|partner)\b", 5),
        (r"\b(evp|svp|executive vice|senior vice|gm|general manager)\b", 4), (r"\b(vp|vice president)\b", 4),
        (r"\bhead\b", 3), (r"\b(senior director|sr\.? director)\b", 3), (r"\bdirector\b", 2), (r"\bmanager\b", 1)]


# ---------------------------------------------------------------- the brief
def parse(text: str) -> dict:
    """'acme.com', 'acme.com, heads of sales in India', 'acme.com at stripe.com, plaid.com', 'acme.com like x.com'."""
    found = seller.domains_in(text)
    own, targets, seeds, rivals_named, mode, prev = None, [], [], [], None, 0
    for d, s, e in found:
        gap = text[prev:s].lower()
        m = re.search(r"\b(at|like|accounts?|targets?|similar to|vs\.?|versus|against|competitors?|rivals?|"
                      r"competes? with|competing with)[\s:]*$", gap)
        if m:
            w = m.group(1).rstrip(".")
            mode = ("seeds" if w in ("like", "similar to") else "targets" if w in ("at", "account", "accounts", "target", "targets")
                    else "rivals")
        elif not re.fullmatch(r"[\s,&]*(and\s*)?", gap):
            mode = None
        if mode == "rivals":
            rivals_named.append(d)
        elif mode == "targets":
            targets.append(d)
        elif mode == "seeds":
            seeds.append(d)
        elif own is None:
            own = d
        else:
            targets.append(d)
        prev = e
    rest = text
    for d, s, e in sorted(found, key=lambda x: -x[1]):
        rest = rest[:s] + " , " + rest[e:]
    m = re.search(r"(?i)\b(\d{1,3})\s+(?:leads?|people|prospects?|buyers?|contacts?|names)\b", rest)
    count = int(m.group(1)) if m else None
    if m:
        rest = rest[:m.start()] + " " + rest[m.end():]
    rest = re.sub(r"(?i)\b(find|get|show|me|leads?|prospects?|for|my|our|company|website|domain|at|like|similar to|"
                  r"accounts?|targets?|vs\.?|versus|against|competitors?|rivals?|compet(?:es?|ing)\s+with)(?=\W|$)", " ", rest)
    parts = [x.strip(" .;:-") for x in re.split(r"\s*,\s*", rest)]
    parts = [re.sub(r"(?i)^(and|&)\s+|\s+(and|&)$", "", x).strip() for x in parts]
    rest = re.sub(r"\s+", " ", ", ".join(x for x in parts if x and x.lower() not in ("and", "&")))
    q = ps.parse_query(rest) if rest else {}
    return {"mode": "domain", "domain": own, "targets": targets, "seeds": seeds, "competitors": rivals_named, "extra": rest,
            "places": q.get("places") or [], "count": count or 25, "text": text}


def is_domain_brief(text: str) -> bool:
    return bool(seller.domains_in(text or ""))


# ---------------------------------------------------------------- accounts
def _size(s: str | None) -> str | None:
    return CRUST_SIZE.get((s or "").replace(" employees", "").strip())


def account_from_identity(c: dict, source: str) -> dict:
    return {"name": c.get("name"), "domain": c.get("domain"), "linkedin_url": core.clean_url(c.get("linkedin_url")),
            "linkedin_id": c.get("linkedin_id"), "size": _size(c.get("size")), "industry": (c.get("industries") or [None])[0],
            "hq": None, "description": c.get("description") or "", "sources": [source]}


def company_search(t: core.Treg, ids: list[str], sizes: list[str], geo_id: str | None, pages: int = 1) -> list[dict]:
    out = []
    qs = []
    for iid in ids:
        for p in range(1, pages + 1):
            q = {"industryId": iid, "page": str(p)}
            if sizes:
                q["companySize"] = ",".join(LI_SIZE[s] for s in sizes if s in LI_SIZE)
            if geo_id:
                q["geoId"] = geo_id
            qs.append(q)
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: t.call("company_search", "harvestapi.linkedin.company.search", query=q, est=COMPANY_PAGE), qs))
    for d in res:
        for e in (d or {}).get("elements") or []:
            if not e.get("id"):
                continue
            out.append({"name": e.get("name"), "domain": None, "linkedin_url": core.clean_url(e.get("linkedinUrl")),
                        "linkedin_id": str(e["id"]), "size": None, "industry": e.get("industry"),
                        "hq": (e.get("location") or {}).get("linkedinText") if isinstance(e.get("location"), dict) else None,
                        "description": e.get("summary") or "", "sources": ["LinkedIn industry search"]})
    return out


def merge_accounts(rows: list[dict]) -> dict:
    out, by_dom = {}, {}
    for a in rows:
        k = a.get("linkedin_id") or (f"d:{a['domain']}" if a.get("domain") else None)
        if not k:
            continue
        cur = out.get(k) or (by_dom.get(a["domain"]) if a.get("domain") else None)
        if cur:
            for f in ("name", "domain", "linkedin_url", "size", "industry", "hq", "fit", "kind", "reason"):
                v = cur.get(f) if cur.get(f) is not None else a.get(f)
                if v is not None:
                    cur[f] = v
            if len(a.get("description") or "") > len(cur.get("description") or ""):
                cur["description"] = a["description"]
            cur["sources"] = list(dict.fromkeys(cur["sources"] + a["sources"]))
            cur["uses"] = (cur.get("uses") or []) + [u for u in a.get("uses") or [] if u not in (cur.get("uses") or [])]
            continue
        out[k] = dict(a)
        if a.get("domain"):
            by_dom[a["domain"]] = out[k]
    return out


JUDGE_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {
        "n": {"type": "integer"}, "fit": {"type": "integer", "minimum": 0, "maximum": 3},
        "kind": {"type": "string", "enum": ["buyer", "competitor", "partner", "not_a_fit"]},
        "reason": {"type": "string", "description": "Why, in at most 12 plain words."}},
    "required": ["n", "fit", "kind", "reason"]}}}, "required": ["items"]}
JUDGE_SYSTEM = ("You qualify B2B accounts. For each company decide whether it would buy the seller's product. fit 3: clearly "
                "the buyer the profile describes; 2: likely; 1: weak; 0: no. kind: buyer, competitor (sells something "
                "similar), partner (sells to the same buyers, would integrate or resell) or not_a_fit. A company marked as a "
                "competitor's customer already pays for the category: that counts for it. Judge from what the company does, "
                "not its name alone. Answer in the JSON schema, one item per company, by its number.")


def icp_text(icp: dict) -> str:
    return (f"Seller: {icp.get('company')}. Sells: {icp.get('sells')}\nBuyer companies: {icp.get('buyer_companies')}\n"
            f"Industries: {', '.join(icp.get('industries') or [])}. Sizes: {', '.join(icp.get('sizes') or []) or 'any'}. "
            f"Countries: {', '.join(c['name'] for c in icp.get('countries') or []) or 'any'}.\n"
            f"Not buyers: {'; '.join(icp.get('not_buyers') or [])}\n"
            f"Competitors: {', '.join(c['name'] for c in icp.get('competitors') or [])}")


def judge_accounts(accts: list[dict], icp: dict, fresh: bool = False) -> None:
    head = icp_text(icp)

    def one(batch):
        lines = [f"{i}. {a['name']} | {a.get('industry') or '?'} | {a.get('size') or '?'} staff | {a.get('hq') or '?'} | "
                 + (f"customer of {', '.join(sorted({u['competitor'] for u in a['uses']}))} | " if a.get("uses") else "")
                 + f"{(a.get('description') or '')[:260]}" for i, a in enumerate(batch, 1)]
        ans = llm.ask(f"{head}\n\nCompanies:\n" + "\n".join(lines), JUDGE_SCHEMA, JUDGE_SYSTEM, fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                a = batch[it["n"] - 1]
                a.update({"fit": it["fit"], "kind": it["kind"], "reason": it["reason"].strip().rstrip(".")})

    todo = [a for a in accts if a.get("fit") is None]
    batches = [todo[i:i + 50] for i in range(0, len(todo), 50)]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, batches))


# ---------------------------------------------------------------- people
PEOPLE_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {
    "type": "object", "properties": {
        "n": {"type": "integer"}, "fit": {"type": "integer", "minimum": 0, "maximum": 3},
        "reason": {"type": "string", "description": "At most 10 plain words."}},
    "required": ["n", "fit", "reason"]}}}, "required": ["items"]}
PEOPLE_SYSTEM = ("You check whether each person is someone who would choose or sign for the seller's product at their "
                 "company. Someone who already uses a competitor's product in their work is at least a strong champion. "
                 "fit 3: the decision maker; 2: a strong champion or close to the decision; 1: involved but "
                 "junior or tangential; 0: not the buyer (other function, assistant, a regional role far outside the "
                 "target countries, or not really at the company). Answer in the JSON schema, by number.")


def title_rank(title: str | None, wanted: list[str]) -> int:
    t = (title or "").lower()
    rank = next((v for rx, v in RANK if re.search(rx, t)), 0)
    words = {w for x in wanted for w in re.findall(r"[a-z]{3,}", x.lower())} - {"head", "chief", "director", "vice", "president", "senior"}
    return rank * 10 + sum(1 for w in words if w in t)


def judge_people(rows: list[dict], icp: dict, fresh: bool = False) -> None:
    head = icp_text(icp) + f"\nBuyer titles: {', '.join(icp.get('titles') or [])}"

    def one(batch):
        lines = [f"{i}. {r.get('title')} | {r.get('company')} | {r.get('location') or '?'}"
                 + (f" | {r['competitor_note'][:90]}" if r.get("competitor_note") else "") for i, r in enumerate(batch, 1)]
        ans = llm.ask(f"{head}\n\nPeople:\n" + "\n".join(lines), PEOPLE_SCHEMA, PEOPLE_SYSTEM, fresh=fresh)
        for it in ans.get("items") or []:
            if 1 <= it.get("n", 0) <= len(batch):
                batch[it["n"] - 1].update({"buyer_fit": it["fit"], "buyer_reason": it["reason"].strip().rstrip(".")})

    batches = [rows[i:i + 80] for i in range(0, len(rows), 80)]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, batches))


def find_people(t: core.Treg, accts: list[dict], titles: list[str], geo: list[dict], pages: int) -> list[dict]:
    titles = [re.sub(r"[,;]", " ", x).strip() for x in titles if x.strip()][:40]
    groups = [accts[i:i + GROUP] for i in range(0, len(accts), GROUP)][:pages]

    def one(g):
        q = {"currentCompanies": ",".join(a["linkedin_id"] for a in g), "currentJobTitles": ",".join(titles)}
        if geo:
            q["geoIds"] = ",".join(x["geoId"] for x in geo)
        d = t.call("search_detailed", "harvestapi.linkedin.leads.search", query=q, est=LEAD_PAGE * 1.2)
        return [r for r in (L.lead_row(e, "lead search") for e in (d or {}).get("elements") or []) if r]

    with ThreadPoolExecutor(3) as ex:
        return [r for rs in ex.map(one, groups) for r in rs]


def attach(rows: list[dict], accts: dict) -> list[dict]:
    """Tie each person to their account; keep the best few per company."""
    by_id = {a["linkedin_id"]: a for a in accts.values() if a.get("linkedin_id")}
    by_name = {core.norm(a["name"]): a for a in accts.values() if a.get("name")}
    kept, per = [], Counter()
    for r in rows:
        a = by_id.get(r.get("company_id") or "") or by_name.get(core.norm(r.get("company")))
        if not a:
            continue
        r["account"] = a
        kept.append(r)
    kept.sort(key=lambda r: -r["_rank"])
    out = []
    for r in kept:
        k = r["account"]["linkedin_id"]
        if per[k] < PER_ACCOUNT:
            r["_nth"] = per[k]
            per[k] += 1
            out.append(r)
    return out


# ---------------------------------------------------------------- timing
def hiring(t: core.Treg, accts: list[dict], titles: list[str], geo_ids: list[str]) -> dict:
    """Open roles that imply the need, last 30 days, 25 companies a call. Key: LinkedIn company slug or name."""
    ids = [a["linkedin_id"] for a in accts if a.get("linkedin_id")]
    qs = [{"companyId": ",".join(ids[i:i + 25]), "search": ti, "postedLimit": "month", "sortBy": "date", "geoId": g}
          for i in range(0, len(ids), 25) for ti in titles[:3] for g in (geo_ids or ["92000000"])]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda q: t.call("jobs", "harvestapi.linkedin.search.jobs", query=q, est=JOBS), qs))
    generic = {"manager", "senior", "director", "head", "lead", "analyst", "specialist", "associate", "operations", "global",
               "strategy", "vice", "president", "principal", "staff", "junior", "intern", "coordinator", "executive"}
    wants = [set(re.findall(r"[a-z]{2,}", ti.lower())) - generic for ti in titles[:3]]
    wants = [w for w in wants if w]
    jobs = {}
    for d in res:
        for j in L.job_rows(d):
            have = set(re.findall(r"[a-z]{2,}", (j["title"] or "").lower()))
            if wants and not any(w <= have for w in wants):
                continue
            k = core.company_key(j["company_url"], j["company"])
            lst = jobs.setdefault(k, [])
            if not any(x["id"] == j["id"] for x in lst):
                lst.append(j)
    return jobs


def country_of(loc: str | None) -> str | None:
    parts = [p.strip() for p in (loc or "").split(",") if p.strip()]
    return parts[-1] if len(parts) >= 2 else None


# ---------------------------------------------------------------- scoring
def score(r: dict) -> int:
    a = r["account"]
    s = {3: 50, 2: 32, 1: 10}.get(a.get("fit"), 0) + {3: 22, 2: 14, 1: 4}.get(r.get("buyer_fit"), 0)
    kinds = {x["kind"] for x in r["signals"]}
    s += 15 if "hiring" in kinds else 0
    m = r.get("months_in_role")
    s += 15 if m is not None and m <= 3 else 8 if m is not None and m <= 6 else 0
    s += 15 if "uses_competitor" in kinds else 0
    s += 20 if "uses_personally" in kinds else 10 if "competitor_alumni" in kinds else 0
    s += 5 if len(kinds) >= 2 else 0
    return max(0, min(100, s) - 4 * (r.get("_nth") or 0))


def reading(f: dict, icp: dict | None = None) -> list[list[str]]:
    out = []
    if f.get("domain"):
        out.append(["Your company", f["domain"] + (f" · {icp['sells']}" if icp else "")])
    if icp:
        out.append(["Buyer companies", icp.get("buyer_companies") or "?"])
        out.append(["Industries", ", ".join(icp.get("industries") or []) or "any"])
        out.append(["Size", ", ".join(icp.get("sizes") or []) + " staff" if icp.get("sizes") else "any"])
        out.append(["Where", ", ".join(c["name"] for c in icp.get("countries") or []) or "anywhere"])
        out.append(["Buyers", ", ".join((icp.get("titles") or [])[:8])])
        if icp.get("customers"):
            out.append(["Your customers", ", ".join(c["name"] for c in icp["customers"][:10]) + " (left out)"])
        if icp.get("competitors"):
            out.append(["Competitors", ", ".join(c["name"] for c in icp["competitors"][:10]) + " (left out)"])
    if f.get("targets"):
        out.append(["Target companies", ", ".join(f["targets"])])
    if f.get("seeds"):
        out.append(["More like", ", ".join(f["seeds"])])
    if f.get("competitors"):
        out.append(["Their customers", "customers and users of " + ", ".join(f["competitors"])])
    if f.get("extra"):
        out.append(["You added", f["extra"]])
    out.append(["How many", str(f.get("count") or 25)])
    return out


# ---------------------------------------------------------------- the run
def run(f: dict, budget: float = 0.5, count: int | None = None, fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(f)
    f["count"] = max(1, min(int(count or f.get("count") or 25), 300))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    llm.usage.update(calls=0, cached=0, usd=0.0)
    notes, stats = [], {}
    res = {"specialist": L.NAME, "mode": "domain", "text": f.get("text"), "brief": f, "rows": [], "accounts": [],
           "generated_at": core.now_utc()}

    def done(status, icp=None):
        res.update(status=status, reading=reading(f, icp), notes=notes, stats=stats, icp=icp, cost=t.cost())
        res["cost"]["claude_usd"] = round(llm.usage["usd"], 4)
        res["cost"]["claude_calls"] = llm.usage["calls"]
        return res

    if not llm.available():
        notes.append("Reading a website needs the `claude` command (Claude Code), which isn't installed here.")
        return done("error")

    # 1. who buys
    domain = f.get("domain")
    pages, me, peers = [], None, []
    if domain:
        pages = seller.read_site(t, domain)
        me = seller.identify(t, [domain]).get(domain)
        peers = seller.lookalikes(t, [domain])
        if dry_run:
            notes.append("Then: Claude reads the pages and writes the profile; companies are found and judged; buyers searched.")
            return done("planned")
        if not pages and not me:
            notes.append(f"Couldn't read {domain}. Check the spelling, or add who you sell to in words.")
            return done("error")
    elif not f.get("extra") and not f.get("targets"):
        notes.append("Give your website (acme.com), or target companies and who to find there.")
        return done("error")
    try:
        icp = seller.make_icp(domain or "(none given)", pages, me, peers, f.get("extra") or "", fresh)
    except llm.LLMError as e:
        notes.append(f"Couldn't work out who buys: {e}.")
        return done("error")
    if domain:
        notes.append(f"Read {len(pages)} page{'s' * (len(pages) != 1)} of {domain}. Claude's reading: {icp['buyer_companies']}"
                     + (f" ({icp['confidence']} confidence)" if icp.get("confidence") != "high" else ""))

    # where: the user's place wins, then the profile's countries (when it names a few)
    places = f.get("places") or [c["name"] for c in icp.get("countries") or []][:3]
    geo = ps.resolve_places(t, {"places": places}) if places else []
    iso = [c["iso2"].upper() for c in icp.get("countries") or [] if len(c.get("iso2") or "") == 2][:5]

    # 2. accounts
    own = {domain} | {seller.domain_of(c.get("domain")) for c in icp.get("competitors") or []} - {None}
    cust = {seller.domain_of(c.get("domain")) for c in icp.get("customers") or []} - {None}
    cust_names = {core.norm(c["name"]) for c in icp.get("customers") or []}
    comp_names = {core.norm(c["name"]) for c in icp.get("competitors") or []}
    found, rival_seeds, rival_people = [], [], []
    own |= {seller.domain_of(d) for d in f.get("competitors") or []} - {None}
    if f.get("targets"):
        ids = seller.identify(t, f["targets"])
        found += [account_from_identity(c, "you named it") for c in ids.values()]
        missing = [d for d in f["targets"] if d not in ids]
        if missing:
            notes.append(f"Couldn't find {', '.join(missing)} on LinkedIn.")
    else:
        # customers of the competitors: they already pay for the category
        pinned = f.get("competitors") or []
        if (f.get("rivals", True) or pinned) and domain:
            if pinned:
                pid = seller.identify(t, pinned)
                comps = [{"name": (pid.get(d) or {}).get("name") or d, "domain": d, "linkedin_id": (pid.get(d) or {}).get("linkedin_id"),
                          "linkedin_url": (pid.get(d) or {}).get("linkedin_url")} for d in pinned]
            else:
                comps = rivals.competitors(icp, 6)
            rc, summary = [], []
            if comps:
                deep = bool(pinned)
                big = t.left > 0.5
                try:
                    rc, summary, rival_people = rivals.customers_of(
                        t, comps, (len(comps) if deep else 3) if t.left > 0.3 else 0, fresh, deep=deep,
                        titles=(icp.get("practitioner_titles") or [])[:25] + (icp.get("titles") or [])[:15],
                        user_pages=4 if big else 2, verify=100 if big else 40)
                except llm.LLMError as e:
                    notes.append(f"Couldn't read the competitors' customers: {e}.")
                stats["competitors"] = summary
                by_dom = seller.identify(t, [c["domain"] for c in rc if c.get("domain")])
                by_name = seller.identify(t, names=[c["name"] for c in rc if not c.get("domain")])
                for c in rc:
                    hit = by_dom.get(c.get("domain")) if c.get("domain") else by_name.get(c["name"])
                    if not hit or not hit.get("linkedin_id"):
                        continue
                    a = account_from_identity(hit, f"uses {c['competitor']}")
                    a["uses"] = [{"competitor": c["competitor"], "evidence": c["evidence"], "source": c.get("source")}]
                    found.append(a)
                    if hit.get("domain"):
                        rival_seeds.append(hit["domain"])
                # the companies of people who use (or used to work at) the competitor
                if rival_people:
                    got = seller.identify(t, urls=[r["company_url"] for r in rival_people if r.get("company_url")])
                    miss = [r["company"] for r in rival_people if r.get("company") and not got.get(r.get("company_url") or "")]
                    got.update(seller.identify(t, names=miss))
                    idx = {}
                    for k, v in got.items():
                        idx[k] = v
                        if v.get("linkedin_id"):
                            idx[v["linkedin_id"]] = v
                    for r in rival_people:
                        hit = idx.get(r.get("company_url") or "") or idx.get(r.get("company_id") or "") or idx.get(r.get("company") or "")
                        acc = account_from_identity(hit, "") if hit and hit.get("linkedin_id") else \
                            {"name": r.get("company"), "domain": None, "linkedin_url": r.get("company_url"), "linkedin_id": r.get("company_id"),
                             "size": None, "industry": None, "hq": None, "description": "", "sources": []}
                        if not acc.get("linkedin_id") or not acc.get("name"):
                            continue
                        r["company_id"] = acc["linkedin_id"]
                        if r["competitor_use"] == "uses":
                            acc["sources"] = [f"uses {r['competitor']}"]
                            acc["uses"] = [{"competitor": r["competitor"], "evidence": "their staff name it on LinkedIn",
                                            "source": r.get("public_url") or r["url"]}]
                        else:
                            acc["sources"] = [f"former {r['competitor']} staff there"]
                        found.append(acc)
                if summary:
                    bits = []
                    for x in summary:
                        b = f"{x['name']}: {x['customers']} customers from {x['pages']} pages"
                        b += f" ({x['case_studies']} case studies)" if x.get("case_studies") else ""
                        b += f", {x['search_results']} search results" + (f", {x['vendor_links']} vendor links" if x["vendor_links"] else "")
                        if "users" in x:
                            b += f"; on LinkedIn {x['users']} people in buyer roles name it and {x['alumni']} used to work there"
                        bits.append(b)
                    notes.append("Competitors' customers. " + ". ".join(bits) + ".")
        own_seeds = sorted(cust)[:9]
        # judge the competitors' customers now, and grow only from the ones that fit
        rival_accts = [a for a in merge_accounts(found).values() if a.get("uses")]
        if rival_accts and rival_seeds:
            try:
                judge_accounts(rival_accts, icp, fresh)
                good = {a.get("domain") for a in rival_accts if a.get("kind") == "buyer" and (a.get("fit") or 0) >= 2}
                rival_seeds = [d for d in rival_seeds if d in good] or rival_seeds
                verdict = {a["linkedin_id"]: a for a in rival_accts}
                for a in found:
                    v = verdict.get(a.get("linkedin_id"))
                    if v and v.get("fit") is not None:
                        a.update(fit=v["fit"], kind=v["kind"], reason=v["reason"])
            except llm.LLMError:
                pass
        rs = list(dict.fromkeys(rival_seeds))
        seeds = f.get("seeds") or (own_seeds[:6] + rs[:6] if own_seeds and rs else own_seeds or rs[:12]) \
            or [seller.domain_of(c["domain"]) for c in icp.get("example_buyers") or []][:9]
        seeds = [s for s in seeds if s]
        groups = [seeds[i:i + 3] for i in range(0, len(seeds), 3)][:4]
        with ThreadPoolExecutor(4) as ex:
            looks = [c for g in ex.map(lambda g: seller.lookalikes(t, g, icp.get("sizes") or [], iso), groups) for c in g]
        look_domains = list(dict.fromkeys(c["domain"] for c in looks if c["domain"] not in own | cust))
        ids = seller.identify(t, look_domains)
        desc = {c["domain"]: c for c in looks}
        for d in look_domains:
            c = ids.get(d)
            if c and c.get("linkedin_id"):
                a = account_from_identity(c, "like your customers" if not f.get("seeds") else "like the companies you named")
                a["description"] = a["description"] or desc[d]["description"]
                found.append(a)
        ind = [i for i, _ in icp.get("industry_ids") or []][:3]
        geo_id = None
        if iso:
            cg = ps.resolve_places(t, {"places": [icp["countries"][0]["name"]]})
            geo_id = cg[0]["geoId"] if cg else None
        if not pinned or len(found) < 60:
            found += company_search(t, ind, icp.get("sizes") or [], geo_id)
    accts = merge_accounts(found)
    left_out = Counter()
    for k, a in list(accts.items()):
        n = core.norm(a.get("name"))
        why = ("yours" if a.get("domain") == domain or (me and a.get("linkedin_id") == me.get("linkedin_id")) else
               "competitor" if a.get("domain") in own or n in comp_names else
               "customer" if a.get("domain") in cust or n in cust_names else
               "size" if not f.get("targets") and not a.get("uses") and icp.get("sizes") and a.get("size") and a["size"] not in icp["sizes"]
               else None)
        if why:
            left_out[why] += 1
            del accts[k]
    pool = list(accts.values())
    stats["accounts_found"] = len(found)
    stats["accounts_considered"] = len(pool)

    if not pool:
        notes.append("Found no companies to judge. Add who you sell to (\"fintech companies in the UK\") or name a few customers.")
        return done("ok", icp)
    try:
        judge_accounts(pool, icp, fresh)
    except llm.LLMError as e:
        notes.append(f"Couldn't judge the companies: {e}.")
        return done("error", icp)
    for a in pool:
        if a.get("fit") is None:
            a.update(fit=0, kind="not_a_fit", reason="not judged")
    src_rank = {"you named it": 0, "like your customers": 1, "like the companies you named": 1, "LinkedIn industry search": 2}
    src_rank.update({s: 0 for a in pool for s in a["sources"] if s.startswith("uses ")})
    fit = [a for a in pool if a["kind"] == "buyer" and a["fit"] >= 2] if not f.get("targets") else pool
    fit.sort(key=lambda a: (-a["fit"], min(src_rank.get(s, 3) for s in a["sources"]), a.get("name") or ""))
    kinds = Counter(a["kind"] for a in pool)
    stats.update({"accounts_fit": len(fit), "accounts_by_kind": dict(kinds)})
    by_src = [(sum(1 for a in pool if any(s.startswith("uses ") for s in a["sources"])), "competitors' customers"),
              (sum(1 for a in pool if any(s.startswith("like ") for s in a["sources"])), "like those customers"),
              (sum(1 for a in pool if "LinkedIn industry search" in a["sources"]), "from LinkedIn by industry and size"),
              (sum(1 for a in pool if "you named it" in a["sources"]), "you named")]
    msg = (f"{len(pool)} companies to judge ({', '.join(f'{n} {lbl}' for n, lbl in by_src if n)}). "
           f"Claude judged {len(fit)} a fit")
    extra = [f"{kinds[k]} {lbl}" for k, lbl in (("competitor", "competitors"), ("partner", "partners or vendors to the same buyers"),
                                                ("not_a_fit", "not a fit")) if kinds.get(k)]
    lo = [f"{left_out[k]} {lbl}" for k, lbl in (("competitor", "known competitors"), ("customer", "your customers"),
                                               ("size", "outside the size range"), ("yours", "your own company")) if left_out.get(k)]
    notes.append(msg + (f"; set aside {', '.join(extra)}" if extra else "") + "." + (f" Left out before judging: {', '.join(lo)}." if lo else ""))

    # 3. people at the companies that fit
    want = icp.get("titles") or []
    pages_left = int(max(0, t.left - 0.01) / (LEAD_PAGE * 1.2))
    n_pages = max(1, min(math.ceil(len(fit) / GROUP), math.ceil(f["count"] / 10), pages_left))
    people = find_people(t, fit, want, geo, n_pages)
    mine = {r["id"] for r in rival_people}
    people = [r for r in people if r["id"] not in mine] + rival_people
    for r in people:
        r["_rank"] = title_rank(r.get("title"), want) + (100 if r.get("competitor_use") == "uses" else 50 if r.get("competitor_use") else 0)
    people = attach(people, accts)
    searched = min(len(fit), n_pages * GROUP)
    if people:
        try:
            judge_people(people, icp, fresh)
        except llm.LLMError as e:
            notes.append(f"Couldn't check the titles: {e}.")

    # 4. timing
    with_people = list({r["account"]["linkedin_id"]: r["account"] for r in people}.values())
    if with_people and icp.get("hiring_titles"):
        gl = [g["geoId"] for g in geo[:2]]
        if not gl:
            top = [c for c, _ in Counter(country_of(r.get("location")) for r in people if country_of(r.get("location"))).most_common(2)]
            gl = [g["geoId"] for g in ps.resolve_places(t, {"places": top})] if top else []
        jobs = hiring(t, with_people, icp["hiring_titles"], gl)
        for a in with_people:
            k = core.company_key(a.get("linkedin_url"), a.get("name"))
            a["jobs"] = sorted(jobs.get(k) or jobs.get(core.company_key(None, a.get("name"))) or [],
                               key=lambda j: j["date"] or "", reverse=True)

    rows = []
    for r in people:
        a = r["account"]
        r.update({"uses_competitor": ", ".join(sorted({u["competitor"] for u in a.get("uses") or []})) or None,
                  "account_id": a.get("linkedin_id"), "company_domain": a.get("domain"), "company_url": r.get("company_url") or a.get("linkedin_url"),
                  "account_fit": a["fit"], "account_reason": a["reason"], "company_size": a.get("size"),
                  "company_industry": a.get("industry"), "account_source": ", ".join(a["sources"])})
        for u in (a.get("uses") or [])[:1]:
            core.add_signal(r, "uses_competitor", f"Uses {u['competitor']} ({u['evidence']})", None, u.get("source"), "high", "account")
        js = a.get("jobs") or []
        if js:
            titles = list(dict.fromkeys(j["title"] for j in js))
            core.add_signal(r, "hiring", f"{a['name']} is hiring: {', '.join(titles[:2])}"
                            + (f" (and {len(titles) - 2} more)" if len(titles) > 2 else ""), js[0]["date"], js[0]["url"], "high", "account")
            r["open_roles"] = len(js)
        m = r.get("months_in_role")
        if m is not None and m <= 6:
            core.add_signal(r, "new_role", f"New in role: {m} month{'s' * (m != 1)} in", None, r["url"], "high" if m <= 3 else "medium")
        if r.get("competitor_use") == "uses":
            core.add_signal(r, "uses_personally", r["competitor_note"], None, r.get("public_url") or r["url"], "high")
        elif r.get("competitor_use") == "alumni":
            core.add_signal(r, "competitor_alumni", r["competitor_note"], None, r.get("public_url") or r["url"], "medium")
        bf = r.get("buyer_fit")
        r["why_not"] = ("" if bf is None or bf >= 2 else f"probably not the buyer: {r.get('buyer_reason') or 'title'}")
        if a.get("kind") != "buyer" or (a.get("fit") or 0) < 2:
            r["why_not"] = "; ".join(x for x in [f"company isn't a fit: {a.get('reason')}", r["why_not"]] if x)
        r["score"] = score(r)
        rows.append(r)
    core.finish(rows)
    for r in rows:
        a = r.pop("account")
        r.pop("_rank", None)
        r.pop("_nth", None)
        r["why"] = " · ".join(x for x in [f"Fits: {a['reason']}", r["why"]] if x)
    matched = [r for r in rows if r["match"]]
    notes.append(f"Searched {searched} of those companies for {', '.join(want[:4])} and similar titles: "
                 f"{len(people)} people (at most {PER_ACCOUNT} a company); Claude judged {len(matched)} the buyer.")
    if n_pages * GROUP < len(fit):
        notes.append(f"{len(fit) - n_pages * GROUP} more companies fit; a bigger budget or count searches them too.")
    hire_n = sum(1 for a in with_people if a.get("jobs"))
    if with_people and icp.get("hiring_titles"):
        notes.append(f"{hire_n} of {len(with_people)} companies are hiring for {', '.join(icp['hiring_titles'][:3])} this month.")

    res["rows"] = rows
    res["accounts"] = [{k: a.get(k) for k in ("name", "domain", "linkedin_url", "size", "industry", "hq", "fit", "kind",
                                              "reason", "sources", "uses")} | {"people": sum(1 for r in rows if r.get("account_id") == a.get("linkedin_id")),
                                                                          "open_roles": len(a.get("jobs") or [])}
                       for a in sorted(pool, key=lambda a: (a["kind"] != "buyer", -a["fit"]))]
    res["competitor_customers"] = [{"company": a["name"], "domain": a.get("domain"), "linkedin_url": a.get("linkedin_url"),
                                    "competitor": u["competitor"], "evidence": u["evidence"], "source": u.get("source"),
                                    "fit": a.get("fit"), "kind": a.get("kind"), "reason": a.get("reason")}
                                   for a in pool for u in a.get("uses") or []]
    stats.update({"found": len(rows), "matches": len(matched),
                  "by_signal": {k: sum(1 for r in matched if any(s["kind"] == k for s in r["signals"]))
                                for k in ("uses_personally", "competitor_alumni", "uses_competitor", "hiring", "new_role")},
                  "two_or_more_signals": sum(1 for r in matched if len({s["kind"] for s in r["signals"]}) >= 2)})
    return done("ok", icp)


EXPORT_EXTRA = ["uses_competitor", "competitor_note", "account_fit", "account_reason", "buyer_fit", "buyer_reason", "company_size", "company_industry",
                "months_in_role", "open_roles", "account_source", "public_url"]
