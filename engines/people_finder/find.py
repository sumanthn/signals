#!/usr/bin/env python3
"""Run a specialist finder from a sentence.

  find.py leads       "heads of marketing at B2B SaaS companies in Texas that are hiring"
  find.py jobseekers  "marketing people in Bangalore looking for jobs, max 3 years experience"
  find.py influencers "fitness creators in Sydney on Instagram with 10k-100k followers"

  --parse-only   show how the sentence was read; spends nothing
  --dry-run      list the calls it would make; spends nothing
  --budget 0.5   USD ceiling for the run (default 0.50)
  --count 25     how many matches to aim for
  --csv FILE     also write the rows to a CSV
  --json         print the whole result as JSON (for agents)

Follow-ups on a saved run (out/runs/<file>):

  find.py follow jobseekers-....json check --n 20     read 20 more profiles
  find.py follow leads-....json emails --n 10         work emails for the top 10

Every run is saved under out/runs/ (git-ignored: it holds personal data).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys

import core
import influencers
import jobseekers
import leads
import market
import product
import field

SPECIALISTS = {m.NAME: m for m in (field, leads, market, product, jobseekers, influencers)}


PARTS = {"providers": ["name", "domain", "closeness", "type", "offer", "size", "serves", "sources", "linkedin_url"],
         "segments": ["name", "use", "companies", "leads", "industries", "titles", "providers"],
         "accounts": ["segment", "band", "size", "name", "domain", "fit", "reason", "uses", "uses_src", "industry", "hq",
                      "linkedin_url"]}


def write_table(items: list[dict], cols: list[str], fh) -> None:
    def cell(v):
        if isinstance(v, dict):
            return ", ".join(f"{k} {x}" for k, x in v.items())
        if isinstance(v, (list, tuple)):
            return ", ".join(str(x) for x in v)
        return v
    w = csv.writer(fh)
    w.writerow(cols)
    for it in items:
        w.writerow([core.csv_safe(cell(it.get(c))) for c in cols])


def export_table(items: list[dict], cols: list[str], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        write_table(items, cols, fh)
    print(f"Saved {len(items)} rows to {path}")


def export_accounts(accts: list[dict], path: str) -> None:
    cols = ["name", "domain", "linkedin_url", "kind", "fit", "reason", "uses", "evidence", "evidence_source", "sources",
            "size", "industry", "hq", "people", "open_roles"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for a in accts:
            u = a.get("uses") or []
            row = dict(a, uses=", ".join(sorted({x["competitor"] for x in u})), evidence="; ".join(x["evidence"] for x in u),
                       evidence_source=" ".join(x.get("source") or "" for x in u).strip(), sources=", ".join(a.get("sources") or []))
            w.writerow([core.csv_safe(row.get(c)) for c in cols])
    print(f"Saved {len(accts)} companies to {path}")


def show(res: dict, n: int) -> None:
    for k, v in res["reading"]:
        print(f"{k:>16}: {v}")
    for x in res["notes"]:
        print(f"  note: {x}")
    if res["status"] == "planned":
        print("\nPlanned calls:")
        for c in res["cost"]["calls"]:
            print(f"  {c['step']:<16} {c['tool']:<44} {c['note']}")
        return
    if res.get("providers"):
        print(f"\nProviders ({len(res['providers'])}):")
        for p in res["providers"][:40]:
            print(f"  {p['name']:<28} {p.get('closeness') or '':<9} {p.get('type') or '':<31} {p.get('size') or '?':>10}  {p.get('offer') or ''}"[:160])
    if res.get("segments"):
        print("\nSegments:                         small   mid  large  leads")
        for sg in res["segments"]:
            c = sg["companies"]
            print(f"  {sg['name'][:32]:<32} {c['small']:>5} {c['mid']:>5} {c['large']:>6} {sg['leads']:>6}")
    st = res.get("stats") or {}
    line = f"\n{st.get('found', len(res['rows']))} found, {st.get('matches', 0)} match"
    if st.get("estimated_real") is not None:
        line += f" (about {st['estimated_real']} real, from a self-check of {st['audit']['sampled']})"
    print(line + ".\n")
    for r in res["rows"][:n]:
        where = " · ".join(x for x in [r.get("location"), r.get("platform") if r.get("platform") != "linkedin" else None] if x)
        role = r.get("subtitle") or " at ".join(x for x in [r.get("title"), r.get("company")] if x)
        print(f"{r['rank']:>3}. {'✓' if r['match'] else '·'} {r.get('name') or r.get('handle')}  [{r.get('score', 0)}]  {where}")
        if role:
            print(f"      {role[:110]}")
        if r.get("why"):
            print(f"      why: {r['why']}")
        if r.get("why_not"):
            print(f"      not a match: {r['why_not']}")
        if r.get("email"):
            print(f"      email: {r['email']} ({r.get('email_source')})")
        print(f"      {r['url']}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["follow"]:
        ap = argparse.ArgumentParser(prog="find.py follow")
        ap.add_argument("file")
        ap.add_argument("action")
        ap.add_argument("--n", type=int, default=20)
        ap.add_argument("--budget", type=float)
        a = ap.parse_args(argv[1:])
        rec = core.load_run(a.file)
        if not rec:
            sys.exit(f"no saved run named {a.file} in {core.RUNS}")
        mod = SPECIALISTS[rec["specialist"]]
        fu = mod.FOLLOW_UPS.get(a.action)
        if not fu:
            sys.exit(f"{rec['specialist']} has no follow-up '{a.action}'; it has: {', '.join(mod.FOLLOW_UPS) or 'none'}")
        out = fu["run"](rec, a.n, a.budget)
        core.save_run(rec, a.file)
        print(json.dumps(out))
        return 0

    ap = argparse.ArgumentParser(description="Find leads, job seekers or influencers from a sentence.")
    ap.add_argument("specialist", choices=sorted(SPECIALISTS))
    ap.add_argument("text")
    ap.add_argument("--count", type=int)
    ap.add_argument("--budget", type=float, default=0.5)
    ap.add_argument("--csv")
    ap.add_argument("--show", type=int, default=30)
    ap.add_argument("--parse-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="ignore the 30-day cache")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--emails", type=int, default=0, help="leads only: work emails for the top N (up to US$0.05 each)")
    ap.add_argument("--audit", type=int, help="profiles to read in the self-check (jobseekers 10, leads 5)")
    a = ap.parse_args(argv)
    mod = SPECIALISTS[a.specialist]
    if a.parse_only:
        f = mod.parse(a.text)
        if a.count:
            f["count"] = a.count
        if a.json:
            print(json.dumps(f, indent=1, ensure_ascii=False))
        else:
            for k, v in mod.reading(f):
                print(f"{k:>16}: {v}")
        return 0
    kw = {"budget": a.budget, "count": a.count, "fresh": a.fresh, "dry_run": a.dry_run}
    if a.specialist == "leads":
        kw["emails"] = a.emails
    if a.audit is not None and a.specialist in ("leads", "jobseekers"):
        kw["audit_n"] = a.audit
    res = mod.run(a.text, **kw)
    if not a.dry_run:
        res["file"] = core.save_run(res)
        if a.csv:
            core.export_rows(res["rows"], a.csv, mod.EXPORT_EXTRA)
            if res.get("specialist") == "market":
                for part, cols in PARTS.items():
                    export_table(res.get(part) or [], cols, re.sub(r"(\.csv)?$", f"-{part}.csv", a.csv, count=1))
            elif res.get("accounts"):
                export_accounts(res["accounts"], re.sub(r"(\.csv)?$", "-companies.csv", a.csv, count=1))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, default=str))
    else:
        show(res, a.show)
        c = res["cost"]
        print(f"\nCost US${c['usd']:.4f} over {c['paid_calls']} paid calls ({c['cached']} from cache)."
              + (f" Saved out/runs/{res['file']}" if res.get("file") else ""), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
