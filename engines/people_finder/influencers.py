#!/usr/bin/env python3
"""Influencer finder: creators by niche, platform, place, audience size and engagement.

  influencers.py "fitness creators in Sydney on Instagram with 10k-100k followers"
  influencers.py "B2B marketing voices in India" --count 40
  influencers.py "micro food bloggers in Bangalore on Instagram and YouTube, engagement over 3%"

Sources, by platform:

  Instagram, TikTok, YouTube   a creator database searched by what creators
                               post about, with follower, place and engagement
                               filters. About US$0.007 a creator returned.
  YouTube (cheap)              YouTube's own channel search. US$0.001 a page.
  X                            X's people search, then followers and location
                               checked on each row. US$0.0003 a page.
  LinkedIn                     authors of recent posts on the niche, ranked by
                               the reactions and comments they get. US$0.001
                               for 50 posts.

With no platform named it picks by niche: LinkedIn, X and YouTube for
business topics; Instagram, YouTube and TikTok otherwise.

It keeps people, not brands: accounts that read as a business (academy,
agency, store, "we ...") are set aside unless the sentence says brands are
fine. Contact details are only those a creator lists publicly for work.
"""
from __future__ import annotations

import math
import re
from concurrent.futures import ThreadPoolExecutor

import core
import prospect as ps

NAME = "influencers"
TITLE = "Influencers"
EXAMPLES = [
    "fitness creators in Sydney on Instagram with 10k-100k followers",
    "B2B marketing voices in India",
    "micro food bloggers in Bangalore on Instagram and YouTube",
    "personal finance youtubers in the United States with over 50k subscribers",
]
HINT = ("Name the niche and the place; add a platform, a follower range (10k-100k, micro, over 50k) or an engagement floor if they matter. "
        "It picks the platforms for the niche when none is named, and sets brands aside unless you say brands are fine.")
BUDGET = 0.5
CREATOR = 0.007
ALL = ["instagram", "tiktok", "youtube", "x", "linkedin"]
LABEL = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube", "x": "X", "linkedin": "LinkedIn"}
PLATFORM_RX = {"instagram": r"\b(instagram|insta|ig|instagrammers?)\b", "tiktok": r"\b(tik\s*tok|tiktokers?)\b",
               "youtube": r"\b(youtube|youtubers?|yt)\b", "x": r"\b(twitter|tweeters?|x\.com)\b|\bon\s+x\b",
               "linkedin": r"\blinkedin\b"}
TIERS = [(r"\bnano\b", 1_000, 10_000), (r"\bmicro\b", 10_000, 100_000), (r"\bmid[- ]?(?:tier|size|sized)\b", 100_000, 500_000),
         (r"\bmacro\b", 500_000, 1_000_000), (r"\b(?:mega|celebrit(?:y|ies))\b", 1_000_000, None)]
NUM = r"(\d+(?:[.,]\d+)?)\s*(k|m|thousand|million|lakhs?|lacs?)?"
FOL = r"\s*\+?\s*(?:followers?|subscribers?|subs|fans|audience)"
BRANDS_OK = re.compile(r"(?i)\b(?:including|incl\.?|and|or|also)\s+brands\b|\bbrands?\s+(?:too|ok|allowed|welcome)\b|\bany\s+accounts?\b")
NICHE_STOP = re.compile(r"(?i)\b(influencers?|creators?|content\s+creators?|youtubers?|tiktokers?|instagrammers?|bloggers?|vloggers?|"
                        r"voices?|thought\s+leaders?|kols?|accounts?|channels?|handles?|pages?|profiles?|personalities|stars?|"
                        r"followers?|subscribers?|audience|niche|space|posts?|make|makes|about|top|best|popular|famous|known|"
                        r"engagement|rate|high|highly|engaged|brands?|including|also|too|platforms?|social|media)\b")
