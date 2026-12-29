"""Checks for everything in stage 2 that doesn't need the web or Claude. Run: python3 -m unittest -q"""
import contextlib
import io
import json
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from collections import Counter
from pathlib import Path

import icp  # first: it puts the other engines on the path
import choose
import companies
import foundation as F
import market as M
import people



def no_web(*a, **k):
    raise AssertionError("a check here must never use the web")


companies.reader.read, companies.SITES = no_web, Path(tempfile.mkdtemp())
URL = "https://seller.com/restaurants"
QUOTE = {"quote": "restaurant chains opening ten or more sites a year", "url": URL}


def company(name, **kw):
    size = lambda listed, checked, fit, buying=0: {"listed": listed, "checked": checked, "fit": fit, "buying": buying, "likely": round(listed * fit / checked) if checked >= 5 else None}
    k = {"name": name, "use": f"{name} choose where to open.", "industries": ["Restaurants"], "titles": ["Head of Real Estate"], "sellers": ["A", "B", "C"], "named": [{"name": n, "seller": "A", "page": URL} for n in "wxyz"],
         "yours": [], "sizes": {"small": size(5000, 10, 2), "mid": size(600, 10, 8, 3), "large": size(90, 10, 9, 5)}, "does": 3, "does_why": "it scores sites", "edge": 1, "edge_why": "it starts free", "weight": 4}
    k.update(kw)
    k["likely"] = sum(x["likely"] or 0 for x in k["sizes"].values())
    return k


def person(name, n, **kw):
    return {"name": name, "use": "They want less sugar.", "tell": "they mention sugar", "words": ["low sugar soda"], "n": n, "own": 0, "again": 2, "stars": 4.5, "places": [["r/Soda", 12]], "before": ["diet coke"],
            "searches": 6000, "searched_as": "low sugar soda", "weight": n, "does": 3, "does_why": "it has 2g of sugar", "edge": 1, "edge_why": "less sugar", **kw}


def profile(side="companies"):
    fact = lambda t, **kw: {"text": t, "status": "site", "quotes": [QUOTE], **kw}
    return {"one_line": "Restaurant chains that are opening new sites.", "sizes": ["mid"] if side == "companies" else [], "sizes_why": "Most named customers are this size." if side == "companies" else "",
            "must": [fact("Runs 20 or more sites", see="their website"), {"text": "Leases its sites", "status": "guess", "see": "news"}], "signs": [fact("A new head of real estate starts", look="job ads")],
            "avoid": [fact("Single-site cafes", why="They rarely move"), {"text": "Franchise owners", "status": "guess", "why": "Head office decides"}],
            "people": [{"part": icp.PARTS[side][0], "titles": ["Real Estate Analyst"], "wants": "Quicker answers", "status": "guess"}], "today": [fact("Spreadsheets")], "worries": [fact("Price")], "meet": [fact("ICSC")],
            "private": False,
            "test": {"tried": 16, "yes": 4, "no": 9, "unsure": 3, "real": 8, "real_yes": 7, "real_no": 1, "shut_out_by": "Leases its sites", "unsettled_by": "Runs 20 or more sites", "examples": ["Acme Burgers"], "like": ["wxyz.com"], "reached": 9, "asked": 10} if side == "companies"
            else {"tried": 60, "yes": 14, "none": 9, "seen": 140, "seen_yes": 36}}


def state(side="companies", stage="live with customers", **base):
    kinds = [company("Restaurants"), company("Retail", yours=["Shoe Co", "Hat Co"]), company("Hospitals", does=0)] if side == "companies" else [person("Cutting down on soda", 40), person("Gut health", 30), person("Gift buyers", 5, does=0)]
    s = {"key": "acme/tea", "base": {"key": "acme/tea", "product": "Acme", "client": "Acme", "side": side, "both": False, "types": ["software"], "stage": stage, "signed": True, "country": "us", "market": "site software", "host": "acme.com", **base},
         "kinds": kinds, "answers": {}, "log": [], "signed": None, "notes": [], "cost": {"treg_usd": 0}, "counts": {"read": 4, "in_all": 12, "country": "United States", "site_read": True, "heard": 150, "own_heard": 0, "scale": 1.0}}
    icp.mark(s["base"], kinds, s["counts"])
    s["profiles"] = {k["name"]: profile(side) for k in kinds}
    return s


class Choosing(unittest.TestCase):
    def test_a_customer_you_have_counts_double(self):
        kinds = state()["kinds"]
        self.assertEqual([k["name"] for k in kinds], ["Retail", "Restaurants", "Hospitals"])
        self.assertTrue(choose.why(kinds[0]).startswith("2 of the 2 customers on your site: Shoe Co, Hat Co. "))
        self.assertEqual([choose.plain(x) for x in ("A 150-store pizza franchisee", "The Gap", "Ace Hardware")], ["a 150-store pizza franchisee", "The Gap", "Ace Hardware"])
        self.assertEqual([choose.sold(n, 14) for n in (8, 2, 0)] + [choose.sold(1, 1)], [2, 1, 0, 1])  # two retailers among 14 customers aren't your main trade
        self.assertEqual([choose.sold(2, 4), choose.sold(3, 4), choose.sold(2, 3), choose.sold(3, 14)], [1, 2, 2, 1])  # two of four could be chance

    def test_the_wrong_job_rules_them_out(self):
        k = state()["kinds"][-1]
        self.assertTrue(k["out"] and k["name"] == "Hospitals")
        some = company("Real estate", does=1)  # covering a small part of the job isn't the same as not being able to do it
        self.assertEqual(choose.company_marks(some, 4, "", True)["job"][0], 1)

    def test_a_close_call_is_said_out_loud(self):
        a, b, c = state()["kinds"]
        a["score"], b["score"], c["score"] = 12, 10, 12
        self.assertEqual(choose.close(a, [a, b, c]), ["Restaurants"])  # one that's been ruled out can't be close

    def test_likely_buyers_come_from_the_sample(self):
        k = company("Restaurants")
        self.assertEqual(k["likely"], 1000 + 480 + 81)
        self.assertEqual(choose.company_marks(k, 4, "United States", True)["enough"], [2, "about 1,561 companies in the United States could use it"])

    def test_nothing_is_claimed_when_it_wasnt_measured(self):
        k = company("Restaurants", sizes={b: {"listed": None, "checked": 0, "fit": 0, "buying": 0, "likely": None} for b in ("small", "mid", "large")})
        k["likely"] = None
        m = choose.company_marks(k, 4, "", False)
        self.assertEqual((m["enough"][0], m["findable"][0], m["yours"][0]), (None, None, None))
        self.assertEqual([companies.roughly(n) for n in (7.4, 99.6, 1561, 186430)], [7, 100, 1600, 190000])
        self.assertIsNone(choose.people_marks(person("x", 9), 90, 4, 1.0)["yours"][0])  # four reviews of your own aren't enough to go on

    def test_sizes_nobody_sells_to_dont_count_against_a_kind(self):
        s = lambda *fit: {b: {"checked": 10, "fit": n} for b, n in zip(("small", "mid", "large"), fit)}
        self.assertEqual(choose.findable(s(6, 2, 0)), (10, 6, "small "))  # there are no large independent cafes
        self.assertEqual(choose.findable(s(3, 9, 10)), (20, 19, "mid-sized and large "))
        self.assertEqual(choose.findable(s(5, 7, 9)), (30, 21, ""))
        self.assertEqual(choose.findable(s(1, 2, 0)), (30, 3, ""))  # no size is worth it, so they all count

    def test_a_fair_share_of_named_customers(self):
        self.assertEqual([choose.buying(n, 217, 8, s, 12) for n, s in ((53, 7), (21, 3), (2, 6), (2, 1))], [2, 1, 1, 0])
        self.assertEqual([choose.buying(n, 9, 3, s, 12) for n, s in ((3, 6), (3, 3), (0, 1))], [2, 1, 0])  # too few named to go by

    def test_the_runner_up_is_shown_fairly(self):
        a, b = state()["kinds"][:2]
        b["marks"]["findable"], a["marks"]["findable"] = [2, "18 of the 20 companies we checked would buy"], [1, "9 of 20"]
        self.assertIn("you can find them", choose.instead(a, b))


