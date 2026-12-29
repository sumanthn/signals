"""Shared core for every finder: the treg client (cache, budget, ledger),
suppression, dates, saved runs, the common row shape and CSV export.

Each specialist (leads.py, jobseekers.py, influencers.py) returns rows in one
shape, so the command line, the web page and the exports treat them alike:

  id, name, url, platform, handle, subtitle (headline or bio), title, company,
  company_url, company_domain, location, followers, engagement_rate,
  signals [{kind, label, date, source, strength}], why (one line),
  match, why_not, score, email, email_source

Stdlib only; needs the `treg` CLI signed in.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
RUNS = OUT / "runs"
CACHE_DAYS = 30

# Failures on the way to treg, or a provider busy for a moment: worth asking again.
TRANSIENT = re.compile(r"(?i)could not reach|timed out|unexpected EOF|connection (?:reset|refused)|share_busy|upstream_busy|"
                       r"provider_rate_limited|team_backpressure|org_concurrency_limit|idempotency_in_progress|\b(?:502|503|504)\b")

# Rough worst-case price of each step, in USD, used to stay inside the budget.
EST = {
    "profile": 0.0064, "profile_routed": 0.01, "search": 0.004, "reverse_email": 0.05,
    "company": 0.03, "email": 0.05, "serp": 0.005,
    "geo": 0.0, "search_quick": 0.004, "search_detailed": 0.10, "verify": 0.0025,
    "posts": 0.004, "comments": 0.004, "jobs": 0.001, "funding": 0.2, "creators": 0.35,
    "creator_places": 0.0, "x_users": 0.001, "yt_channels": 0.002,
}


# ---------------------------------------------------------------- text helpers
def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def slug_of(url: str) -> str | None:
    m = re.search(r"linkedin\.com/in/([^/?#]+)", url or "")
    if not m:
        return None
    h = m.group(1).strip()
    return h if h.startswith(("ACwAA", "ACoAA")) else h.lower()  # internal ids are case-sensitive


def host_of(url: str) -> str:
    h = urlparse(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def company_key(url: str | None, name: str | None = None) -> str | None:
    """linkedin.com/company/<x>/life -> x; otherwise the normalised name."""
    m = re.search(r"linkedin\.com/company/([^/?#]+)", url or "")
    if m:
        return m.group(1).lower()
    n = norm(name)
    n = re.sub(r"\b(inc|llc|ltd|limited|pvt|private|corp|corporation|co|gmbh|plc|pty|the)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip() or None


def row_key(url: str | None, name: str | None = None) -> str:
    if url and "linkedin.com/in/" in url:
        return "li:" + (slug_of(url) or url).lower()
    if url:
        u = urlparse(url)
        return (host_of(url) + u.path.rstrip("/")).lower()
    return "name:" + norm(name)


def clean_url(url: str | None) -> str | None:
    return url.split("?", 1)[0].rstrip("/") if url else url


# ---------------------------------------------------------------- dates
def today() -> dt.date:
    return dt.date.today()


def as_date(v) -> dt.date | None:
    """ISO text, a millisecond timestamp, or a date."""
    if v is None or v == "":
        return None
    if isinstance(v, dt.date):
        return v
    if isinstance(v, (int, float)):
        try:
            return dt.datetime.fromtimestamp(v / 1000 if v > 1e11 else v, dt.timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v))
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def age_days(v) -> int | None:
    d = as_date(v)
    return (today() - d).days if d else None


def nice_date(v) -> str:
    d = as_date(v)
    return f"{d.day} {d.strftime('%b %Y')}" if d else ""


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def fmt_count(n) -> str:
    if n is None:
        return ""
    n = float(n)
    for div, suf in ((1e6, "M"), (1e3, "k")):
        if n >= div:
            v = n / div
            return (f"{v:.1f}".rstrip("0").rstrip(".")) + suf
    return str(int(n))


def parse_count(text: str) -> int | None:
    """'10.9K subscribers' -> 10900."""
    m = re.search(r"(?i)([\d.,]+)\s*([kmb])?", text or "")
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return int(v * {"k": 1e3, "m": 1e6, "b": 1e9}.get((m.group(2) or "").lower(), 1))


# ---------------------------------------------------------------- treg client
def without(d, keys):
    """The same answer with some fields left out, however deep they are."""
    if isinstance(d, dict):
        return {k: without(v, keys) for k, v in d.items() if k not in keys}
    return [without(x, keys) for x in d] if isinstance(d, list) else d


class Treg:
    """Calls treg tools through the CLI. Answers are cached for 30 days, every call
    lands in the ledger, and no call starts that could take spending past the budget,
    including calls running at the same time."""

    def __init__(self, budget: float, cache_dir: Path, fresh: bool, dry_run: bool):
        self.bin = shutil.which("treg")
        if not self.bin and not dry_run:
            sys.exit("the treg CLI is not on PATH. Install it from https://treg.to and run `treg login`.")
        self.budget, self.spent, self.reserved, self.ledger = budget, 0.0, 0.0, []
        self.dearest = {}  # the most each tool has charged in this run: prices change, and one we think is free may not be
        self.cache_dir, self.fresh, self.dry_run = cache_dir, fresh, dry_run
        self.lock = threading.Lock()
        cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def left(self) -> float:
        return max(0.0, self.budget - self.spent - self.reserved)

    def can(self, step: str, n: int = 1) -> bool:
        return self.dry_run or self.left >= EST.get(step, 0.01) * n

    def cached(self, tool: str, body=None, query=None, headers=None) -> bool:
        if self.fresh:
            return False
        key = hashlib.sha1(json.dumps([tool, body, query, headers], sort_keys=True).encode()).hexdigest()
        p = self.cache_dir / f"{key}.json"
        return p.exists() and dt.datetime.now().timestamp() - p.stat().st_mtime < CACHE_DAYS * 86400

    def call(self, step: str, tool: str, body=None, query=None, headers=None, est: float | None = None, drop=(), tries: int = 3, limit: int = 180):
        """Return the parsed answer, or None when skipped, missed or failed. Fields named in `drop` are neither returned nor saved.
        It tries up to `tries` times and waits up to `limit` seconds each time."""
        est = EST.get(step, 0.01) if est is None else est
        key = hashlib.sha1(json.dumps([tool, body, query, headers], sort_keys=True).encode()).hexdigest()
        cpath = self.cache_dir / f"{key}.json"
        if cpath.exists() and not self.fresh:
            age = dt.datetime.now().timestamp() - cpath.stat().st_mtime
            if age < CACHE_DAYS * 86400:
                try:
                    data = json.loads(cpath.read_text())
                    with self.lock:
                        self.ledger.append({"step": step, "tool": tool, "usd": 0.0, "note": "cache"})
                    return without(data, drop) if drop else data
                except json.JSONDecodeError:
                    pass
        with self.lock:
            est = max(est, self.dearest.get(tool, 0.0))
            if self.dry_run:
                self.ledger.append({"step": step, "tool": tool, "usd": 0.0, "note": f"planned, up to ${est:.3f}"})
                return None
            if self.spent + self.reserved + est > self.budget + 1e-9:
                self.ledger.append({"step": step, "tool": tool, "usd": 0.0, "note": "skipped: budget"})
                return None
            self.reserved += est
        cmd = [self.bin, "call", tool]
        for k, v in (query or {}).items():
            cmd += ["--query", f"{k}={v}"]
        hdrs = dict(headers or {})
        if tool.startswith("treg."):
            hdrs.setdefault("X-Treg-Route-Max-Cost", f"{est:.4f}")
        # one key for this call and its retries: treg answers a repeat from its store and charges nothing
        hdrs["Idempotency-Key"] = f"{key[:20]}-{uuid.uuid4().hex[:12]}"
        for k, v in hdrs.items():
            cmd += ["--header", f"{k}: {v}"]
        if body is not None:
            cmd += ["--method", "POST", "--data", json.dumps(body)]
        p, most = None, tries
        for tries in range(1, most + 1):
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=limit)
            except subprocess.TimeoutExpired:
                p = None
            if p is not None and (p.returncode == 0 or not TRANSIENT.search(p.stderr or "")):
                break
            if tries < most:
                time.sleep(2 * tries * tries)
        if p is None:
            with self.lock:
                self.reserved -= est
                self.ledger.append({"step": step, "tool": tool, "usd": 0.0, "note": f"timeout after {tries} tries"})
            return None
        m = re.search(r"charged \$([0-9.]+)", p.stderr)
        usd = float(m.group(1)) if m else 0.0
        try:
            data = json.loads(p.stdout)
        except json.JSONDecodeError:
            data = None
        tr = data.get("_treg", {}) if isinstance(data, dict) else {}
        note = tr.get("outcome") or ("error: " + p.stderr.strip().splitlines()[0][:120] if p.returncode and p.stderr.strip() else "ok")
        if tries > 1:
            note += f" (try {tries})"
        with self.lock:
            self.reserved -= est
            self.spent += usd
            self.dearest[tool] = max(usd, self.dearest.get(tool, 0.0))
            self.ledger.append({"step": step, "tool": tr.get("served_by") or tool, "usd": round(usd, 6), "note": note})
        if p.returncode != 0 or data is None:
            return None
        data = without(data, drop) if drop else data
        cpath.write_text(json.dumps(data))
        return data

    def cost(self) -> dict:
        return {"usd": round(self.spent, 5), "paid_calls": sum(1 for x in self.ledger if x["usd"] > 0),
                "cached": sum(1 for x in self.ledger if x["note"] == "cache"),
                "skipped": sum(1 for x in self.ledger if x["note"] == "skipped: budget"), "calls": self.ledger}


# ---------------------------------------------------------------- suppression
def load_suppression(path: Path | None = None) -> set[str]:
    path = path or HERE / "suppress.txt"
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip().lower()
        if line:
            out.add(slug_of(line) or line.lstrip("@"))
    return out


def suppressed(sup: set[str], *vals) -> str | None:
    for v in vals:
        if not v:
            continue
        v = v.lower().strip()
        cands = {v, norm(v), slug_of(v) or "", v.lstrip("@")}
        if "@" in v:
            cands.add(v.split("@", 1)[1])
        if "://" in v:
            cands.add(host_of(v))
            cands.add(urlparse(v).path.strip("/").split("/")[-1])
        hit = cands & sup
        if hit:
            return next(iter(hit))
    return None


# ---------------------------------------------------------------- rows
ROW = {"id": None, "name": None, "url": None, "platform": "linkedin", "handle": None, "subtitle": None,
       "title": None, "company": None, "company_url": None, "company_domain": None, "location": None,
       "followers": None, "engagement_rate": None, "signals": [], "why": "", "match": True, "why_not": "",
       "score": 0, "email": None, "email_source": None}


def new_row(**kw) -> dict:
    r = {k: (list(v) if isinstance(v, list) else v) for k, v in ROW.items()}
    r.update(kw)
    r["id"] = r.get("id") or row_key(r.get("url"), r.get("name"))
    return r


STRENGTH = {"high": 3, "medium": 2, "low": 1}


def add_signal(r: dict, kind: str, label: str, date=None, source: str | None = None, strength: str = "medium",
               level: str = "person") -> None:
    """level is 'person' (they did it) or 'account' (their company did)."""
    d = as_date(date)
    for s in r["signals"]:
        if s["kind"] == kind and s["label"] == label:
            return
    r["signals"].append({"kind": kind, "label": label, "date": d.isoformat() if d else None, "source": source,
                         "strength": strength, "level": level})


def why_line(r: dict, n: int = 3) -> str:
    """The strongest, freshest reasons, one per kind: 'Posted about X, 8 Dec (and 1 more)'."""
    sigs = sorted(r["signals"], key=lambda s: (-STRENGTH.get(s["strength"], 0), age_days(s["date"]) if s["date"] else 9999))
    out, seen = [], {}
    for s in sigs:
        seen[s["kind"]] = seen.get(s["kind"], 0) + 1
    shown = set()
    for s in sigs:
        if s["kind"] in shown:
            continue
        shown.add(s["kind"])
        more = seen[s["kind"]] - 1
        out.append(s["label"] + (f" (and {more} more)" if more else ""))
    return " · ".join(out[:n])


def freshest(r: dict) -> int | None:
    ages = [age_days(s["date"]) for s in r["signals"] if s.get("date")]
    return min(ages) if ages else None


def finish(rows: list[dict]) -> list[dict]:
    """Fill why, sort matches first by score, number the ranks."""
    for r in rows:
        r["why"] = why_line(r)
        r["match"] = not r.get("why_not")
    rows.sort(key=lambda r: (not r["match"], -(r.get("score") or 0), r.get("name") or ""))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


# ---------------------------------------------------------------- places
ALIASES = {"bangalore": ["bengaluru"], "bengaluru": ["bangalore"], "bombay": ["mumbai"], "mumbai": ["bombay"],
           "gurgaon": ["gurugram"], "gurugram": ["gurgaon"], "nyc": ["new york"], "new york city": ["new york"],
           "sf": ["san francisco"], "bay area": ["san francisco", "san jose", "oakland"], "uk": ["united kingdom", "england"],
           "united kingdom": ["england", "scotland", "wales", "uk"], "usa": ["united states"], "us": ["united states"],
           "uae": ["united arab emirates", "dubai", "abu dhabi"], "madras": ["chennai"], "calcutta": ["kolkata"]}
PLACE_NOISE = re.compile(r"(?i)\b(greater|area|metropolitan|metro|region|city of|county)\b")


def place_terms(names: list[str], geo_titles: list[str] = ()) -> list[str]:
    terms = set()
    for n in list(names) + list(geo_titles):
        base = norm(PLACE_NOISE.sub(" ", n.split(",")[0]))
        if base:
            terms.add(base)
            terms.update(ALIASES.get(base, []))
    return sorted(terms)


def in_place(text: str | None, terms: list[str]) -> bool | None:
    """True when the text names the place, None when there is no text to judge."""
    if not text or re.search(r"(?i)https?://|www\.|\.(?:com|io|in|co|org|net)\b|/", text):
        return None
    t = " " + norm(text) + " "
    return any(f" {x} " in t for x in terms)


# ---------------------------------------------------------------- profiles
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def profile_query(r: dict) -> dict | None:
    slug = slug_of(r.get("public_url") or r.get("url") or r.get("linkedin_url") or "")
    if not slug:
        return None
    return {("profileId" if slug.startswith(("ACwAA", "ACoAA")) else "publicIdentifier"): slug}


def split_cached(t: "Treg", rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Profiles already read in the last 30 days cost nothing to read again."""
    hit, rest = [], []
    for r in rows:
        q = profile_query(r)
        (hit if q and t.cached("harvestapi.linkedin.user.profile", query=q) else rest).append(r)
    return hit, rest


