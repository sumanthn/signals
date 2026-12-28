"""Does the category exist, and is anyone looking for it?

Two facts per candidate name: how many companies sell it (Google results, read by Claude) and how many
people search for it (two keyword sources, because either can be badly wrong alone: for "digital twin"
in the US one said 10 searches a month and the other 9,900, on 28 December 2026). Together they give
one of four states, and each asks for different marketing:

  searched  people already search for it            -> meet the demand that exists
  open      people search for it, but few sell it  -> take it before someone else does
  quiet     companies sell it, but few search      -> go to buyers yourself
  unknown   few sell it and few search             -> teach people, or use a name they know

And one trap: a name can be popular and mean something else. "Sales forecasting software" brings up
Salesforce, which is no use to an app that forecasts passers-by for a cafe. Those are marked `other`.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import llm

ENOUGH = 500      # US searches a month below which search can't feed a business. Our rule of thumb.
SELLERS = 5       # sellers seen in one page of results that make a category real
SCALE = {"us": 1.0, "in": 0.8, "uk": 0.25, "de": 0.25, "fr": 0.2, "ca": 0.13, "au": 0.1, "nz": 0.02, "sg": 0.03, "ae": 0.03}
PLACES = {"in": "India", "uk": "UK", "de": "Germany", "fr": "France", "ca": "Canada", "au": "Australia", "nz": "New Zealand", "sg": "Singapore", "ae": "UAE"}
STATES = {"searched": "people already search for it", "open": "people search for it, but few companies sell it", "quiet": "it exists, but few people search for it",
          "unknown": "few companies sell it and few people search for it", "other": "people who use this name mean something else"}

SELLER_SCHEMA = {"type": "object", "properties": {
    "sellers": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "sells": {"type": "string"}, "fits": {"type": "boolean"}},
                                          "required": ["name", "sells", "fits"]},
                "description": "Companies and brands in these results, up to 30. Go through the results one by one: the sites themselves, and each name in a title "
                "or snippet, including the names inside lists. Leave out media, review sites, marketplaces and agencies. sells: what it sells, in at "
                "most six words. fits: true only if that is what the category's name says. For 'footfall forecasting software', a footfall "
                "counter that also forecasts fits; a weather service or a sales forecasting tool doesn't."},
    "lists": {"type": "integer", "description": "How many results are independent lists, reviews or market reports about this kind of thing."},
    "mostly_about": {"type": "string", "description": "What the results are mostly about, in at most eight words."},
    "belongs": {"type": "boolean", "description": "Decide this last. True if the product does much the same job for the same kind of customer as the things in "
                "these results, even if it works differently. False if the name means a different kind of thing, though the words match."}},
    "required": ["sellers", "lists", "mostly_about", "belongs"]}
SELLER_SYSTEM = ("You read the Google results for one product category and report which companies sell it. Use only names the results show, each "
                 "once. Judge `fits` by the category's name, whether or not a seller resembles the product. Answer in the JSON schema.")


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def searches(t, words: list[str], country: str = "us") -> dict[str, dict]:
    """word -> {peak, trend, ad_price, sources}. `peak` is the best month in the past year in either source."""
    words = list(dict.fromkeys(w.lower().strip() for w in words if w.strip()))
    if not words:
        return {}
    body = {"method": "SerpstatKeywordProcedure.getKeywordsInfo", "id": "1", "params": {"keywords": words, "se": f"g_{country}"}}
    with ThreadPoolExecutor(2) as ex:
        a = ex.submit(t.call, "searches", "serpstat.google.keywords.volume", body, None, None, 0.0006 * len(words) + 0.0005)
        b = ex.submit(t.call, "searches", "seranking.google.keywords.volume", {"keywords": words}, {"source": country}, None, 0.019)
        a, b = a.result(), b.result()
    one = {x.get("keyword"): x for x in ((a or {}).get("result") or {}).get("data") or []} if isinstance(a, dict) else {}
    two = {x.get("keyword"): x for x in b if isinstance(x, dict)} if isinstance(b, list) else {}
    out = {}
    for w in words:
        x, y = one.get(w) or {}, two.get(w) or {}
        hist = y.get("history_trend") if isinstance(y.get("history_trend"), dict) else {}
        hist = [_num(hist[m]) for m in sorted(hist)]
        peak = max([_num(x.get("region_queries_count")), _num(y.get("volume"))] + hist)
        trend = "unclear"
        if len(hist) >= 9 and min(hist) > 0:
            first, last = sum(hist[:3]) / 3, sum(hist[-3:]) / 3
            if last < 0.05 * first or last > 20 * first:
                trend = "unclear"  # a jump like that is the source's counting, not the market
            else:
                trend = "rising fast" if last >= 1.5 * first else "falling" if last <= 0.6 * first else "steady"
        out[w] = {"peak": int(peak), "trend": trend, "ad_price": round(max(_num(x.get("cost")), _num(y.get("cpc"))), 2),
                  "sources": int(bool(x)) + int(bool(y))}
    return out


def sellers(t, names: list[str], consumers: bool, country: str = "us", fresh: bool = False, product: str = "") -> dict[str, dict]:
    def serp(name):
        # outside the US the country goes in the question too, or the lists that come back are American
        q = f"best {name} {'brands' if consumers else 'companies'} {PLACES.get(country, '')}".strip()
        d = t.call("sellers", "treg.google.serp.organic", body={"q": q, "limit": 20, "country": country}, est=0.004)
        rows = ((d or {}).get("output") or {}).get("results") or []
        return [f"- {r.get('title')} | {(r.get('snippet') or r.get('description') or '')[:260]} | {r.get('url') or r.get('link')}" for r in rows]

    def count(name):
        rows = serp(name)
        if not rows:
            return name, None
        x = llm.ask(f"The product: {product or 'not described'}\n\n=== CATEGORY: {name} ===\n" + "\n".join(rows), SELLER_SCHEMA, SELLER_SYSTEM, model="haiku", fresh=fresh)
        once = {re.sub(r"[^a-z0-9]", "", n["name"].lower()): n["name"] for n in reversed(x["sellers"]) if n["fits"]}
        return name, {"sellers": list(reversed(list(once.values()))), "lists": int(x.get("lists") or 0), "mostly_about": x.get("mostly_about"),
                      "belongs": x.get("belongs", True) or not product}

    with ThreadPoolExecutor(3) as ex:
        return {n: x for n, x in ex.map(count, names) if x}


def state(peak: int | None, n_sellers: int | None, country: str = "us") -> str | None:
    """None when we couldn't measure either."""
    if peak is None and n_sellers is None:
        return None
    enough = ENOUGH * SCALE.get(country, 0.1)
    if (peak or 0) >= enough:
        return "searched" if n_sellers is None or n_sellers >= 2 else "open"
    if (n_sellers or 0) >= SELLERS:
        return "quiet"
    return "unknown"