B2B_RX = re.compile(r"(?i)\b(b2b|saas|marketing|marketers?|sales|founders?|startups?|tech|ai|product|leadership|hr|recruiting|finance|"
                    r"fintech|devops|cyber\w*|data|engineering|growth|vc|venture|investing|cloud|security|ops|revops|seo)\b")
# Is the account a business? Judged on the name first, then on how the bio speaks.
BRAND_NAME = re.compile(r"(?i)\b(academy|agency|school|institute|university|college|official|store|shop|boutique|pvt|ltd|llc|inc|"
                        r"limited|company|corp|magazine|news|services|solutions|clinic|hospital|restaurant|cafe|marketplace|"
                        r"platform|portal|technologies|consulting|consultancy|council|association|foundation)\b")
FIRST_PERSON = re.compile(r"(?i)\b(i|i'm|i’m|im|i've|my|me|myself)\b|\bhi,?\s+i\b")
BIZ_BIO = re.compile(r"(?i)\b(we|our|us)\b|\b(company|marketplace|platform|portal|pvt|ltd|llc|agency|business\s+enquir\w*|"
                     r"order\s+now|shop\s+now|admissions?|franchise|wholesale|manufacturer|exporter|supplier|non-?profit|collective|"
                     r"community-driven|one\s+of\s+(?:the|\w+'s)\s+(?:largest|leading|biggest|best|top)|leading|largest|biggest)\b")
BRAND = BIZ_BIO  # kept for callers that test a single text


def looks_brand(r: dict) -> bool:
    if r["platform"] == "linkedin":
        return bool(r.get("is_company_page"))  # a personal profile is a person, whatever the headline sells
    name = " ".join(x for x in [r.get("name"), r.get("handle")] if x)
    bio = r.get("subtitle") or ""
    if BRAND_NAME.search(name):
        return True
    if FIRST_PERSON.search(bio):
        return False
    return bool(BIZ_BIO.search(bio))


# Where a niche lives, when the sentence names no platform. First match wins.
NICHE_PLATFORMS = [
    (r"b2b|saas|marketing|marketers?|sales|founders?|startups?|leadership|hr|recruit\w*|devops|cyber\w*|cloud|revops|"
     r"product\s+management|venture|vc|growth|seo|demand\s+gen|consulting|career|productivity", ["linkedin", "x", "youtube"]),
    (r"news|politic\w*|policy|journalis\w*|economics", ["x", "youtube"]),
    (r"personal\s+finance|investing|stocks?|trading|crypto\w*|money|real\s+estate|finance|fintech", ["youtube", "x", "instagram"]),
    (r"tech|gadgets?|coding|programming|developers?|ai|software|gaming|gamers?|esports|science|education|edtech", ["youtube", "x", "tiktok"]),
    (r"fitness|gym|yoga|food|recipes?|cooking|chefs?|beauty|makeup|skin\s*care|fashion|style|travel|parenting|moms?|"
     r"mums?|lifestyle|wellness|health|nutrition|home|decor|interior|pets?|dogs?|cats?|photography|art|music|dance|comedy", ["instagram", "tiktok", "youtube"]),
]


def pick_platforms(niche: str) -> list[str]:
    for rx, plats in NICHE_PLATFORMS:
        if re.search(rf"(?i)\b({rx})\b", niche or ""):
            return plats
    return ["instagram", "youtube", "tiktok"]


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _n(num: str, suf: str | None) -> int:
    v = float(num.replace(",", ""))
    suf = (suf or "").lower()
    mult = 1e3 if suf in ("k", "thousand") else 1e6 if suf in ("m", "million") else 1e5 if suf.startswith(("lakh", "lac")) else 1
    return int(v * mult)


