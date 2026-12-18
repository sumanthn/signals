#!/usr/bin/env python3
"""A small local web interface for the people finder.

  python3 app.py            # opens http://127.0.0.1:8787
  python3 app.py --port 9000 --no-open

It listens on 127.0.0.1 only and refuses requests from other sites, because
results hold personal data and every lookup spends treg credit.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import shutil
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import core
import find as finders
import people_finder as pf
import prospect as ps

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
UI = HERE / "ui" / "index.html"
EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
FILE_RX = re.compile(r"^[a-z0-9-]+-\d{4}-\d{2}-\d{2}\.json$")
SEARCH_RX = re.compile(r"^[a-z0-9-]+-\d{8}-\d{6}\.json$")
SEARCHES = OUT / "searches"
OPTIONS = {"seniority": ps.SENIORITY, "functions": ps.FUNCTIONS, "headcount": ps.HEADCOUNT,
           "experience": ps.EXPERIENCE, "signals": ps.SIGNALS, "max_count": ps.MAX_COUNT}
_balance = {"at": 0.0, "value": None}


def balance() -> str | None:
    if time.time() - _balance["at"] < 60:
        return _balance["value"]
    exe = shutil.which("treg")
    val = None
    if exe:
        try:
            p = subprocess.run([exe], capture_output=True, text=True, timeout=20)
            m = re.search(r"balance:\s*\$([0-9.]+)", p.stdout + p.stderr)
            val = m.group(1) if m else None
        except subprocess.TimeoutExpired:
            pass
    _balance.update(at=time.time(), value=val)
    return val


def history() -> list[dict]:
    rows = []
    for f in sorted(OUT.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:100]:
        if not FILE_RX.match(f.name):
            continue
        try:
            rec = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        p = rec.get("person") or {}
        val = lambda k: (p.get(k) or {}).get("value") if isinstance(p.get(k), dict) else None
        rows.append({"file": f.name, "name": val("full_name") or rec.get("query", {}).get("name"),
                     "role": ", ".join(x for x in [val("title"), val("company")] if x), "at": rec.get("generated_at")})
    return rows


def searches() -> list[dict]:
    rows = []
    for f in sorted(SEARCHES.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:100]:
        if not SEARCH_RX.match(f.name):
            continue
        try:
            rec = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        rows.append({"file": f.name, "text": (rec.get("filters") or {}).get("text") or "Search",
                     "n": len(rec.get("rows") or []), "at": rec.get("generated_at")})
    return rows


def run_search(body: dict) -> dict:
    text = (body.get("text") or "").strip()
    filters = body.get("filters") if isinstance(body.get("filters"), dict) else None
    if not text and not filters:
        return {"status": "error", "message": "Describe the people you want, for example: B2B marketing leaders in Texas."}
    if filters:
        filters = {k: v for k, v in filters.items() if not k.startswith("_")}
    page = max(1, int(body.get("page") or 1))
    res = ps.search(filters=filters, text=text or None, page=page, budget=min(float(body.get("budget") or 0.5), 2.0))
    if not res["rows"] and res["cost"]["usd"] == 0 and not res["total"]:
        res["message"] = "No one matched. Try fewer words, or a wider place."
    res["file"] = ps.save(res, body.get("file") if page > 1 else None)
    res.pop("plan", None)
    _balance["at"] = 0
    return res


def specialists() -> dict:
    return {"items": [{"name": m.NAME, "title": m.TITLE, "examples": m.EXAMPLES, "hint": m.HINT, "budget": m.BUDGET,
                       "follow_ups": [{"key": k, "label": v["label"], "each": v["each"]} for k, v in m.FOLLOW_UPS.items()]}
                      for m in finders.SPECIALISTS.values()]}


def run_specialist(body: dict) -> dict:
    mod = finders.SPECIALISTS.get(body.get("specialist"))
    text = (body.get("text") or "").strip()
    if not mod or not text:
        return {"status": "error", "message": "Say what you're looking for."}
    budget = max(0.02, min(float(body.get("budget") or mod.BUDGET), 2.0))
    res = mod.run(text, budget=budget)
    res["file"] = core.save_run(res)
    _balance["at"] = 0
    return res


def follow(body: dict) -> dict:
    rec = core.load_run(body.get("file") or "")
    if not rec:
        return {"status": "error", "message": "Run not found."}
    fu = finders.SPECIALISTS[rec["specialist"]].FOLLOW_UPS.get(body.get("action"))
    if not fu:
        return {"status": "error", "message": "That follow-up isn't available here."}
    n = max(1, min(int(body.get("n") or 20), 100))
    out = fu["run"](rec, n, None)
    rec["file"] = core.save_run(rec, body["file"])
    _balance["at"] = 0
    return {"status": "ok", "result": out, "run": rec}


def check(body: dict) -> dict:
    f = body.get("file") or ""
    if not SEARCH_RX.match(f) or not (SEARCHES / f).exists():
        return {"status": "error", "message": "Search not found."}
    n = max(1, min(int(body.get("n") or 20), 100))
    res = ps.check_experience(f, n, budget=min(0.0025 * n + 0.01, 0.3))
    _balance["at"] = 0
    return {"status": "ok", **res}


def find(body: dict) -> dict:
    q = (body.get("q") or "").strip()
    if not q:
        return {"status": "error", "message": "Type a name, a LinkedIn link or a work email."}
    opts = {"company": (body.get("company") or "").strip() or None,
            "location": (body.get("location") or "").strip() or None,
            "no_email": bool(body.get("no_email")),
            "budget": min(float(body.get("budget") or 0.15), 1.0)}
    if "linkedin.com/in/" in q:
        opts["linkedin"] = q
    elif EMAIL_RX.match(q):
        opts["email"] = q
    else:
        opts["name"] = q
    res = pf.lookup(**opts)
    if res.get("path"):
        res["file"] = Path(res["path"]).name
        res.pop("path")
    _balance["at"] = 0  # spent something: refresh on next ask
    return res


class Handler(BaseHTTPRequestHandler):
    server_version = "people-finder"

    def _allowed(self) -> bool:
        port = self.server.server_address[1]
        host_ok = self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")
        origin = self.headers.get("Origin")
        origin_ok = origin is None or origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
        return host_ok and origin_ok

    def _send(self, code: int, payload, ctype="application/json; charset=utf-8", filename=None):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):  # keep names and emails out of the terminal log
        pass

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self._send(200, UI.read_bytes(), "text/html; charset=utf-8")
        if u.path == "/api/history":
            return self._send(200, {"items": history(), "balance": balance()})
        if u.path == "/api/options":
            return self._send(200, OPTIONS)
        if u.path == "/api/searches":
            return self._send(200, {"items": searches()})
        if u.path == "/api/export":
            f = (parse_qs(u.query).get("f") or [""])[0]
            if not SEARCH_RX.match(f) or not (SEARCHES / f).exists():
                return self._send(404, {"error": "not found"})
            buf = io.StringIO()
            ps.export_csv(json.loads((SEARCHES / f).read_text())["rows"], buf)
            return self._send(200, ("\ufeff" + buf.getvalue()).encode(), "text/csv; charset=utf-8", f.replace(".json", ".csv"))
        if u.path == "/api/specialists":
            return self._send(200, specialists())
        if u.path == "/api/runs":
            s = (parse_qs(u.query).get("s") or [None])[0]
            return self._send(200, {"items": core.list_runs(s if s in finders.SPECIALISTS else None)})
        if u.path == "/api/run":
            f = (parse_qs(u.query).get("f") or [""])[0]
            rec = core.load_run(f)
            if not rec:
                return self._send(404, {"error": "not found"})
            rec["file"] = f
            return self._send(200, rec)
        if u.path == "/api/run/export":
            f = (parse_qs(u.query).get("f") or [""])[0]
            rec = core.load_run(f)
            if not rec:
                return self._send(404, {"error": "not found"})
            buf = io.StringIO()
            part = (parse_qs(u.query).get("part") or [""])[0]
            if part in finders.PARTS and isinstance(rec.get(part), list):
                finders.write_table(rec[part], finders.PARTS[part], buf)
                return self._send(200, ("\ufeff" + buf.getvalue()).encode(), "text/csv; charset=utf-8",
                                  f.replace(".json", f"-{part}.csv"))
            core.export_rows(rec["rows"], buf, finders.SPECIALISTS[rec["specialist"]].EXPORT_EXTRA)
            return self._send(200, ("\ufeff" + buf.getvalue()).encode(), "text/csv; charset=utf-8", f.replace(".json", ".csv"))
        if u.path == "/api/search":
            f = (parse_qs(u.query).get("f") or [""])[0]
            path = SEARCHES / f
            if not SEARCH_RX.match(f) or not path.exists():
                return self._send(404, {"error": "not found"})
            rec = json.loads(path.read_text())
            rec["file"] = f
            return self._send(200, rec)
        if u.path == "/api/record":
            f = (parse_qs(u.query).get("f") or [""])[0]
            path = OUT / f
            if not FILE_RX.match(f) or not path.exists():
                return self._send(404, {"error": "not found"})
            return self._send(200, path.read_bytes())
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        route = {"/api/find": find, "/api/search": run_search, "/api/check": check, "/api/run": run_specialist,
                 "/api/follow": follow}.get(urlparse(self.path).path)
        if not route:
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 10000)) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"status": "error", "message": "Bad request."})
        try:
            return self._send(200, route(body))
        except Exception as e:  # surface the reason in the page, not a stack trace
            return self._send(200, {"status": "error", "message": f"Lookup failed: {e}"})


def main():
    ap = argparse.ArgumentParser(description="Local web interface for the people finder.")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--no-open", action="store_true", help="don't open a browser tab")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"People finder running at {url}  (Ctrl+C to stop)")
    if not a.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