def check(t, cands: list[dict], consumers: bool, country: str = "us", fresh: bool = False, product: str = "", never: tuple = ()) -> list[dict]:
    """Adds `searches`, `trend`, `ad_price`, `sellers`, `state` to each candidate {name, searches_for}.
    `never` lists names, such as the client's, that must not go to a keyword or search service."""
    bare = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    ours = [bare(n) for n in never if len(bare(n or "")) > 3]
    safe = lambda w: not any(n in bare(w) for n in ours)
    # a new name is looked up on its own: other phrases would credit it with someone else's demand
    words = {c["name"]: list(dict.fromkeys(w.lower() for w in [c["name"]] + ([] if c.get("frame") == "new" else c.get("searches_for") or []) if safe(w)))[:3] for c in cands}
    with ThreadPoolExecutor(2) as ex:
        v = ex.submit(searches, t, [w for ws in words.values() for w in ws], country)
        # nobody sells under a name we've just made up, so results for it would only show neighbours
        s = ex.submit(sellers, t, [c["name"] for c in cands if c.get("frame") != "new" and safe(c["name"])], consumers, country, fresh,
                      product)
        vol, sel = v.result(), s.result()
    for c in cands:
        got = [(w, vol[w]) for w in words[c["name"]] if w in vol and vol[w]["sources"]]
        best = max(got, key=lambda x: x[1]["peak"], default=None)
        seen = sel.get(c["name"])
        c.update(searches=best[1]["peak"] if best else (0 if vol else None), searched_as=best[0] if best else None,
                 trend=best[1]["trend"] if best else None, ad_price=best[1]["ad_price"] if best else None,
                 sellers=seen["sellers"] if seen else None, lists=seen["lists"] if seen else None)
        c["state"] = state(c["searches"], len(c["sellers"]) if c["sellers"] is not None else None, country)
        if c.get("frame") == "new" and c["state"] != "searched":
            c["state"] = "unknown"  # we didn't look for sellers of a name we made up
        if seen and not seen["belongs"] and c["state"] != "unknown":  # a name nobody uses can't mean something else
            c.update(state="other", mostly_about=seen["mostly_about"])
    return cands