def parse(text: str) -> dict:
    work = " " + (text or "").strip() + " "
    f = {"text": (text or "").strip(), "platforms": [], "followers_min": None, "followers_max": None, "engagement_min": None,
         "places": [], "niche": "", "brands_ok": bool(BRANDS_OK.search(work)), "count": 25}

    def cut(m):
        nonlocal work
        work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    m = re.match(r"(?i)\s*(?:please\s+)?(?:find|get|show|list|give)?\s*(?:me\s+)?(?:the\s+)?(?:top\s+)?(\d{1,3})\b(?!\s*(?:k|m|%|\+|-|–|to)\b)", work)
    if m:
        f["count"] = max(1, min(int(m.group(1)), 300))
        work = work[:m.start(1)] + " " * (m.end(1) - m.start(1)) + work[m.end(1):]
    for p, rx in PLATFORM_RX.items():
        for m in list(re.finditer(rx, work, re.I)):
            if p not in f["platforms"]:
                f["platforms"].append(p)
            cut(m)
    for m in list(re.finditer(rf"(?i)(?:with\s+)?(?:between\s+|from\s+)?{NUM}\s*(?:-|–|to|and)\s*{NUM}({FOL})?", work)):
        a, sa, b, sb, fol = m.groups()
        if not (sa or sb or fol):
            continue
        sa = sa or sb
        f["followers_min"], f["followers_max"] = _n(a, sa), _n(b, sb)
        cut(m)
    for m in list(re.finditer(rf"(?i)(?:with\s+)?(?:over|more\s+than|above|at\s+least|min(?:imum)?|>)\s*{NUM}({FOL})?|(?:with\s+)?{NUM}\s*\+({FOL})", work)):
        g = m.groups()
        if g[0] and (g[1] or g[2]):
            f["followers_min"] = _n(g[0], g[1])
            cut(m)
        elif g[3]:
            f["followers_min"] = _n(g[3], g[4])
            cut(m)
    for m in list(re.finditer(rf"(?i)(?:with\s+)?(?:under|below|less\s+than|fewer\s+than|up\s+to|at\s+most|max(?:imum)?|<)\s*{NUM}({FOL})?", work)):
        if m.group(2) or m.group(3):
            f["followers_max"] = _n(m.group(1), m.group(2))
            cut(m)
    for rx, lo, hi in TIERS:
        m = re.search(rx, work, re.I)
        if m:
            f["followers_min"] = f["followers_min"] or lo
            f["followers_max"] = f["followers_max"] or hi
            f["tier"] = m.group(0).strip().lower()
            cut(m)
    m = re.search(r"(?i)engagement(?:\s+rate)?\s*(?:of\s+)?(?:over|above|at\s+least|more\s+than|>|≥|min(?:imum)?)?\s*(\d+(?:\.\d+)?)\s*%", work)
    if m:
        f["engagement_min"] = float(m.group(1)) / 100
        cut(m)
    elif re.search(r"(?i)\bhigh(?:ly)?[- ]engag\w*", work):
        f["engagement_min"] = 0.03
    places, work = ps.find_places(work)
    f["places"] = places
    f["_unknown_places"] = [p for p, _, _ in ps.unknown_places(work)]
    work = BRANDS_OK.sub(" ", work)
    work = NICHE_STOP.sub(" ", work)
    work = ps.FILLER.sub(" ", work)
    work = re.sub(r"[^\w&+#' -]", " ", work)
    f["niche"] = re.sub(r"\s+", " ", work).strip(" -")
    if not (f["followers_min"] or f["followers_max"]):
        f["followers_min"], f["min_default"] = 1_000, True  # an influencer has an audience; say a range to change it
    if not f["platforms"]:
        f["platforms"] = pick_platforms(f["niche"])
        f["platforms_guessed"] = True
    return f


def band(f: dict) -> str:
    lo, hi = f.get("followers_min"), f.get("followers_max")
    if lo and hi:
        return f"{core.fmt_count(lo)}–{core.fmt_count(hi)}"
    return f"over {core.fmt_count(lo)}" if lo else f"under {core.fmt_count(hi)}" if hi else "any"


