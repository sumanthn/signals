"""Read a website, or one page of it, as plain text.

Pages are fetched directly, which is free and shows the address to nobody but the site itself. A page
that is blocked or comes back almost empty is read once more through treg's page reader (about
US$0.00025), and the page record says so. robots.txt is respected.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AGENT = "PageReader"  # the name robots.txt rules are matched against
UA = f"Mozilla/5.0 (compatible; {AGENT}/1.0)"
MIN_WORDS = 120
URL_RX = re.compile(r"(?i)^\s*(?:https?://)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24})(?=[/\s,;:?#]|$)([/?#][^\s,;]*)?[\s,;:]*")
LOCALE = re.compile(r"(?i)^/[a-z]{2}(?:[-_][a-z]{2})?/?$")
DROP = re.compile(r"(?is)<!--.*?-->|<(script|style|noscript|svg|template|iframe)\b.*?</\1\s*>")
BLOCK = re.compile(r"(?i)</?(?:p|div|li|ul|ol|tr|td|th|h[1-6]|section|article|header|footer|nav|main|br|button|option|dt|dd|"
                   r"blockquote|summary|figcaption|label)\b[^>]*>")
SKIP = re.compile(r"(?i)/(?:blogs?|news|press|legal|privacy|terms|careers?|jobs|log-?in|sign-?in|sign-?up|register|cart|account|cookies?|"
                  r"contact|status|investors?|events?|webinars?|tag|author|search)(?:[/?-]|$)|\.(?:pdf|jpe?g|png|zip|xml|ico|svg)$")
# whole path segments, so /case-studies/product-advice isn't taken for a product page
WANT = [("pricing", r"pricing|prices?|plans|membership|subscribe|subscriptions?"),
        ("product", r"products?|platform|features?|solutions?|services?|shop|menu|collections|our-(?:products?|menu|services?)"),
        ("how", r"how-?it-?works|how|overview|technology|method|docs|getting-?started|ingredients|our-ingredients"),
        ("faq", r"faqs?|questions|help"),
        ("about", r"about|about-us|company|our-story|story|mission|who-we-are")]


def kind_of(text: str) -> dict:
    """What the user gave us: a website, one page, a file of notes, or an idea in words."""
    text = text.strip()
    if len(text) < 400 and "\n" not in text and Path(text).expanduser().is_file():
        return {"kind": "idea", "idea": Path(text).expanduser().read_text(errors="replace")[:20000], "notes": "", "file": text}
    m = URL_RX.match(text)
    if not m:
        return {"kind": "idea", "idea": text, "notes": ""}
    path = m.group(2) or ""
    whole = path in ("", "/") or LOCALE.match(path) is not None
    return {"kind": "site" if whole else "page", "host": m.group(1).lower(),
            "url": f"https://{m.group(1).lower()}{path}", "notes": text[m.end():].strip()}


def _get(url: str, timeout: int = 20) -> tuple[str | None, str]:
    if not url.startswith(("http://", "https://")):
        return None, url
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*;q=0.8", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if "html" not in r.headers.get_content_type():
            return None, r.geturl()
        got, end = bytearray(), time.monotonic() + 2 * timeout  # the timeout above is for each read, so a slow drip could go on for ever
        while len(got) < 4_000_000 and time.monotonic() < end and (part := r.read1(65536)):
            got += part
        return bytes(got).decode(r.headers.get_content_charset() or "utf-8", "replace"), r.geturl()


META = re.compile(r"""(?i)<meta\b((?:\s+[\w:-]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>]+))?)*)""")


def description(raw: str) -> str:
    """What the page tells search engines it is. It takes one tag at a time: one pattern for the whole page took minutes on a big one."""
    for tag in META.findall(raw):
        at = {k.lower(): a or b or c for k, a, b, c in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", tag)}
        if at.get("name", "").lower() == "description":
            return html.unescape(at.get("content", "")).strip()
    return ""


def to_text(raw: str, limit: int = 9000) -> str:
    t = DROP.sub(" ", raw)
    t = re.sub(r"(?i)<h[1-3]\b[^>]*>", "\n# ", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", BLOCK.sub("\n", t)))
    out, seen = [], set()
    for line in t.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        key = line.lower().lstrip("# ")
        if len(key) < 2 or key in seen:
            continue
        seen.add(key)
        out.append(line)
    return "\n".join(out)[:limit]


def facts(raw: str) -> list[str]:
    """Names, prices and ratings the page publishes for search engines (JSON-LD)."""
    out = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            kinds = x.get("@type")
            kinds = kinds if isinstance(kinds, list) else [kinds]
            if any(k in ("Product", "SoftwareApplication", "Service", "Offer", "AggregateOffer", "Restaurant", "LocalBusiness") for k in kinds):
                rating = x.get("aggregateRating") if isinstance(x.get("aggregateRating"), dict) else {}
                bits = {**{k: x.get(k) for k in ("name", "description", "price", "lowPrice", "highPrice", "priceCurrency")},
                        "rating": rating.get("ratingValue"), "reviews": rating.get("reviewCount")}
                line = ", ".join(f"{k}: {str(v)[:220]}" for k, v in bits.items() if v not in (None, "", []) and not isinstance(v, (dict, list)))
                if line and f"{kinds[0]} ({line})" not in out:
                    out.append(f"{kinds[0]} ({line})")
            for v in x.values():
                if isinstance(v, (dict, list)):
                    walk(v)

    for block in re.findall(r"(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>", raw):
        try:
            walk(json.loads(block.strip()))
        except (json.JSONDecodeError, RecursionError):
            continue
    return out[:12]


def _links(raw: str, base: str, host: str, md: str = "") -> list[str]:
    """Links to the same site, from the page itself or from the page reader's markdown when the page wouldn't open for us."""
    root = host.removeprefix("www.")
    out = []
    for href in re.findall(r"""(?i)<a\b[^>]*\bhref\s*=\s*["']([^"'#?]+)""", raw) or re.findall(r"""\]\(\s*<?([^)\s"'#?>]+)""", md):
        u = urllib.parse.urljoin(base, html.unescape(href)).rstrip("/")
        p = urllib.parse.urlparse(u)
        if p.scheme in ("http", "https") and p.netloc.removeprefix("www.") == root and p.path and not SKIP.search(p.path) \
                and not re.search(r"[(){}<>$]|%7B", p.path) and u not in out:
            out.append(u)
    return out


def pick(links: list[str], start: str, kind: str, n: int, product: str = "") -> list[str]:
    """Pages that say what it is. For one page, the pages under it come first; for a website, the first links in its menu,
    because product pages are usually named after the product. A product asked for by name brings its own pages to the front."""
    path = lambda u: urllib.parse.urlparse(u).path.strip("/")
    own = path(start)
    links = [u for u in links if path(u) != own]
    named = []
    for _, rx in WANT:
        cands = sorted((u for u in links if re.fullmatch(rx, path(u).split("/")[-1], re.I)), key=lambda u: (path(u).count("/"), len(u)))
        named += [u for u in cands[:1] if u not in named]
    if kind == "page" and own:
        first = sorted((u for u in links if path(u).startswith(own + "/")), key=lambda u: (path(u).count("/"), len(u)))[:4]
    else:
        first = [u for u in links if path(u).count("/") == 0 and u not in named][:3]
    asked = [w for w in re.findall(r"[a-z0-9]{4,}", product.lower())]
    match = lambda u: sum(w in path(u).lower() for w in asked)
    theirs = sorted((u for u in links if match(u)), key=lambda u: (-match(u), path(u).count("/"), len(u)))[:3]
    return list(dict.fromkeys(theirs + first + named))[:n]


def read(url: str, kind: str, paid=None, n: int = 6, product: str = "") -> tuple[list[dict], list[str]]:
    """-> (pages, notes). `paid(url)` returns markdown for a page that can't be read directly, or None."""
    notes, robots = [], urllib.robotparser.RobotFileParser()
    host = urllib.parse.urlparse(url).netloc
    try:
        req = urllib.request.Request(f"https://{host}/robots.txt", headers={"User-Agent": UA})
        robots.parse(urllib.request.urlopen(req, timeout=10).read(500_000).decode("utf-8", "replace").splitlines())
    except Exception:  # no robots.txt, or it can't be read: nothing is ruled out
        robots.parse([])

    def one(u: str, limit: int) -> dict | None:
        if not robots.can_fetch(AGENT, u):
            notes.append(f"{u} asks not to be read by software, so it was left out")
            return None
        raw, final, why = None, u, ""
        try:
            raw, final = _get(u)
        except Exception as e:
            why = str(e)[:80]
        text = to_text(raw, limit) if raw else ""
        page = {"url": final, "read": "directly", "raw": raw or "", "md": "", "text": text, "facts": facts(raw) if raw else []}
        if raw:
            m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
            page["title"] = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
            page["description"] = description(raw)
        if len(text.split()) < MIN_WORDS and paid:
            md = paid(u)
            if md and len(md.split()) > len(text.split()):
                page.update(text=md[:limit], md=md, read="through treg's page reader")
        if not page["text"]:
            notes.append(f"{u} could not be read{': ' + why if why else ''}")
            return None
        return page

    home = one(url, 12000)
    if not home:
        return [], notes
    urls = [u for u in pick(_links(home["raw"], home["url"], urllib.parse.urlparse(home["url"]).netloc, home["md"]), home["url"], kind, n, product)]
    with ThreadPoolExecutor(4) as ex:
        pages = [home] + [p for p in ex.map(lambda u: one(u, 6000), urls) if p]
    out, seen = [], set()
    for p in pages:
        p.pop("raw"), p.pop("md")
        if p["text"][:600] not in seen:
            seen.add(p["text"][:600])
            p["words"] = len(p["text"].split())
            out.append(p)
    return out, notes