class Companies(unittest.TestCase):
    def test_named_customers_dont_flatter_the_sample(self):
        s = {"name": "Restaurants", "use": "", "industries": [], "titles": [], "providers": ["A", "Unread"], "totals": {"small": 100, "mid": 50, "large": None}}
        row = lambda band, fit, uses=(): {"segment": "Restaurants", "band": band, "searched": band, "fit": fit, "uses": list(uses)}
        k = companies.kind(s, [row("small", 3, ["A"])] * 5 + [row("small", 3)] * 2 + [row("small", 0)] * 8 + [row("mid", 2)] * 3, [{"name": "W", "provider": "A", "segment": "Restaurants"}], [], {"A"})
        self.assertEqual((k["sizes"]["small"]["checked"], k["sizes"]["small"]["fit"], k["sizes"]["small"]["buying"], k["sizes"]["small"]["likely"]), (10, 2, 5, 20))
        self.assertIsNone(k["sizes"]["mid"]["likely"])  # three companies are too few to multiply up
        self.assertEqual((k["sellers"], k["likely"]), (["A"], 20))

    def test_the_client_is_recognised_among_the_sellers(self):
        base = {"client": "Fin", "product": "Fin", "host": "fin.ai"}
        self.assertTrue(companies.is_me(base, "Fin by Intercom") and companies.is_me(base, "Someone", "www.fin.ai"))
        self.assertFalse(companies.is_me(base, "Finley", "finley.com"))

    def test_nobody_sells_it_yet(self):
        find = companies.M.providers
        try:
            companies.M.providers = lambda *a, **k: [{"name": "Only One", "domain": "one.com", "closeness": "direct"}]
            with self.assertRaises(SystemExit) as e:
                companies.look(None, {"client": "x", "product": "x", "host": "", "country": "us", "market": "cafe footfall app", "what": "", "cats": [{"name": "cafe footfall app"}, {"name": "restaurant forecasting software"}], "used_today": ["Spreadsheets, updated weekly"]}, False, [], lambda s: None)
        finally:
            companies.M.providers = find
        self.assertIn("Names to try: restaurant forecasting software; Spreadsheets.", str(e.exception))

    def test_only_the_pages_about_them(self):
        pages = [{"url": "a", "text": "We serve hospitals. " * 9}, {"url": "b", "text": "x" * 900 + " Restaurants choose sites with us. Restaurant groups too."}]
        got = companies.about({"name": "Restaurants & food service", "industries": []}, pages)
        self.assertEqual([p["url"] for p in got], ["b"])
        self.assertIn("Restaurants choose", got[0]["text"])

    ROW = {"industry": "Restaurants", "hq": "NY", "about": "", "description": ""}

    def test_real_customers_are_held_back(self):
        rows = [{**self.ROW, "name": f"Real {i}", "linkedin_id": f"r{i}", "linkedin_url": "u", "segment": "A", "uses": ["S"]} for i in range(9)] + [{**self.ROW, "name": "Other", "linkedin_id": "o", "linkedin_url": "u", "segment": "A", "uses": []}]
        companies.hold(rows)
        held = [x["name"] for x in rows if x.get("held")]
        self.assertEqual(len(held), 4)
        self.assertNotIn("Other", held)
        k = {**company("A"), "named": [{"name": f"Real {i}", "seller": "S", "page": URL} for i in range(9)], "held": held}
        text, _ = companies.packet({"what": ""}, k, {"site": [], "pages": [], "reviews": [], "fits": {}, "misses": {}})
        self.assertEqual([n for n in held if n in text], [])  # whoever writes the description never sees them
        page = f"Restaurants love us. {held[0]} cut waste by half with us in 2025. Real estate firms like us too. Diners grow."
        self.assertEqual(re.sub(r"\s+", " ", companies.without(page, held)), "Restaurants love us. . Real estate firms like us too. Diners grow.")  # nor what a seller's page says about them
        self.assertEqual(companies.without(page, []), page)

    def test_kinds_that_share_an_industry_each_get_companies(self):
        asked, pages = [], {}

        class T:
            def call(self, step, tool, query=None, **kw):
                asked.append(query)
                n, size = int(query.get("page", 1)), query["companySize"].split(",")[-1]
                if n > 4:
                    return {"elements": [], "pagination": {"totalPages": 4, "totalResultCount": 200}}
                pages.setdefault((n, size), [{"id": f"{size}-{n}-{i}", "name": f"Co {size} {n} {i}"} for i in range(6)])
                return {"elements": pages[n, size], "pagination": {"totalPages": 4, "totalResultCount": 200}}
        seg = lambda name, **kw: {"name": name, "use": "", "industry_ids": [("32", "Restaurants")], **kw}
        named = [{"name": n, "domain": f"{n}.com", "kind": "cafe", "segment": s, "provider": "S", "page": URL} for n, s in (("bean", "Cafes"), ("bun", "Chains"))]
        find = M.seller.identify
        try:
            M.seller.identify = lambda t, domains=(), names=(), urls=(): {d: {"name": d, "linkedin_id": d, "size": "2-10", "domain": d} for d in domains}
            got = M.companies(T(), [seg("Chains"), seg("Cafes", tiny=True)], named, None, set(), False, "till software", "", judge_per_cell=0, page=10)
            split = Counter((x["segment"], x["band"]) for x in got if not x["uses"])
            self.assertEqual(set(split.values()), {6})  # six each in every size, from different pages
            self.assertEqual([x["name"] for x in got if x["uses"]], ["bean.com"])  # a cafe with ten staff counts; a chain that size is a mistake
            self.assertEqual({q["companySize"].split(",")[0] for q in asked if "51-200" in q["companySize"]}, {"11-50", "1-10"})
            T.call = lambda self, step, tool, query=None, **kw: {"elements": [{"id": f"{query['companySize'][-4:]}{i}", "name": "x"} for i in range(9)], "pagination": {"totalPages": 1}}
            got = M.companies(T(), [seg("Chains"), seg("Kiosks")], [], None, set(), False, "m", "", judge_per_cell=0, page=10)
            self.assertEqual(sorted(Counter((x["segment"], x["band"]) for x in got).values()), [4, 4, 4, 5, 5, 5])  # one short list between two: share it out
        finally:
            M.seller.identify = find

    def test_tiny_businesses(self):
        ask, segs = icp.llm.ask, [{"name": "Chains", "use": ""}, {"name": "Cafes", "use": ""}]
        try:
            icp.llm.ask = lambda *a, **k: {"tiny": [2, 7]}
            self.assertEqual(companies.find_tiny(segs, False), {"Cafes"})
        finally:
            icp.llm.ask = ask
        s = state()
        k = icp.first(s)
        s["profiles"][k["name"]]["sizes"] = ["small"]
        self.assertIn("with 11 to 200 staff", icp.brief(s))
        self.assertNotIn("Google Maps", icp.brief(s))
        k["tiny"] = True
        page, said = icp.render({**s, "updated": "2026-12-29"}), icp.brief(s)
        self.assertIn("| Small (up to 200) (start here) |", page)
        self.assertIn("Treat the count as the least there are", page)
        for want in ("with 1 to 200 staff", "staff 1-10, 11-50, 51-200", "Google Maps lists them: search for “retail”"):
            self.assertIn(want, said)

    def test_every_kind_gets_the_same_yardstick(self):
        segs = [{"name": n, "use": ""} for n in "AB"]
        rows = [{**self.ROW, "name": f"{s}{b}{i}", "linkedin_id": f"{s}{b}{i}", "segment": s, "band": b, "uses": ["X"] if i == 0 else []} for s in "AB" for b in ("small", "large") for i in range(30)]
        ask, seen = icp.llm.ask, []
        try:
            icp.llm.ask = lambda prompt, *a, **k: seen.append(prompt) or {"items": [{"n": i, "fit": 2, "reason": "x."} for i in range(1, 61)]}
            companies.judge(rows, segs, {"market": "m"}, False)
        finally:
            icp.llm.ask = ask
        self.assertEqual(sum(x["fit"] == 2 for x in rows), 40)  # ten of each kind and size, in one mixed batch
        self.assertNotIn("one mixed list", seen[0])
        try:
            icp.llm.ask = lambda prompt, *a, **k: seen.append(prompt) or {"items": []}
            companies.judge(rows, [{**x, "industries": ["Restaurants"]} for x in segs], {"market": "m"}, False)
        finally:
            icp.llm.ask = ask
        self.assertIn("Kinds 1 and 2 were taken from one mixed list", seen.pop())
        self.assertEqual((len(seen), [x["fit"] for x in rows if x["uses"]]), (1, [3] * 4))

    def test_sellers_of_every_size_are_read(self):
        size = {"L": "10001+", "M": "201-500", "S": "11-50"}
        got = companies.mix([{"name": n, "closeness": c, "size": size.get(n[0])} for n, c in (("L1", "direct"), ("L2", "direct"), ("L3", "adjacent"), ("M1", "direct"), ("S1", "direct"), ("?", "direct"))])
        self.assertEqual([p["name"] for p in got], ["L1", "M1", "S1", "L2", "?", "L3"])

    def test_does_it_know_a_customer_when_it_sees_one(self):
        row = lambda n: {**self.ROW, "name": n, "band": "mid", "linkedin_url": n, "linkedin_id": n}
        ask, find, says = icp.llm.ask, companies.seller.identify, companies.says

        class T:
            def call(self, step, tool, **kw):
                f = kw["body"]["filter"]
                if "position" not in f:
                    return {"count": 3 if f["companyLinkedinHandle"] == ["Real 1"] else 50}
                return {"count": 2 if f["companyLinkedinHandle"][0].startswith("Real") else 0}

        def answer(prompt, *a, **k):
            self.assertNotRegex(prompt, r"Real \d|Co \d|Good|good\.com")  # the reader can't recognise anyone
            self.assertIn("one country's rule", a[1])  # an Australian haulier has no American licence, and is a haulier all the same
            lines = [x for x in prompt.split("Companies:\n")[1].splitlines()]
            return {"items": [{"n": i, "marks": ["can't tell", "yes" if "sells fish" in x or "sells tea" in x else "no"], "away": 0} for i, x in enumerate(lines, 1)]}
        try:
            icp.llm.ask, companies.seller.identify = answer, lambda t, urls: {u: {"domain": u.replace(" ", "").lower() + ".com"} for u in urls}
            companies.says = lambda domain, must, fresh, paid: "" if domain == "co1.com" else f"{domain} sells " + {"r": "fish", "g": "tea"}.get(domain[0], "bricks")
            got = companies.test(T(), {"country": "us"}, {"name": "A"}, profile(), {"spare": {"A": {"mid": [row(f"Co {i}") for i in range(9)] + [row("Good")]}}, "held": {"A": [row(f"Real {i}") for i in range(5)]}}, False)
        finally:
            icp.llm.ask, companies.seller.identify, companies.says = ask, find, says
        self.assertEqual(got["sites"], 14)
        self.assertEqual((got["real"], got["real_yes"], got["tried"], got["yes"], got["no"]), (5, 5, 10, 1, 9))
        self.assertEqual((got["kept_out_by"], got["shut_out_by"], got["unsettled_by"]), ("Leases its sites", "", "Runs 20 or more sites"))  # nobody's website shows the first line, and that sinks none of them
        self.assertEqual({k: v for k, v in got["each"][1].items() if k != "text"}, {"real": 5, "real_no": 0, "others": 1, "others_no": 9, "real_unseen": 0, "others_unseen": 0})
        self.assertEqual((got["examples"], got["asked"], got["reached"]), (["Good"], 5, 4))  # at one of the six the counter knows too few staff to tell
        self.assertEqual((len(got["like"]), got["like"][-1]), (6, "good.com"))  # real customers come first

    def test_a_line_about_whom_to_turn_away_can_shut_real_ones_out(self):
        row = lambda n: {**self.ROW, "name": n, "band": "mid", "linkedin_url": n, "linkedin_id": n, "about": "real" if n.startswith("Real") else "other"}
        ask, find, says, reach = icp.llm.ask, companies.seller.identify, companies.says, companies.reach
        try:
            icp.llm.ask = lambda prompt, *a, **k: {"items": [{"n": i, "marks": ["yes"], "away": 2 if "| real |" in x else 9} for i, x in enumerate(prompt.split("Companies:\n")[1].splitlines(), 1)]}
            companies.seller.identify, companies.says, companies.reach = lambda t, urls: {}, lambda *a: "", lambda *a: {}
            got = companies.test(None, {}, {"name": "A"}, profile(), {"spare": {"A": {"mid": [row(f"Co {i}") for i in range(9)]}}, "held": {"A": [row(f"Real {i}") for i in range(5)]}}, False)
        finally:
            icp.llm.ask, companies.seller.identify, companies.says, companies.reach = ask, find, says, reach
        self.assertEqual((got["real_yes"], got["real_no"], got["yes"], got["shut_out_by"], got["kept_out_by"]), (0, 5, 9, "Franchise owners", ""))  # there's no ninth line, so it counts for nothing

    def draft_and_rewrite(self, marks, seen):
        """Run the drafting step with a reader that gives every visible customer these marks. Returns the profile and every prompt that was sent."""
        row = lambda n, b="mid": {**self.ROW, "name": n, "band": b, "linkedin_url": n, "linkedin_id": n, "about": "They run diners"}
        ev = {"pages": [{"url": URL, "text": "We help restaurant chains opening ten or more sites a year.", "seller": "S"}], "site": [], "reviews": [], "fits": {}, "misses": {}, "spare": {},
              "held": {"Restaurants": [row(f"Kept {i}") for i in range(4)]}, "seen": {"Restaurants": [row(f"Seen {i}") for i in range(seen)] + [row("Tiny", "small")]}}
        k = {**company("Restaurants"), "held": [f"Kept {i}" for i in range(4)], "named": [{"name": n, "seller": "S", "page": URL} for n in ["Kept 0", "Kept 1", "Seen 0"]]}
        s, sent = {"base": {"side": "companies", "facts": "It scores sites."}, "profiles": {}}, []
        new = [{"text": t, "see": "news", "quotes": [QUOTE]} for t in ("Opens ten or more sites a year", "Leases its sites")]

        def answer(prompt, schema, *a, **kw):
            sent.append(prompt)
            if schema is companies.TEST_SCHEMA:
                return {"items": [{"n": i, "marks": marks, "away": 2} for i, _ in enumerate(prompt.split("Companies:\n")[1].splitlines(), 1)]}
            return {"must": new} if list(schema["properties"]) == ["must"] else {}
        keep = icp.llm.ask, companies.seller.identify, companies.says, companies.test, icp.describe, icp.look_up, icp.F.back, icp.F.say
        try:
            icp.llm.ask, companies.seller.identify, companies.says, companies.test = answer, lambda t, urls: {}, lambda *a: "", lambda *a: {"tried": 0}
            icp.describe, icp.look_up, icp.F.back, icp.F.say = lambda *a: profile(), lambda *a: None, lambda *a, **kw: None, lambda *a: None
            icp.study(s, k, ev, None)
        finally:
            icp.llm.ask, companies.seller.identify, companies.says, companies.test, icp.describe, icp.look_up, icp.F.back, icp.F.say = keep
        return s["profiles"]["Restaurants"], sent

    def test_a_line_real_customers_fail_is_written_again(self):
        p, sent = self.draft_and_rewrite(["no", "yes"], 5)
        self.assertEqual([e["text"] for e in p["must"]], ["Opens ten or more sites a year", "Leases its sites"])
        self.assertEqual((p["must"][0]["status"], p["mended"]), ("site", {"on": 5, "lines": 1}))  # its quote was looked up, and the line that held isn't counted
        self.assertEqual([e["text"] for e in p["avoid"]], ["Single-site cafes"])  # the other one would have turned real customers away
        self.assertEqual(len(sent), 2)
        self.assertIn("Runs 20 or more sites: true of 0, false of 5, couldn't be seen for 0", sent[1])
        self.assertNotIn("Kept", " ".join(sent))  # the ones for the test never reach the writer
        self.assertNotIn("Tiny", " ".join(sent))  # there were enough of the right size
        self.assertIn("1 of the lines above had to be written again", icp.rewritten({**p, "test": {}}))
        self.assertEqual(icp.rewritten({**p, "test": {"changed": True}}), "")

    def test_a_line_nobody_can_see_is_written_again(self):
        self.assertIn("mended", self.draft_and_rewrite(["yes", "can't tell"], 3)[0])

    def test_two_real_customers_are_too_few_to_try_it_on(self):
        p, sent = self.draft_and_rewrite(["no", "no"], 1)
        self.assertEqual((sent, "mended" in p, icp.rewritten(p)), ([], False, ""))

    def test_what_it_takes_to_get_in(self):
        yes, no, dark = "yes", "no", "can't tell"
        for marks, away, want in (([yes, yes, dark, dark], 0, yes), ([yes, dark, dark, dark], 0, dark), ([yes, yes, yes, no], 0, no), ([yes, yes], 2, no), ([dark] * 3, 0, dark), ([yes, dark, yes], 0, yes)):
            self.assertEqual(companies.verdict(marks, away), want, (marks, away))

    def test_a_close_call_says_how_many(self):
        s, close = {**state(), "updated": "2026-12-29"}, choose.close
        s["profiles"] = {s["kinds"][0]["name"]: profile()}
        try:
            for near, says in ((["Retail"], "with “Retail”: one"), (["Retail", "Gyms"], "with “Retail” and “Gyms”: one"), (["Retail", "Gyms", "Spas"], "with “Retail”, “Gyms” and one other: one"), (["Retail", "Gyms", "Spas", "Bars"], "with “Retail”, “Gyms” and 2 others: one")):
                choose.close = lambda *a: near
                self.assertIn(says, icp.render(s))
        finally:
            choose.close = close

    def test_what_the_test_says(self):
        s, k = state(), {"name": "x"}
        say = lambda **kw: icp.tested(s, k, {**profile()["test"], **kw})
        self.assertIn("let in 7 of the 8 real customers and 4 of the 16 others. So it keeps most of the companies that really buy and narrows the rest", say())
        self.assertIn("A list of 100 would mean checking about 400 companies", say())
        self.assertNotIn("A list of 100", say(yes=1))  # one company is too few to work it out from
        self.assertIn("industry and size do most of the sorting. Use the signs above", say(yes=14))
        self.assertIn("a list built on it would be short. Most of the others failed on “Leases its sites”, so loosen that", say(yes=0, kept_out_by="Leases its sites."))
        self.assertIn("would be short. 3 of the others couldn't be settled either way.", say(yes=1))  # pages made before it kept that
        self.assertIn("either way, mostly over “Leases its sites”.", say(unsure_over="Leases its sites"))
        self.assertIn("So a list built on it would be short. Most of the others failed on “Leases its sites”", say(real=0, real_yes=0, real_no=0, yes=0, kept_out_by="Leases its sites"))
        self.assertIn("What shut most of them out was “Leases its sites”", say(real_yes=2, real_no=5))
        self.assertIn("Nothing public settled 5 of the real ones, mostly over “Runs 20 or more sites”", say(real_yes=3, real_no=0))
        self.assertIn("too few customers of this kind and size", say(real=0, real_yes=0, real_no=0))
        self.assertIn("the staff at 10 of those that passed: at 9, someone holds one of the jobs above", say())
        self.assertNotIn("chief executive", say())
        self.assertIn("probably the owner or chief executive who decides", say(asked=8, reached=0))

    def test_large_customers_are_compared_with_large_companies(self):
        row = lambda n, b: {**self.ROW, "name": n, "band": b, "linkedin_url": n, "linkedin_id": n, "about": "sort:real" if n.startswith("Real") else f"sort:{b}"}
        ev = {"spare": {"A": {b: [row(f"Co {i} {b}", b) for i in range(16)] for b in ("mid", "large")}},
              "held": {"A": [row(f"Real {i}", "large") for i in range(3)] + [row("Real 3", "mid"), row("Real small", "small")]}}
        ask, find, says, reach, seen = icp.llm.ask, companies.seller.identify, companies.says, companies.reach, []
        try:
            icp.llm.ask = lambda prompt, *a, **k: seen.append(prompt.split("Companies:\n")[1].splitlines()) or {"items": []}
            companies.seller.identify, companies.says, companies.reach = lambda t, urls: {}, lambda *a: "", lambda *a: {}
            companies.test(None, {}, {"name": "A"}, {**profile(), "sizes": ["mid", "large"]}, ev, False)
            companies.test(None, {}, {"name": "A"}, {**profile(), "sizes": ["mid"]}, ev, False)
        finally:
            icp.llm.ask, companies.seller.identify, companies.says, companies.reach = ask, find, says, reach
        count = lambda lines, word: sum(f"sort:{word.lower()}" in x for x in lines)
        self.assertEqual([count(seen[0], w) for w in ("Real", "large", "mid")], [4, 12, 4])  # three quarters of each side are large; the small one isn't in the running
        self.assertEqual([count(seen[1], w) for w in ("Real", "large", "mid")], [0, 0, 16])  # one real customer of this size is too few to test on

    def test_names_are_taken_out(self):
        for text, name, domain, want in (
                ("Mongolian Concepts runs Genghis Grill", "Mongolian Concepts Restaurant Group", "genghisgrill.com", "this company runs Genghis Grill"),
                ("DoorDash delivers food. Ask doordash.com", "DoorDash", "doordash.com", "this company delivers food. Ask this company.com"),
                ("Golden Corral is open in a golden city", "Golden Corral, Inc", None, "this company is open in a golden city"),
                ("The bank of choice", "Bank of Ohio", "", "The bank of choice"),
                ("City Works opens in Iowa City", "City Works", "", "this company opens in Iowa City")):
            self.assertEqual(companies.hide(text, name, domain), want)

    def test_a_dead_website_doesnt_hold_up_the_rest(self):
        gate, start = threading.Event(), time.monotonic()

        def one(x):
            if x == "dead":
                gate.wait(5)
            if x == "broken":
                raise OSError("refused")
            return f"{x} says hello"
        try:
            self.assertEqual(companies.side_by_side(one, ["a", "dead", "broken", "b"], limit=0.2), ["a says hello", "", "", "b says hello"])
            self.assertLess(time.monotonic() - start, 1)
        finally:
            gate.set()

    def test_only_the_telling_parts_of_a_website(self):
        page = {"title": "Acme Machining", "description": "Parts since 1980", "text": "Home. " * 40 + "We run twelve CNC mills and four lathes. " + "News. " * 80 + "Our welding shop has six cells."}
        asked = []
        try:
            companies.reader.read = lambda url, kind, paid, n, product: asked.append((url, paid, n)) or ([] if "www." not in url else [page], [])
            must = [{"text": "Lists CNC mills, lathes or welding"}]
            got = companies.says("acme.com", must, False)
            self.assertIn("twelve CNC mills and four lathes", got)
            self.assertIn("welding shop", got)
            self.assertLess(len(got), 700)
            self.assertEqual(asked, [("https://acme.com", None, 2), ("https://www.acme.com", None, 2)])
            self.assertEqual((companies.says("acme.com", must, False), len(asked)), (got, 2))  # saved, so it isn't read twice
            companies.says("shut.com", must, False, "the paid reader")
            self.assertEqual(asked[-2:], [("https://shut.com", None, 2), ("https://www.shut.com", "the paid reader", 2)])  # it pays once, as a last resort
        finally:
            companies.reader.read = no_web

    def test_a_namesake_isnt_a_customer(self):
        rows = [{**self.ROW, "name": n, "uses": ["S"] if n != "Other" else []} for n in ("Daikin", "Decathlon", "Other")]
        ask = icp.llm.ask
        try:
            icp.llm.ask = lambda *a, **k: {"wrong": [1, 9]}
            self.assertEqual([x["name"] for x in companies.same_company(rows, False)], ["Decathlon", "Other"])
        finally:
            icp.llm.ask = ask

    def test_ordinary_companies_come_from_deeper_pages(self):
        asked = []

        class T:
            def call(self, step, tool, **kw):
                page = int(kw["query"].get("page", 1))
                asked.append((kw["query"]["companySize"], page))
                few = kw["query"]["companySize"].startswith("1001")
                rows = [] if few and page > 6 else [{"id": f"{kw['query']['companySize']}-{page}", "name": "Co"}]
                return {"elements": rows, "pagination": {"totalPages": 6 if few else 20, "totalResultCount": 280 if few else 5000}}
        find = companies.M.seller.identify
        try:
            companies.M.seller.identify = lambda *a, **k: {}
            segs = [{"name": "A", "use": "", "industry_ids": [("1", "x")]}]
            got = companies.M.companies(T(), segs, [], None, set(), False, "m", "w", judge_per_cell=0, page=10)
        finally:
            companies.M.seller.identify = find
        self.assertEqual(sorted(p for _, p in asked), [3, 10, 10, 10])  # the largest size has only six pages, so it takes the middle one
        self.assertEqual((len(got), segs[0]["totals"]["large"]), (3, 280))