def reading(f: dict, places: list[str] | None = None) -> list[list[str]]:
    r = [["Niche", f.get("niche") or "(none: say what they post about)"],
         ["Platforms", ", ".join(LABEL[p] for p in f["platforms"])
          + (" (picked for this niche; name one to change it)" if f.get("platforms_guessed") else "")]]
    if places or f.get("places"):
        r.append(["Place", "; ".join(places or f["places"])])
    r.append(["Audience", band(f) + " followers" + (" (the default; say a range to change it)" if f.get("min_default") else "")
              + ("; on LinkedIn, at least 10 reactions and comments a post" if "linkedin" in f["platforms"] else "")])
    if f.get("engagement_min"):
        r.append(["Engagement", f"at least {f['engagement_min'] * 100:g}%"])
    r.append(["Accounts", "people and brands" if f.get("brands_ok") else "people, not brands"])
    r.append(["How many", str(f.get("count", 25))])
    return r


# ---------------------------------------------------------------- sources
def creator_places(t: core.Treg, platform: str, names: list[str]) -> list[dict]:
    out = []
    for n in names:
        d = t.call("creator_places", "leewou.creators.filters.values", query={"platform": platform, "query": n, "limit": "3"})
        locs = (d or {}).get("locations") or []
        hit = next((x for x in locs if (x.get("name") or "").lower().startswith(n.lower()[:4])), locs[0] if locs else None)
        if hit:
            out.append(hit)
    return out


def contacts_of(c) -> str | None:
    if isinstance(c, dict):
        c = [{"type": k, "value": v} for k, v in c.items()]
    for x in c or []:
        v = x.get("value") if isinstance(x, dict) else x
        if isinstance(v, str) and EMAIL.fullmatch(v.strip()):
            return v.strip()
    return None


def database(t: core.Treg, f: dict, platform: str, locs: list[dict], want: int) -> tuple[list[dict], int | None]:
    """The creator database: niche from what they post, with audience filters."""
    creator = {}
    if f.get("followers_min") or f.get("followers_max"):
        creator["followers"] = {k: v for k, v in (("min", f.get("followers_min")), ("max", f.get("followers_max"))) if v}
    if f.get("engagement_min"):
        creator["engagement_rate"] = {"min": f["engagement_min"]}

    def ask(loc_names, size):
        c = dict(creator)
        if loc_names:
            c["locations"] = loc_names
        body = {"platform": platform, "filters": {"creator": c, "content": {"keywords": f["niche"]}} if f.get("niche") else {"creator": c},
                "sort": {"by": "keyword_relevance" if f.get("niche") else "engagement_rate", "direction": "desc"},
                "page": 1, "page_size": size}
        return t.call("creators", "leewou.creators.search", body=body, est=size * CREATOR * 1.05)

    size = max(1, min(50, want, int(t.left / (CREATOR * 1.05)) if not t.dry_run else want))
    names = [x["name"] for x in locs]
    d = ask(names, size)
    basis = "location filter"
    if d is not None and not d.get("creators") and locs:  # an empty page is free: widen to the country once
        countries = list(dict.fromkeys((x.get("title") or "").split(",")[-1].strip() for x in locs if x.get("title")))
        if countries and countries != names:
            d = ask(countries, size)
            basis = "country filter"
    rows = []
    for i, c in enumerate((d or {}).get("creators") or []):
        bio = c.get("bio") or ""
        r = core.new_row(name=c.get("full_name") or c.get("username"), url=c.get("url"), platform=platform,
                         handle="@" + c["username"] if c.get("username") else None, subtitle=bio,
                         followers=c.get("followers"), engagement_rate=c.get("engagement_rate"), location=c.get("location"))
        r.update({"avg_likes": c.get("avg_likes"), "avg_views": c.get("avg_views"), "verified": bool(c.get("is_verified")),
                  "account_type": c.get("account_type"), "relevance_rank": i, "source": "creator database",
                  "place_basis": basis if locs else None, "niche_basis": "what they post"})
        mail = contacts_of(c.get("contacts")) or next(iter(EMAIL.findall(bio)), None)
        if mail:
            r["email"], r["email_source"] = mail, "listed publicly by the creator"
        rows.append(r)
    return rows, (d or {}).get("total")