def wilson(k: int, n: int, z: float = 1.28) -> tuple[float, float]:
    """An 80% range for a share seen as k of n."""
    if not n:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - m) / d), min(1.0, (c + m) / d)


def read_profiles(t: "Treg", rows: list[dict], workers: int = 4) -> None:
    """Read LinkedIn profiles (about US$0.006 each): place, current title and company,
    months in the role, the public URL. Rows found through LinkedIn's own filters
    keep the title and company those gave; the profile's go in profile_title and
    profile_company."""
    from concurrent.futures import ThreadPoolExecutor

    def one(r):
        q = profile_query(r)
        if not q:
            return
        d = t.call("verify", "harvestapi.linkedin.user.profile", query=q)
        el = (d or {}).get("element") or {}
        if not el:
            return
        loc = el.get("location") or {}
        r["location"] = (loc.get("linkedinText") if isinstance(loc, dict) else loc) or r.get("location")
        cur = next(iter(el.get("experience") or []), {}) or {}
        r["profile_title"], r["profile_company"] = cur.get("position"), cur.get("companyName")
        if not r.get("from_filters"):
            r["title"] = cur.get("position") or r.get("title")
            r["company"] = cur.get("companyName") or r.get("company")
            r["company_url"] = clean_url(cur.get("companyLinkedinUrl")) or r.get("company_url")
            sd = cur.get("startDate") or {}
            if isinstance(sd.get("year"), int):
                t0 = today()
                r["months_in_role"] = max(0, (t0.year - sd["year"]) * 12 + t0.month - MONTHS.get(str(sd.get("month") or "jan")[:3].lower(), 1))
        if el.get("linkedinUrl"):
            r["public_url"] = clean_url(el["linkedinUrl"])
        r["followers"] = r.get("followers") or el.get("followerCount") or el.get("followers")
        r["checked"] = True
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, rows))