class Money(unittest.TestCase):
    def test_a_tool_that_stopped_being_free_stays_inside_the_budget(self):
        run, which = icp.core.subprocess.run, icp.core.shutil.which
        try:
            icp.core.shutil.which = lambda name: name
            icp.core.subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout='{"ok": 1}', stderr="treg: charged $0.0245 · call id 1")
            t = icp.core.Treg(0.06, Path(tempfile.mkdtemp()), False, False)
            got = [t.call("like", "some.tool", body={"n": i}, est=0) for i in range(4)]
        finally:
            icp.core.subprocess.run, icp.core.shutil.which = run, which
        self.assertEqual((got, round(t.spent, 4)), ([{"ok": 1}, {"ok": 1}, None, None], 0.049))  # we thought it was free; after the first call we know better


class Links(unittest.TestCase):
    def test_tracking_goes_and_the_rest_stays(self):
        self.assertEqual(icp.tidy("https://play.google.com/store/apps/details?id=com.calm.android&utm_source=x"), "https://play.google.com/store/apps/details?id=com.calm.android")
        self.assertEqual(icp.tidy("https://www.nrn.com/latest-news?page=11&srsltid=abc#top"), "https://www.nrn.com/latest-news")


class People(unittest.TestCase):
    BASE = {"client": "Olipop", "product": "OLIPOP", "host": "drinkolipop.com", "market": "prebiotic soda", "country": "us", "used_today": [], "types": ["physical product"], "place_bound": False, "cats": [], "place": "New York"}

    def test_nothing_that_points_to_a_person(self):
        got = companies.clean("Thanks u/some-one and @jane.doe, write to jane@doe.com or +61 412 345 678. I love it")
        for x in ("some-one", "jane", "412"):
            self.assertNotIn(x, got)

    def test_gather_keeps_words_and_drops_names(self):
        text = "I bought this because I'm trying to stop drinking regular soda number {}"

        class T:
            def call(self, step, tool, **kw):
                if "amazon.search" in tool:
                    return {"output": {"products": [{"asin": "A1", "title": "Poppi Prebiotic Soda", "reviews": 900}, {"asin": "A2", "title": "OLIPOP Vintage Cola", "reviews": 800}]}}
                if "amazon.product" in tool:
                    return {"output": {"reviews": [{"author": "Jane Doe", "title": "Good", "text": text.format(kw["body"]["asin"] + str(i)), "rating": 5} for i in range(9)]}}
                if "search.posts" in tool:
                    return {"output": {"posts": [{"id": "p", "title": "Is prebiotic soda worth it?", "subreddit": "Soda", "url": "r", "comments": 9, "author": "bob"}]}}
                return {"rows": [{"author": "bob", "depth": 0, "text": "My stomach feels better since I switched to it last year", "url": "c1"}, {"depth": 0, "text": "This thing is a scam and nobody should ever buy it", "url": "c2"}]}
        notes = []
        got = people.gather(T(), self.BASE, notes)
        self.assertEqual(sum(v["own"] for v in got), 9)  # the client's own cans are spotted without searching for its name
        self.assertNotIn("Doe", json.dumps(got) + json.dumps(notes))
        self.assertEqual([v["place"] for v in got if v["source"] == "Reddit"], ["r/Soda"])  # only people talking about themselves
        self.assertEqual([v["id"] for v in got], list(range(1, len(got) + 1)))
        self.assertEqual([v["aside"] for v in got], [v["aside"] for v in people.gather(T(), self.BASE, [])])  # the same people are kept aside every time

    def test_places_from_either_service(self):
        found = [{"title": "Betty's Burgers", "place_id": str(i), "rating": {"value": 4.5, "votes_count": 900 - i}} for i in range(6)] + [{"name": "Grill'd", "place_id": "g", "review_count": 50, "rating": 4.1}, {"place_id": "nameless"}]

        class T:
            def call(self, step, tool, **kw):
                return {"output": {"places": found}} if "serp" in tool else {"output": {"reviews": [{"author": "Jane", "text": "My kids love it here", "rating": 5}]}}
        one, take = people._places(T(), {**self.BASE, "client": "Grill'd", "product": "Grill'd"}, [])
        self.assertEqual([p["name"] for p in take], ["Betty's Burgers"] * 3 + ["Grill'd"])  # a chain can't crowd out the rest
        self.assertTrue(one(take[-1])[0]["own"])

    def test_burger_places_before_tourist_spots(self):
        asked, place = [], lambda n, kind, votes: {"title": n, "place_id": n, "category": kind, "rating": {"votes_count": votes}}

        class T:
            def call(self, step, tool, **kw):
                asked.append(kw["body"]["q"])
                if "healthy" in asked[-1]:
                    return {"output": {"places": [place(f"Green Bun {i}", "Burgers", 40) for i in range(2)] + [place("Bar Luca", "Burgers", 90)]}}
                return {"output": {"places": [place("Bar Luca", "Burgers", 90), place("Harbour Steaks", "Steak house", 9000), place("Bun Bros", "Burgers", 20)]}}
        _, take = people._places(T(), {**self.BASE, "market": "burger restaurant", "also": "healthy burger restaurant", "place": "Sydney"}, [])
        self.assertEqual(asked, ["burger restaurant in Sydney", "healthy burger restaurant in Sydney"])
        self.assertEqual([p["name"] for p in take], ["Bar Luca", "Green Bun 0", "Bun Bros", "Green Bun 1", "Harbour Steaks"])  # one from each search in turn, the wrong sort last, nobody twice

    def test_private_communities_are_read_but_never_used(self):
        said = lambda i, place: {"id": i, "source": "Reddit", "about": "Dentists", "place": place, "url": f"u{i}", "stars": None, "text": f"words {i}", "own": False, "aside": False, "type": 1}
        voices, ask = [said(1, "r/sydney"), said(2, "r/ausadhd"), said(3, "r/ausadhd")], people.llm.ask
        try:
            people.llm.ask = lambda prompt, *a, **kw: {"private": ["r/ausadhd", "r/madeup"]}
            self.assertEqual(people.private(voices, False), ["r/ausadhd"])
            people.llm.ask = None  # nothing to ask when there are no communities
            self.assertEqual(people.private([{"id": 9, "source": "Amazon", "text": "x"}], False), [])
        finally:
            people.llm.ask = ask
        self.assertEqual([v["place"] for v in voices], ["r/sydney", "", ""])  # so it can't be counted as somewhere to find them
        text, pages = people.packet({"market": "dentist"}, person("New in town", 3, places=[["r/sydney", 1]]), {"voices": voices, "order": ["New in town"]})
        self.assertEqual([x["url"] for x in pages], ["u1"])  # nor quoted, nor linked
        self.assertNotIn("words 2", text)

    def test_the_narrower_name_only_if_people_use_it(self):
        one = {"key": "a/b", "answers": {}, "country": "us", "pages": [], "draft": {**{k: None for k in ("users", "gives", "gets", "first_result", "price", "buying", "stage", "used_today")}, "client": "a", "product": "b", "what": {"text": "x"}, "audience": "consumers",
               "types": [], "place_bound": True, "needs": [], "limits": [], "definitions": [{"text": "x", "issues": []}]}}
        for state, want in (("open", "healthy burgers"), ("quiet", ""), ("unknown", "")):
            one["draft"]["categories"] = [{"name": "burgers", "frame": "existing", "state": "searched"}, {"name": "healthy burgers", "frame": "narrower", "state": state}]
            pick = icp.F.chosen_category
            try:
                icp.F.chosen_category = lambda one: one["draft"]["categories"][1]
                got = icp.facts(one)
            finally:
                icp.F.chosen_category = pick
            self.assertEqual((got["market"], got["also"]), ("burgers", want))

    def test_names_never_reach_the_disk(self):
        import core
        self.assertEqual(core.without({"output": {"reviews": [{"author": "Jane", "text": "x", "deep": [{"avatar": "u"}]}]}}, people.NAMES), {"output": {"reviews": [{"text": "x", "deep": [{}]}]}})

    def test_where_to_read(self):
        pick = lambda **kw: people.sources({**self.BASE, **kw})[0].__name__
        self.assertEqual([pick(), pick(types=["software"]), pick(types=["place to visit", "physical product"], place_bound=True), pick(types=["marketplace"]), pick(types=["marketplace"], place_bound=True)],
                         ["_amazon", "_apps", "_places", "_trust", "_trust"])

    def test_app_search_answers(self):
        out = []
        people.walk({"search_parameters": {"id": "com.not.this", "title": "x"}, "organic_results": [{"items": [{"product_id": "com.calm.android", "title": "Calm"}]}], "apps": [{"id": 571800810, "title": "Calm"}]}, out)
        self.assertEqual([x["id"] for x in out], ["com.calm.android", "571800810"])