def youtube_search(t: core.Treg, f: dict, pages: int = 2) -> list[dict]:
    rows = []
    for kw in dict.fromkeys([f["niche"], " ".join(x for x in [f["niche"], (f.get("places") or [""])[0]] if x).strip()]):
        if kw:
            rows += _youtube(t, kw, pages, len(rows))
    return rows


def _youtube(t: core.Treg, keyword: str, pages: int, start: int) -> list[dict]:
    rows, tok = [], None
    q = {"keyword": keyword, "need_format": "true"}
    for i in range(pages):
        d = t.call("yt_channels", "tikhub.x.youtube-web-v2-search-channels", query={**q, **({"continuation_token": tok} if tok else {})})
        data = (d or {}).get("data") or {}
        for c in data.get("channels") or []:
            h = c.get("handle")
            url = f"https://www.youtube.com/{h}" if h else f"https://www.youtube.com/channel/{c.get('channel_id')}"
            r = core.new_row(name=c.get("title"), url=url, platform="youtube", handle=h, subtitle=c.get("description"),
                             followers=core.parse_count(c.get("subscriber_count_text") or ""))
            r.update({"source": "YouTube search", "relevance_rank": start + len(rows)})
            rows.append(r)
        tok = data.get("continuation_token")
        if not tok or not data.get("has_more"):
            break
    return rows


def x_search(t: core.Treg, f: dict, pages: int = 3) -> list[dict]:
    queries = [f["niche"]] + ([f"{f['niche']} {f['places'][0]}"] if f.get("places") else [])
    rows = []
    for q in queries:
        cur = None
        for _ in range(pages):
            d = t.call("x_users", "getxapi.x.search.users", query={"q": q, **({"cursor": cur} if cur else {})})
            for u in (d or {}).get("users") or []:
                if u.get("protected"):
                    continue
                r = core.new_row(name=u.get("name"), url=u.get("url") or f"https://x.com/{u.get('userName')}", platform="x",
                                 handle="@" + u["userName"] if u.get("userName") else None, subtitle=u.get("description"),
                                 followers=u.get("followers"), location=u.get("location") or None)
                r.update({"verified": bool(u.get("isBlueVerified") or u.get("isVerified")), "source": "X search",
                          "relevance_rank": len(rows)})
                mail = next(iter(EMAIL.findall(u.get("description") or "")), None)
                if mail:
                    r["email"], r["email_source"] = mail, "listed in their X bio"
                rows.append(r)
            cur = (d or {}).get("next_cursor")
            if not cur or not (d or {}).get("has_more", True):
                break
    return rows