# ---------------------------------------------------------------- saved runs
RUN_RX = re.compile(r"^(leads|jobseekers|influencers|market|product|field)-[a-z0-9-]+-\d{8}-\d{6}\.json$")


def save_run(res: dict, file: str | None = None) -> str:
    RUNS.mkdir(parents=True, exist_ok=True)
    if file and RUN_RX.match(file) and (RUNS / file).exists():
        (RUNS / file).write_text(json.dumps(res, indent=1, ensure_ascii=False))
        return file
    stem = re.sub(r"[^a-z0-9]+", "-", norm(res.get("text") or "run"))[:60].strip("-") or "run"
    name = f"{res['specialist']}-{stem}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    (RUNS / name).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return name


def load_run(file: str) -> dict | None:
    if not RUN_RX.match(file or "") or not (RUNS / file).exists():
        return None
    return json.loads((RUNS / file).read_text())


def list_runs(specialist: str | None = None, limit: int = 100) -> list[dict]:
    out = []
    if not RUNS.exists():
        return out
    for f in sorted(RUNS.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        if not RUN_RX.match(f.name) or (specialist and not f.name.startswith(specialist + "-")):
            continue
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"file": f.name, "specialist": d.get("specialist"), "text": d.get("text"),
                    "rows": len(d.get("rows") or []), "matches": sum(1 for r in d.get("rows") or [] if r.get("match")),
                    "generated_at": d.get("generated_at"), "usd": (d.get("cost") or {}).get("usd")})
        if len(out) >= limit:
            break
    return out