class Conversation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        F.CLIENTS = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_tie_goes_to_the_ones_with_a_reason_to_pick_you(self):
        many, few = person("Burger hunters", 40, edge=0, does=3), person("Vegans", 10, edge=1, does=1)
        for k, score in ((many, [2, 0, 1, None, 1, 1]), (few, [1, 1, 0, None, 1, 1])):
            k["marks"] = {c: [m, "why"] for c, m in zip(("job", "edge", "buying", "yours", "enough", "findable"), score)}
        ranked = choose.rank([many, few])
        self.assertEqual([k["score"] for k in ranked], [5, 5])
        self.assertEqual(ranked[0]["name"], "Vegans")

    def test_a_run_that_stops_halfway_leaves_the_old_page_and_its_evidence(self):
        s, kept = state("people"), {n: getattr(icp, n) for n in ("SIDES", "judge", "mark", "facts", "study", "evidence_path")}
        with tempfile.TemporaryDirectory() as tmp:
            ev = Path(tmp) / "evidence.json"
            ev.write_text('"the old one"')

            class Side:
                look = staticmethod(lambda *a: (s["kinds"], {"voices": []}))
            try:
                icp.SIDES, icp.judge, icp.mark, icp.evidence_path = {"people": Side}, lambda *a: None, lambda *a: None, lambda key: ev
                icp.facts, icp.study, load, icp.F.load = lambda *a: s["base"], lambda *a: sys.exit("Claude stopped answering"), icp.F.load, lambda key: {}
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    icp.start(s["key"])
                self.assertEqual(ev.read_text(), '"the old one"')
                icp.study = lambda new, k, *a: new["profiles"].update({k["name"]: profile("people")})
                with contextlib.redirect_stderr(io.StringIO()):
                    icp.start(s["key"])
                self.assertEqual(json.loads(ev.read_text()), {"voices": []})
            finally:
                icp.F.load = load
                for n, f in kept.items():
                    setattr(icp, n, f)

    def test_from_ranking_to_signature(self):
        s = state()
        q = icp.next_questions(s)
        self.assertEqual([x["field"] for x in q["questions"]], ["best", "type"])
        self.assertEqual([o["label"] for o in q["questions"][1]["options"]], ["Retail (Recommended)", "Restaurants"])  # the one it can't serve isn't offered
        with self.assertRaises(SystemExit):  # it has to say who
            icp.answer(s, "best", "Someone else")
        icp.answer(s, "best", "Food trucks with a regular pitch")
        icp.answer(s, "type", "Restaurants")
        q = icp.next_questions(s)
        self.assertEqual([x["field"] for x in q["questions"]], ["size", "avoid", "room", "proof"])
        self.assertEqual(q["questions"][0]["options"][0]["label"], "Mid-sized (201-1,000) (Recommended)")
        path, tests, test = icp.evidence_path, [], companies.test
        try:
            icp.evidence_path = lambda key: F.CLIENTS / "evidence.json"
            F.CLIENTS.mkdir(parents=True, exist_ok=True)
            icp.evidence_path("").write_text("{}")
            companies.test = lambda t, base, k, p, ev, fresh: tests.append([x["text"] for x in p["avoid"]]) or profile()["test"]
            icp.record(s, [("size", "Mid-sized (201-1,000)"), ("room", "Under 10")], object())
            self.assertEqual(tests, [])  # nothing in the description changed
            icp.record(s, [("avoid", "Single-site cafes; Ghost kitchens"), ("must", "Runs 20 or more sites; Leases its sites; Opened one this year"), ("proof", "Nothing yet")], object())
        finally:
            companies.test, icp.evidence_path = test, path
        self.assertEqual(tests, [["Single-site cafes", "Ghost kitchens"]])  # a new description gets a new test, and only one a round
        self.assertEqual(icp.next_questions(s)["round"], "done")
        icp.save(s)
        page = (F.CLIENTS / "acme/icp/tea.md").read_text()
        for want in ("## Start with: Restaurants", "Ghost kitchens *(you said)*", "It let in 7 of the 8 real customers", "at 9, someone holds one of the jobs above", "Left out, because it can't do their job today", "Hospitals"):
            self.assertIn(want, page)
        self.assertNotIn("Franchise owners", page)
        self.assertIn('find.py leads "acme.com like wxyz.com, Real Estate Analyst at restaurants with 201 to 1000 staff, United States"', icp.brief(s))

    def test_the_foundation_still_finds_its_own_file(self):
        s = state()
        icp.save(s)
        (F.CLIENTS / "acme/tea.json").write_text("{}")
        self.assertEqual(F.path_of("acme").name, "tea.json")
        self.assertEqual(icp.path_of("acme/tea"), F.CLIENTS / "acme/icp/tea.json")
        self.assertNotEqual(*[icp.evidence_path(f"universal-robots/universal-robots-{x}") for x in ("arms-for-machine-shops", "arms-for-machine-tools")])

    def test_your_best_customers_change_the_order(self):
        s = state()
        icp.answer(s, "best", "Restaurants")
        self.assertEqual(s["kinds"][0]["name"], "Restaurants")
        self.assertIn("You said they're your best customers", choose.why(s["kinds"][0]))
        icp.answer(s, "type", "Retail")
        self.assertIn("this page is about someone else", icp.render({**s, "updated": "2026-12-29"}))

    def test_people_page_and_an_idea(self):
        s = state("people", stage="idea", types=["marketplace"], both=True)
        self.assertEqual([x["field"] for x in icp.next_questions(s)["questions"]], ["type"])  # an idea has no best customers yet
        page = icp.render({**s, "updated": "2026-12-29"})
        self.assertNotIn("Nothing we found gives them a reason", page)
        s["kinds"][0]["marks"]["edge"][0], s["kinds"][0]["edge_why"] = 0, "rivals say the same"
        self.assertIn("**Nothing we found gives them a reason to pick you** over what they use now. Rivals say the same.", icp.render({**s, "updated": "2026-12-29"}))
        for want in ("## Who we heard from", "40 of 150", "26% of the ones we used and 23% of the ones we'd kept aside, so it isn't a fluke of who we read first", "Companies buy it too", "A marketplace has two sides"):
            self.assertIn(want, page)
        self.assertIn("Communities: r/Soda", icp.brief(s))
        self.assertIn('find.py influencers "low sugar soda creators in the United States"', icp.brief(s))  # "creators who talk about ..." made "talk" part of the niche

    def test_only_their_own_phrases_count(self):
        kinds = [person("Parents", 9, searches=None, searched_as=None, volumes={"caffeine free soda": 14800, "healthy soda for kids": 320}), person("Tryers", 9, searches=None, searched_as=None, volumes={"soda": 90000})]
        ask = icp.llm.ask
        try:
            icp.llm.ask = lambda *a, **k: {"items": [{"n": i, "does": 3, "does_why": "x.", "edge": 1, "edge_why": "y.", "phrases": p} for i, p in ((1, [2]), (2, []))]}
            icp.judge({"facts": ""}, kinds, False)
        finally:
            icp.llm.ask = ask
        self.assertEqual([(k["searched_as"], k["searches"]) for k in kinds], [("healthy soda for kids", 320), (None, None)])
        self.assertIsNone(choose.people_marks(kinds[1], 90, 0, 1.0)["enough"][0])

    def test_the_part_the_quotes_dont_back(self):
        e = {"text": "Has bought Poppi", "status": "site", "quotes": [QUOTE], "beyond": "That they bought it, not just tried it."}
        self.assertIn("(not in the quotes: they bought it, not just tried it)", icp.cite(e))
        self.assertIn("(not in the quotes: Poppi was the brand)", icp.cite({**e, "beyond": "Poppi was the brand"}))

    def test_meeting_places_are_looked_up(self):
        class T:
            def call(self, step, tool, **kw):
                return {"output": {"results": [{"title": "Support Driven", "snippet": "A community for people who work in support", "url": "https://supportdriven.com"}]}}
        meet = [{"text": "Support Driven: a community", "status": "guess"}, {"text": "The Made Up Forum", "status": "guess"}]
        ask = icp.llm.ask
        try:
            icp.llm.ask = lambda *a, **k: {"items": [{"n": 1, "url": "https://supportdriven.com", "quote": "A community for people who work in support"}, {"n": 2, "url": "https://supportdriven.com", "quote": "words that aren't in the results"}]}
            icp.look_up(T(), "Support heads", meet, False)
        finally:
            icp.llm.ask = ask
        self.assertEqual([e["status"] for e in meet], ["site", "guess"])

    def test_a_private_reason_is_never_a_target(self):
        s = state("people")
        s["profiles"][icp.first(s)["name"]]["private"] = True
        self.assertIn(icp.PRIVATE, icp.render({**s, "updated": "2026-12-29"}))
        self.assertIn(icp.PRIVATE, icp.brief(s))

    def test_question_shape(self):
        s = state("people")
        icp.answer(s, "type", "1")
        proof = next(q for q in icp.next_questions({**s, "answers": {**s["answers"], "best": "x"}})["questions"] if q["field"] == "proof")
        self.assertIn("Reviews and star ratings", [o["label"] for o in proof["options"]])
        for s in (state(), state("people")):
            for step in (("best", "Someone we haven't listed"), ("type", "1"), None):
                for q in icp.next_questions(s)["questions"]:
                    self.assertTrue(len(q["header"]) <= 12 and 2 <= len(q["options"]) <= 4 and q["question"].endswith("?"), q)
                if step:
                    icp.answer(s, *step)

    def test_corrections_and_refusals(self):
        s = state()
        icp.answer(s, "must", "Runs 50 or more sites; Owns the leases")
        self.assertEqual([(e["text"], e["status"]) for e in s["profiles"][icp.first(s)["name"]]["must"]], [("Runs 50 or more sites", "you"), ("Owns the leases", "you")])
        self.assertIn("Not tested since you changed it", icp.render({**s, "updated": "2026-12-29"}))  # never the old description's result
        for f, v in (("industry", "x"), ("type", "Florists"), ("size", "huge")):
            with self.assertRaises(SystemExit):
                icp.answer(s, f, v)


if __name__ == "__main__":
    unittest.main()