def linkedin_voices(t: core.Treg, f: dict, pages: int = 2) -> list[dict]:
    """People whose recent posts on the niche draw the most reactions and comments."""
    qs = [f["niche"]] + ([f"{f['niche']} {f['places'][0]}"] if f.get("places") else [])
    jobs = [(q, p) for q in qs for p in range(1, pages + 1)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: t.call("posts", "harvestapi.linkedin.post.search",
                                           query={"search": j[0], "postedLimit": "month", "page": str(j[1])}), jobs))
    acc = {}
    for d in res:
        for e in (d or {}).get("elements") or []:
            a = e.get("author") or {}
            if not a.get("publicIdentifier") and a.get("type") == "profile":
                continue
            key = a.get("publicIdentifier") or a.get("universalName") or a.get("name")
            eng = e.get("engagement") or {}
            x = acc.setdefault(key, {"a": a, "posts": 0, "likes": 0, "comments": 0, "shares": 0, "latest": "", "best": None})
            x["posts"] += 1
            x["likes"] += eng.get("likes") or 0
            x["comments"] += eng.get("comments") or 0
            x["shares"] += eng.get("shares") or 0
            date = ((e.get("postedAt") or {}).get("date") or "")[:10]
            if date > x["latest"]:
                x["latest"] = date
            if not x["best"] or (eng.get("likes") or 0) > x["best"][0]:
                x["best"] = ((eng.get("likes") or 0), core.clean_url(e.get("linkedinUrl")))
    rows = []
    for x in acc.values():
        a = x["a"]
        url = f"https://www.linkedin.com/in/{a['publicIdentifier']}" if a.get("type") == "profile" else core.clean_url(a.get("linkedinUrl"))
        r = core.new_row(name=a.get("name"), url=url, platform="linkedin", handle=a.get("publicIdentifier"),
                         subtitle=a.get("info"))
        per = (x["likes"] + x["comments"]) / max(1, x["posts"])
        r.update({"posts_last_month": x["posts"], "reactions_per_post": round(per), "source": "LinkedIn posts",
                  "is_company_page": a.get("type") == "company", "latest_post": x["latest"], "best_post": x["best"][1] if x["best"] else None,
                  "niche_basis": "their recent posts", "public_url": url if a.get("type") == "profile" else None})
        core.add_signal(r, "posting", f"{x['posts']} post{'s' if x['posts'] > 1 else ''} on “{f['niche']}” in the last month, "
                        f"about {core.fmt_count(per)} reactions and comments each", x["latest"], r["best_post"],
                        "high" if per >= 100 else "medium" if per >= 25 else "low")
        rows.append(r)
    return rows


# ---------------------------------------------------------------- judging
def judge(rows: list[dict], f: dict, terms: list[str]) -> None:
    niche = [w for w in re.findall(r"[a-z0-9&+#'-]{3,}", (f.get("niche") or "").lower())]
    lo, hi = f.get("followers_min"), f.get("followers_max")
    for r in rows:
        why, keep = [], r.get("signals") or []
        r["signals"] = [s for s in keep if s["kind"] == "posting"]
        text = " ".join(x for x in [r.get("name"), r.get("handle"), r.get("subtitle")] if x)
        brandish = looks_brand(r)
        r["looks_like_brand"] = brandish
        if brandish and not f.get("brands_ok"):
            why.append("looks like a business, not a person")
        fol = r.get("followers")
        if (lo or hi) and (r["platform"] != "linkedin" or fol is not None):
            if fol is None:
                why.append("follower count unknown")
            elif (lo and fol < lo) or (hi and fol > hi):
                why.append(f"{core.fmt_count(fol)} followers")
        if r["platform"] == "linkedin" and (r.get("reactions_per_post") or 0) < 10:
            why.append(f"little engagement ({r.get('reactions_per_post') or 0} reactions and comments a post)")
        if f.get("engagement_min") and isinstance(r.get("engagement_rate"), (int, float)) and r["engagement_rate"] < f["engagement_min"]:
            why.append(f"engagement {r['engagement_rate'] * 100:.1f}%")
        hits = sum(1 for w in niche if w in text.lower())
        r["niche_hits"] = hits
        if niche and not hits and not r.get("niche_basis"):
            why.append("niche not in their name or bio")
        if terms:
            p = core.in_place(r.get("location"), terms)
            basis = r.get("place_basis")
            if p is None and in_bio(r.get("subtitle"), terms):
                p, basis = True, "bio names the place"
            if p is True:
                basis = basis if basis in ("location filter", "bio names the place") else "location on the profile"
            elif p is False and basis != "location filter":
                why.append(f"based in {r['location']}")
            elif p is None and basis == "country filter":
                why.append("only the country matched")
            elif p is None and basis not in ("location filter", "profile mentions the place"):
                why.append("place not confirmed")
            r["place_basis"] = basis
        # reasons in the user's words
        if fol:
            core.add_signal(r, "reach", f"{core.fmt_count(fol)} {'subscribers' if r['platform'] == 'youtube' else 'followers'} on "
                            f"{LABEL[r['platform']]}", strength="medium")
        if isinstance(r.get("engagement_rate"), (int, float)) and r["engagement_rate"]:
            er = r["engagement_rate"]
            core.add_signal(r, "engagement", f"{er * 100:.1f}% engagement", strength="high" if er >= 0.03 else "medium" if er >= 0.01 else "low")
        if r.get("place_basis"):
            core.add_signal(r, "place", f"Place: {r['place_basis']}", strength="low")
        if r.get("email"):
            core.add_signal(r, "contact", "Public contact email", strength="low")
        r["why_not"] = "; ".join(why)
        r["score"] = score(r, f)