def merge_cost(a: dict, t: Treg) -> dict:
    c = dict(a or {})
    c["usd"] = round((c.get("usd") or 0) + t.spent, 5)
    c["paid_calls"] = (c.get("paid_calls") or 0) + sum(1 for x in t.ledger if x["usd"] > 0)
    c["calls"] = (c.get("calls") or []) + t.ledger
    return c


# ---------------------------------------------------------------- export
BASE_COLS = ["rank", "match", "score", "why", "why_not", "name", "title", "company", "location", "platform",
             "handle", "followers", "engagement_rate", "subtitle", "url", "company_url", "company_domain", "email",
             "email_source", "signals", "signal_dates", "sources"]


def csv_safe(v):
    if isinstance(v, str) and v and v[0] in "=+-@":  # a cell starting with these runs as a spreadsheet formula
        return "'" + v
    return v


def export_rows(rows: list[dict], path, extra: list[str] = ()) -> int:
    cols = BASE_COLS + [c for c in extra if c not in BASE_COLS]
    out = []
    for i, r in enumerate(rows, 1):
        sig = r.get("signals") or []
        row = {c: r.get(c) for c in cols}
        row.update({"rank": r.get("rank") or i, "match": "yes" if r.get("match") else "no",
                    "engagement_rate": f"{r['engagement_rate'] * 100:.2f}%" if isinstance(r.get("engagement_rate"), (int, float)) else "",
                    "signals": " | ".join(s["label"] for s in sig),
                    "signal_dates": " | ".join(s.get("date") or "" for s in sig),
                    "sources": " | ".join(s.get("source") or "" for s in sig if s.get("source"))})
        for c in cols:
            v = row.get(c)
            if isinstance(v, (list, dict)):
                v = json.dumps(v, ensure_ascii=False)
            if isinstance(v, bool):
                v = "yes" if v else ""
            row[c] = csv_safe("" if v is None else v)
        out.append(row)
    if hasattr(path, "write"):
        w = csv.DictWriter(path, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    else:
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(out)
    return len(out)


def log_scale(n, lo=1e3, hi=1e6, pts=20) -> float:
    if not n or n <= 0:
        return 0.0
    return max(0.0, min(pts, pts * (math.log10(n) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))))