def in_bio(bio: str | None, terms: list[str]) -> bool:
    return bool(bio) and core.in_place(bio, terms) is True


def score(r: dict, f: dict) -> int:
    rank = r.get("relevance_rank")
    rel = 30 - min(30, rank) if rank is not None and r.get("source") == "creator database" else min(30, 12 * (r.get("niche_hits") or 0))
    if r["platform"] == "linkedin":
        per = r.get("reactions_per_post") or 0
        eng = 30 if per >= 200 else 22 if per >= 75 else 14 if per >= 25 else 6 if per >= 8 else 0
        eng += min(8, 2 * (r.get("posts_last_month") or 0))
    else:
        er = r.get("engagement_rate")
        eng = 0 if not isinstance(er, (int, float)) else 30 if er >= 0.06 else 24 if er >= 0.03 else 15 if er >= 0.015 else 6 if er >= 0.005 else 0
    reach = core.log_scale(r.get("followers"), 1e3, 1e6, 20)
    place = 10 if r.get("place_basis") else 0
    return int(rel + eng + reach + place + (5 if r.get("verified") else 0) + (5 if r.get("email") else 0))


def dedupe(rows: list[dict]) -> list[dict]:
    out = {}
    for r in rows:
        k = r["id"]
        if k not in out or (r.get("source") == "creator database" and out[k].get("source") != "creator database"):
            out[k] = r
    return list(out.values())


# ---------------------------------------------------------------- run
def run(text: str | None = None, brief: dict | None = None, budget: float = 0.5, count: int | None = None,
        fresh: bool = False, dry_run: bool = False) -> dict:
    f = dict(brief) if brief else parse(text or "")
    f["text"] = f.get("text") or text or ""
    if count:
        f["count"] = count
    f["count"] = max(1, min(int(f.get("count") or 25), 300))
    t = core.Treg(budget, core.OUT / "cache", fresh, dry_run)
    sup = core.load_suppression()
    notes, rows, totals = [], [], {}
    if not f.get("niche"):
        notes.append("No niche named; say what they post about (\"fitness\", \"B2B marketing\", \"personal finance\").")
    db_platforms = [p for p in f["platforms"] if p in ("instagram", "tiktok", "youtube")]
    if f.get("platforms_guessed") and any(p in f["platforms"] for p in ("linkedin", "x")):
        db_platforms = [p for p in db_platforms if p == "instagram"]  # YouTube's own search is enough here; keep the budget for checks

    # places: the creator database has its own place list; LinkedIn and X are matched on text
    names = list(f.get("places") or [])
    locs = {}
    for p in db_platforms:
        locs[p] = creator_places(t, p, names + list(f.get("_unknown_places") or []))
        for x in locs[p]:
            if x["name"] not in names and any(x["name"].lower().startswith(u.lower()[:4]) for u in f.get("_unknown_places") or []):
                names.append(x["name"])
                f["niche"] = re.sub(r"\s+", " ", re.sub(rf"(?i)\b{re.escape(x['name'])}\b", " ", f["niche"])).strip()
    if f.get("_unknown_places") and not db_platforms:
        names += f["_unknown_places"]  # X and LinkedIn: checked against each row's location text
    f["places"] = names
    f.pop("_unknown_places", None)
    terms = core.place_terms(names, [x.get("title") or "" for v in locs.values() for x in v])

    keep = 0.4 if "linkedin" in f["platforms"] and f.get("places") else 0.15  # for reading LinkedIn profiles
    share = (t.left * (1 - keep) / len(db_platforms)) if db_platforms else 0
    want = max(5, math.ceil(f["count"] * 1.6 / len(f["platforms"])))

    def job(p):
        if p in db_platforms and (dry_run or share >= CREATOR * 3):
            sub = core.Treg(share, core.OUT / "cache", fresh, dry_run)
            got, total = database(sub, f, p, locs.get(p) or [], want)
            with t.lock:
                t.spent += sub.spent
                t.ledger += sub.ledger
            return p, got, total
        if p == "youtube":
            return p, youtube_search(t, f), None
        if p == "x":
            return p, x_search(t, f), None
        if p == "linkedin":
            return p, linkedin_voices(t, f), None
        return p, [], None
    with ThreadPoolExecutor(4) as ex:
        for p, got, total in ex.map(job, f["platforms"]):
            rows += got
            totals[p] = total
    if "youtube" in db_platforms and not any(r["platform"] == "youtube" for r in rows) and not dry_run:
        rows += youtube_search(t, f)  # the database had no budget or no match: YouTube's own search is cheap
    rows = [r for r in dedupe(rows) if not core.suppressed(sup, r["url"], r.get("handle"), r.get("name"))]
    judge(rows, f, terms)
    core.finish(rows)
    li = sorted([r for r in rows if r["platform"] == "linkedin" and not r.get("is_company_page") and (r.get("reactions_per_post") or 0) >= 10
                 ], key=lambda r: -(r.get("reactions_per_post") or 0))
    if li and terms and not dry_run:
        free, rest = core.split_cached(t, li)
        core.read_profiles(t, free)
        n = min(len(rest), max(0, int(t.left * 0.9 / 0.0025)), f["count"] * 2)
        core.read_profiles(t, rest[:n])
        judge(rows, f, terms)
        core.finish(rows)
        notes.append(f"Read {sum(1 for r in li if r.get('checked'))} of {len(li)} LinkedIn voices' profiles to check where they are "
                     "(about US$0.002 each); the rest need more budget.")

    by_p = {}
    for r in rows:
        x = by_p.setdefault(r["platform"], {"found": 0, "matches": 0})
        x["found"] += 1
        x["matches"] += 1 if r["match"] else 0
    for p in f["platforms"]:
        x = by_p.get(p, {"found": 0, "matches": 0})
        src = {"linkedin": "authors of LinkedIn posts from the last month", "x": "X people search",
               "youtube": "creator database" if p in db_platforms and totals.get(p) is not None else "YouTube channel search"}.get(p, "creator database")
        extra = f" (about {totals[p]:,} in the database fit the filters)" if totals.get(p) else ""
        notes.append(f"{LABEL[p]}: {x['found']} found, {x['matches']} fit, from the {src}{extra}.")
    if any(r.get("source") in ("X search", "YouTube search") for r in rows) and terms:
        notes.append("X and YouTube search match names and bios, so place is checked on the location or bio text each account shows.")
    if "linkedin" in f["platforms"]:
        notes.append("LinkedIn voices are ranked by the reactions and comments their recent posts get.")
    m = [r for r in rows if r["match"]]
    stats = {"found": len(rows), "matches": len(m), "by_platform": by_p, "with_email": sum(1 for r in m if r.get("email")),
             "brands_set_aside": sum(1 for r in rows if r.get("looks_like_brand") and not f.get("brands_ok"))}
    return {"specialist": NAME, "status": "planned" if dry_run else "ok", "text": f["text"], "brief": f,
            "reading": reading(f, names), "notes": notes, "rows": rows, "stats": stats, "generated_at": core.now_utc(),
            "cost": t.cost()}


EXPORT_EXTRA = ["avg_likes", "avg_views", "verified", "account_type", "looks_like_brand", "place_basis", "niche_basis",
                "posts_last_month", "reactions_per_post", "latest_post", "best_post", "source"]
FOLLOW_UPS = {}
