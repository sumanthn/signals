"""Checks for everything in stage 1.1 that doesn't need the web or Claude. Run: python3 -m unittest -q"""
import json
import tempfile
import time
import unittest
from pathlib import Path

import foundation as F  # first: it puts the shared engine code on the path
import category
import pages
import strategy as S

PAGE = [{"url": "https://acme.com/tea", "title": "Acme Tea", "description": "", "facts": ["Offer (price: 12)"],
         "text": "# Loose-leaf tea, posted monthly\nWe’ll post four teas to your door — every month.\nPay $12 a month. Cancel any time."}]


def facts(**kw):
    base = {"stage": "live with customers", "state": "searched", "searches": 9000, "term": "tea", "buying": "buys online", "audience": "consumers",
            "place_bound": False, "repeat": "now and then", "sellers": 12, "trouble": S.TROUBLES[0], "price": None}
    return {**base, **kw}


def ids(**kw):
    r = S.recommend(facts(**kw))
    return [p["id"] for p in r["picks"]], [p["id"] for p in r["hold"]]


class Input(unittest.TestCase):
    def test_kinds(self):
        for text, kind in [("acme.com", "site"), ("https://www.acme.co.uk/", "site"), ("acme.com/en-us", "site"), ("https://acme.com/tea?x=1", "page"),
                           ("An app that tells cafes how busy tomorrow is", "idea"), ("tea by post, e.g. monthly", "idea")]:
            self.assertEqual(pages.kind_of(text)["kind"], kind, text)
        self.assertEqual(pages.kind_of("acme.com, just the tea")["notes"], "just the tea")

    def test_file_of_notes(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md") as fh:
            fh.write("A tea club"); fh.flush()
            self.assertEqual(pages.kind_of(fh.name)["idea"], "A tea club")

    def test_text_leaves_out_code_and_comments(self):
        t = pages.to_text("<!-- secret note --><h1>Tea</h1><script>var x</script><p>Four&nbsp;teas <b>a month</b></p><p>Four teas a month</p>")
        self.assertEqual(t, "# Tea\nFour teas a month")

    def test_pages_worth_reading(self):
        links = [f"https://a.com/{p}" for p in ("digital-atlas", "case-studies/cpg-product-advice", "ask/how-much-tea", "pricing", "about")]
        got = pages.pick(links, "https://a.com", "site", 6)
        self.assertEqual(got, ["https://a.com/digital-atlas", "https://a.com/pricing", "https://a.com/about"])
        self.assertEqual(pages.pick(links + ["https://a.com/shop/tea-pots"], "https://a.com", "site", 6, "Tea pots")[0], "https://a.com/shop/tea-pots")
        self.assertEqual(pages.pick(["https://a.com/tea/how", "https://a.com/other"], "https://a.com/tea", "page", 6), ["https://a.com/tea/how"])


    def test_the_description_and_a_huge_page_without_one(self):
        for raw in ('<meta charset=utf-8><meta name="description" content="Tea &amp; cake > coffee">', "<META content='Tea &amp; cake > coffee' data-x=1 name='Description'/>"):
            self.assertEqual(pages.description(raw), "Tea & cake > coffee")
        big = '<meta property="og:title" content="Acme">' * 40 + '<script>var x = {"a": "b", "c": "d"};</script>' * 20000
        began = time.monotonic()
        self.assertEqual(pages.description(big), "")
        self.assertLess(time.monotonic() - began, 1)  # it used to take minutes, and freeze everything else


class Evidence(unittest.TestCase):
    def test_real_quote_is_kept(self):
        got = F.settle({"text": "Four teas a month by post", "quote": "We'll post four teas to your door - every month", "url": ""}, PAGE)
        self.assertEqual((got["status"], got["quotes"][0]["url"]), ("site", "https://acme.com/tea"))

    def test_several_quotes_and_the_ones_that_arent_there(self):
        got = F.settle({"text": "Four teas a month for $12", "quotes": [{"quote": "post four teas to your door", "url": ""}, {"quote": "Pay $12 a month", "url": ""},
                                                                        {"quote": "loved by the Queen", "url": ""}]}, PAGE)
        self.assertEqual((len(got["quotes"]), got["lost_quotes"]), (2, ["loved by the Queen"]))

    def test_a_claim_that_says_more_than_its_quotes(self):
        fact = lambda text: {"text": text, "status": "site", "quotes": [{"quote": "Pay $12 a month", "url": "https://acme.com/tea"}]}
        d = {**{k: None for k in ("users", "gives", "gets", "first_result", "stage", "buying")}, "what": fact("Award-winning tea"), "price": fact("$12 a month, or $120 a year"),
             "steps": [fact("You pay each month")], "needs": [], "limits": []}
        ask = F.llm.ask
        try:
            F.llm.ask = lambda *a, **k: {"items": [{"id": 0, "backed": "no", "beyond": "the award"}, {"id": 1, "backed": "partly", "beyond": "$120 a year."}, {"id": 2, "backed": "yes", "beyond": ""}]}
            F.check_backing(d, False)
        finally:
            F.llm.ask = ask
        self.assertEqual((d["what"]["status"], F.quotes_of(d["what"])), ("guess", []))
        self.assertEqual((d["price"]["status"], d["price"]["beyond"]), ("site", "$120 a year"))
        self.assertNotIn("beyond", d["steps"][0])

    def test_old_files_still_open(self):
        self.assertEqual(F.quotes_of({"quote": "Pay $12 a month", "url": "https://acme.com/tea"}), [{"quote": "Pay $12 a month", "url": "https://acme.com/tea"}])
        self.assertEqual(F.quotes_of({"text": "a guess"}), [])

    def test_invented_quote_becomes_a_guess(self):
        got = F.settle({"text": "Award-winning tea", "quote": "the UK's most awarded tea", "url": "https://acme.com/tea"}, PAGE)
        self.assertEqual(got["status"], "guess")
        self.assertIn("lost_quotes", got)

    def test_users_own_words(self):
        self.assertEqual(F.settle({"text": "Cafe owners", "quote": "cafe owners", "url": ""}, [], "An app for cafe owners")["status"], "you")
        self.assertIsNone(F.settle({"value": "not stated", "quote": "", "url": ""}, PAGE))

    def test_an_idea_never_says_how_far_along_it_is(self):
        blank = {"text": "", "quote": "", "url": ""}
        raw = {k: blank for k in ("what", "users", "own_words", "gives", "gets", "first_result", "price")} | {
            "product": "Tea app", "stage": {"value": "idea", "quote": "an app for tea", "url": ""}, "buying": {"value": "buys online", "quote": "sold on our site", "url": ""}}
        ask = F.llm.ask
        try:
            F.llm.ask = lambda *a, **k: json.loads(json.dumps(raw))
            d = F.make_draft([], "an app for tea", "It's sold on our site", "", False)
            self.assertEqual((d["stage"]["status"], d["buying"]["status"]), ("guess", "you"))
            raw["stage"] = {"value": "prototype", "quote": "we have a working prototype", "url": ""}
            self.assertEqual(F.make_draft([], "an app for tea", "We have a working prototype", "", False)["stage"]["status"], "you")
        finally:
            F.llm.ask = ask

    def test_plain_words(self):
        self.assertEqual(F.plain_check("Acme is a tea club. You get four teas a month."), [])
        self.assertEqual(F.plain_check("Acme is a U.S. tea club. It covers the U.S. and Canada. You get four teas a month."), [])
        found = " ".join(F.plain_check("Acme is an AI-powered platform. It unlocks insights through our MCP."))
        for w in ("ai-powered", "platform", "unlocks", "insights", "MCP"):
            self.assertIn(w, found)


    def test_links_when_the_page_only_opens_through_the_reader(self):
        md = "[How it works](https://www.a.com/how-it-works) ![x](https://cdn.b.com/x.png) [Prices](/pricing) [Ask](mailto:hi@a.com)"
        self.assertEqual(pages._links("", "https://www.a.com", "www.a.com", md), ["https://www.a.com/how-it-works", "https://www.a.com/pricing"])


class Category(unittest.TestCase):
    def test_states(self):
        for peak, n, want in [(110000, 20, "searched"), (390, 30, "quiet"), (0, 1, "unknown"), (None, 9, "quiet"), (900, None, "searched"), (1600, 1, "open"), (1600, 0, "open"), (None, None, None)]:
            self.assertEqual(category.state(peak, n), want, (peak, n))
        self.assertEqual(category.state(60, 9, "au"), "searched")  # a smaller country needs fewer searches

    def test_two_sources_and_bad_history(self):
        class Fake:
            def call(self, step, tool, body=None, query=None, headers=None, est=None):
                if tool.startswith("serpstat"):
                    return {"result": {"data": [{"keyword": "digital twin", "region_queries_count": 10, "cost": 0}]}}
                return [{"keyword": "digital twin", "volume": 9900, "cpc": 2.86, "history_trend": {f"2026-{m:02}-01": 9900 for m in range(1, 13)}},
                        {"keyword": "running shoes", "volume": 1900, "cpc": 0.5, "history_trend": {f"2026-{m:02}-01": 368000 if m < 9 else 1900 for m in range(1, 13)}},
                        {"keyword": "aeo", "volume": 1900, "cpc": 7, "history_trend": {f"2026-{m:02}-01": 800 + 100 * m for m in range(1, 13)}}]
        got = category.searches(Fake(), ["Digital Twin", "running shoes", "aeo"])
        self.assertEqual((got["digital twin"]["peak"], got["digital twin"]["sources"]), (9900, 2))
        self.assertEqual((got["running shoes"]["peak"], got["running shoes"]["trend"]), (368000, "unclear"))
        self.assertEqual(got["aeo"]["trend"], "rising fast")


    def test_sellers_count_only_when_they_sell_that(self):
        class Google:
            def call(self, step, tool, body=None, query=None, headers=None, est=None):
                return {"output": {"results": [{"title": "Ten best", "url": "https://x.com", "snippet": "y"}]}} if "serp" in tool else None
        ask, said = category.llm.ask, {"lists": 3, "mostly_about": "Sales software", "belongs": False,
                                       "sellers": [{"name": n, "sells": "z", "fits": f} for n, f in (("Salesforce", True), ("salesforce", True), ("Tomorrow.io", False))]}
        try:
            category.llm.ask = lambda *a, **k: said
            c = category.check(Google(), [{"frame": "existing", "name": "footfall forecasting software", "searches_for": []}], False, product="An app")[0]
            self.assertEqual((c["sellers"], c["state"]), (["Salesforce"], "unknown"))  # one seller and no searches: nobody uses the name
            said["sellers"] = [{"name": f"S{i}", "sells": "z", "fits": True} for i in range(6)]
            c = category.check(Google(), [{"frame": "existing", "name": "sales forecasting software", "searches_for": []}], False, product="An app")[0]
            self.assertEqual(c["state"], "other")
        finally:
            category.llm.ask = ask

    def test_the_clients_name_never_leaves(self):
        sent = []

        class Spy:
            def call(self, step, tool, body=None, query=None, headers=None, est=None):
                sent.append(json.dumps([body, query]).lower())
        category.check(Spy(), [{"frame": "existing", "name": "tea subscription", "searches_for": ["acme tea", "Acme's tea club", "tea club"]},
                               {"frame": "narrower", "name": "Acme office tea", "searches_for": []}], True, never=("Acme", "Acme Tea"))
        self.assertTrue(sent and "tea club" in " ".join(sent))
        self.assertNotIn("acme", " ".join(sent))

    def test_a_popular_name_that_means_something_else(self):
        cands = [{"frame": "existing", "name": "sales forecasting software", "state": "other", "sellers": ["Salesforce"] * 9, "searches": 590},
                 {"frame": "narrower", "name": "footfall forecasting for cafes", "state": "unknown", "sellers": []}, {"frame": "new", "name": "street forecast", "state": "unknown"}]
        d = {"client": "", "product": "Footfall app", "categories": cands}
        self.assertEqual(F.best_category(d), 1)
        self.assertIn("mean something else", F.why_category(d))

    def test_which_name_and_why(self):
        def d(known, narrow, sellers=()):
            return {"client": "Olipop, Inc.", "product": "OLIPOP", "categories": [
                {"frame": "existing", "name": "prebiotic soda", "state": known, "sellers": list(sellers)}, {"frame": "narrower", "name": "fiber soda", "state": narrow, "mostly_about": "Fibre cables"}]}
        rivals = ["Poppi", "Culture Pop", "Wildwonder", "Zevia", "Spindrift"]
        gap = d("searched", "open", rivals + ["Olipop"])
        gap["categories"][1].update(sellers=["Olipop"], searches=1600, searched_as="fiber soda")
        self.assertEqual((F.best_category(gap), F.why_category(gap)), (1, "1,600 people a month search for “fiber soda”, and you're the only one we saw selling it."))
        for args, want, why in [(("searched", "quiet", rivals), 1, "5 companies already sell"), (("searched", "quiet", rivals + ["Olipop"]), 0, "beside 5 others"),
                                (("searched", "other", rivals), 0, "means something else to people (Fibre cables)"), (("searched", "quiet", rivals[:2]), 0, "few companies sell under it"),
                                (("unknown", "unknown", rivals[:2]), 1, "says what it is and who it's for")]:
            self.assertEqual(F.best_category(d(*args)), want, args)
            self.assertIn(why, F.why_category(d(*args)))


    def test_a_name_nobody_types_isnt_picked_over_one_they_do(self):
        d = {"client": "Fin", "product": "Fin", "categories": [
            {"frame": "existing", "name": "AI customer service agent", "searched_as": "ai customer service agent", "searches": 2900, "state": "searched", "sellers": ["Finley", "Ada", "Sierra", "Decagon", "Zendesk"]},
            {"frame": "narrower", "name": "AI agent for help desks", "searches": 0, "state": "quiet", "sellers": ["Zendesk"]}]}
        self.assertFalse(F.listed(d, d["categories"][0]))  # Finley isn't Fin
        self.assertEqual(F.best_category(d), 0)
        self.assertIn("2,900 people a month", F.why_category(d))
        d["categories"][1]["searches"] = 390
        self.assertEqual(F.best_category(d), 1)
        d["categories"][0]["sellers"].append("Fin by Intercom")
        self.assertTrue(F.listed(d, d["categories"][0]))


class Strategy(unittest.TestCase):
    def test_every_strategy_is_complete(self):
        self.assertEqual((len(S.GROUPS), len(S.PLAYS)), (4, 16))
        for p in S.PLAYS.values():
            self.assertIn(p["group"], S.GROUPS)
            self.assertTrue(p["fits"] and p["not_if"] and p["number"] and p["ask"])
        for a in S.ASKS.values():
            self.assertTrue(len(a["header"]) <= 12 and 2 <= len(a["options"]) <= 4)

    def test_nothing_is_advertised_before_someone_pays(self):
        for stage in S.STAGES[:2]:
            picks, hold = ids(stage=stage)
            self.assertEqual(picks[0], "test")
            self.assertIn("paid", hold)

    def test_dear_clicks_hold_back_ads_on_a_free_product(self):
        self.assertIn("paid", ids(audience="businesses", buying="starts free, then pays", ad_price=6.91)[1])
        self.assertNotIn("paid", ids(audience="businesses", buying="starts free, then pays", ad_price=0.4)[1])

    def test_which_comes_first(self):
        cases = {
            "online shop, people search": (dict(), ["paid", "search"]),
            "online shop, buyers don't return": (dict(trouble=S.TROUBLES[2]), ["keep", "paid"]),
            "online shop, visitors don't buy": (dict(trouble=S.TROUBLES[1]), ["search"]),
            "misunderstood": (dict(trouble=S.TROUBLES[3]), ["reposition", "paid"]),
            "just launched": (dict(stage=S.STAGES[2]), ["launch", "paid"]),
            "restaurant chain": (dict(place_bound=True, buying="buys in person"), ["local", "paid"]),
            "large software, searched": (dict(audience="businesses", buying="talks to sales"), ["accounts", "search"]),
            "large software, quiet": (dict(audience="businesses", buying="talks to sales", state="quiet", searches=390), ["accounts", "borrow"]),
            "small self-serve tool, quiet": (dict(audience="businesses", buying="starts free, then pays", state="quiet", searches=50), ["selfserve", "borrow", "teach"]),
            "large sale, nobody knows it": (dict(audience="businesses", buying="talks to sales", state="unknown", searches=0), ["teach", "accounts"]),
            "consumer product nobody knows": (dict(state="unknown", searches=0), ["teach", "borrow"]),
            "free to try, searched": (dict(audience="businesses", buying="starts free, then pays", ad_price=6.91), ["selfserve", "search"]),
            "crowded, bought weekly": (dict(repeat="regularly"), ["paid", "search", "brand"]),
        }
        for name, (kw, want) in cases.items():
            self.assertEqual(ids(**kw)[0][:len(want)], want, name)

    def test_an_open_category_is_treated_as_demand(self):
        self.assertEqual(ids(state="open", searches=1600, sellers=1), ids(state="searched", searches=1600, sellers=1))

    def test_ads_wait_when_few_search(self):
        for state in ("quiet", "unknown"):
            picks, hold = ids(state=state, searches=40, audience="businesses", buying="talks to sales")
            self.assertNotIn("paid", picks)
            self.assertIn("paid", hold)


class Conversation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        F.CLIENTS = Path(self.tmp.name)
        ev = lambda t, s="site": {"text": t, "status": s, **({"quote": t, "url": "https://acme.com/tea"} if s == "site" else {})}
        cat = lambda f, n, q, k, st: {"frame": f, "name": n, "searches_for": [n], "compared_with": "x", "why": "y", "searches": q, "searched_as": n, "trend": "steady",
                                      "ad_price": 1, "sellers": ["s"] * k, "lists": 3, "state": st}
        self.s = {"key": "acme/tea", "country": "us", "input": {"kind": "page"}, "pages": [], "notes": [], "answers": {}, "log": [], "signed": None, "cost": {"treg_usd": 0},
                  "draft": {"client": "Acme", "product": "Acme Tea", "offerings": [], "types": ["physical product"], "what": ev("Tea by post"), "users": ev("Tea drinkers"), "own_words": None,
                            "definitions": [{"angle": a, "text": f"Acme Tea is a tea club {a}.", "issues": [], "stranger": {"what": "a", "who": "b", "instead": "c", "unclear": [], "same": r, "missed": ""}}
                                            for a, r in (("does", "partly"), ("who", "yes"), ("replaces", "no"))],
                            "gives": ev("An address"), "gets": ev("Four teas"), "steps": [], "needs": [], "first_result": None, "limits": [], "conflicts": [], "used_today": ["Shops"],
                            "categories": [cat("existing", "tea subscription", 9000, 12, "searched"), cat("narrower", "tea subscription for offices", 20, 6, "quiet"), cat("new", "tea rounds", 0, 0, "unknown")],
                            "stage": ev("live with customers"), "buying": ev("buys online"), "price": ev("$12"), "audience": "consumers", "place_bound": False, "repeat": "regularly", "gaps": []}}

        self.fresh = json.loads(json.dumps(self.s["draft"]))

    def tearDown(self):
        self.tmp.cleanup()

    def test_rounds_from_draft_to_signature(self):
        s = self.s
        q = F.next_questions(s)
        self.assertEqual([x["field"] for x in q["questions"]], ["definition", "category", "trouble"])
        self.assertEqual(q["questions"][0]["options"][0]["label"], "By who uses it (Recommended)")  # the one a stranger understood
        self.assertEqual(q["questions"][1]["options"][0]["label"], "tea subscription for offices (Recommended)")  # others lead the wide name
        F.answer(s, "definition", "By what it does"); F.answer(s, "category", "2"); F.answer(s, "trouble", S.TROUBLES[2])
        self.assertEqual(s["answers"]["category"], "tea subscription for offices")
        self.assertIn("growth", s["answers"].get("group", "growth"))
        q = F.next_questions(s)
        self.assertEqual(q["questions"][0]["options"][0]["label"], "Growth (Recommended)")
        F.answer(s, "group", "Growth")
        q = F.next_questions(s)
        self.assertEqual(q["questions"][0]["options"][0]["label"], "Keep the customers you have (Recommended)")
        F.answer(s, "strategy", "Keep the customers you have (Recommended)")
        self.assertEqual([x["field"] for x in F.next_questions(s)["questions"]], ["come_back", "list", "price"])
        for f, v in (("come_back", "Few"), ("list", "Under 500"), ("price", "Under US$100")):
            F.answer(s, f, v)
        self.assertEqual(F.next_questions(s)["round"], "done")
        F.save(s)
        page = (F.CLIENTS / "acme/tea.md").read_text()
        for want in ("Draft, not signed yet", "Chosen: **Keep the customers you have**", "from the site"):
            self.assertIn(want, page)
        self.assertEqual(json.loads((F.CLIENTS / "acme/tea.json").read_text())["answers"]["strategy"], "keep")

    def test_question_shape(self):
        for q in F.next_questions(self.s)["questions"]:
            self.assertTrue(len(q["header"]) <= 12 and 2 <= len(q["options"]) <= 4 and q["question"].endswith("?"))

    def test_changing_group_drops_the_old_strategy(self):
        F.answer(self.s, "strategy", "paid"); self.assertEqual(self.s["answers"]["group"], "performance")
        F.answer(self.s, "group", "brand"); self.assertNotIn("strategy", self.s["answers"])

    def test_own_words_are_kept_and_checked(self):
        F.answer(self.s, "definition", "Acme Tea is a platform for tea.", check=False)
        self.assertEqual(self.s["answers"]["definition"], "Acme Tea is a platform for tea.")
        mine = [x for x in self.s["draft"]["definitions"] if x["angle"] == "yours"]
        self.assertEqual((len(mine), mine[0]["issues"]), (1, ["“platform” says little"]))
        self.assertIn("Acme Tea is a platform for tea.", F.render({**self.s, "updated": "2026-12-28", "strategy": S.recommend(F.facts_of(self.s))}))

    def test_a_site_that_sells_several_things_asks_which_one_first(self):
        s = self.s
        s["input"] = {"kind": "site", "text": "acme.com"}
        s["draft"]["offerings"] = [{"name": n, "what": "x"} for n in ("Tea", "Teapots", "Cups")]
        q = F.next_questions(s)
        self.assertEqual((q["round"], [o["label"] for o in q["questions"][0]["options"]]), ("which product", ["Acme Tea (Recommended)", "Teapots", "Cups"]))
        with self.assertRaises(SystemExit) as e:
            F.answer(s, "product", "Teapots")
        self.assertIn('start "acme.com" --client acme --product "Teapots"', str(e.exception))
        F.answer(s, "product", "Acme Tea (Recommended)")
        self.assertEqual(F.next_questions(s)["round"], "what it is")

    def test_corrections_and_answers_survive_a_second_look(self):
        s = self.s
        s["draft"]["gaps"] = [{"question": "Is it loose-leaf?", "why": "It decides who it's for.", "options": ["Yes", "No"]}]
        self.assertEqual([x["field"] for x in F.next_questions(s)["open"]], ["open1"])
        for f, v in (("users", "Offices"), ("limits", "No coffee; US only"), ("audience", "Businesses"), ("open1", "Yes, always"), ("category", "1")):
            F.answer(s, f, v)
        F.save(s)
        told, was = {}, (F.make_draft, F.ask_strangers, F.check_backing)
        try:
            F.make_draft = lambda pages, idea, notes, product, fresh: told.update(notes=notes) or json.loads(json.dumps({**self.fresh, "gaps": s["draft"]["gaps"]}))
            F.ask_strangers = F.check_backing = lambda d, fresh: None
            again = F.start("tea by post", notes="Offices only", check=False, key="acme/tea")
        finally:
            F.make_draft, F.ask_strangers, F.check_backing = was
        self.assertEqual((again["draft"]["users"]["text"], again["draft"]["users"]["status"], again["draft"]["audience"]), ("Offices", "you", "businesses"))
        self.assertEqual([x["text"] for x in again["draft"]["limits"]], ["No coffee", "US only"])
        self.assertEqual(again["answers"]["category"], "tea subscription")
        self.assertIn("Is it loose-leaf? Yes, always", F.render(again))
        for want in ("Offices only", "users: Offices", "Is it loose-leaf?: Yes, always"):
            self.assertIn(want, told["notes"])

    def test_trade_names_and_numbers_work_as_answers(self):
        self.s["draft"]["forms"] = [{"name": n, "how": "", "good": "", "bad": ""} for n in ("Daily text", "Phone app")]
        F.answer(self.s, "form", "2"); self.assertEqual(self.s["answers"]["form"], "Phone app")
        for said, want in (("SEO", "search"), ("performance marketing", "paid"), ("Retention", "keep"), ("affiliates", "borrow")):
            F.answer(self.s, "strategy", said); self.assertEqual(self.s["answers"]["strategy"], want)

    def test_unknown_values_are_refused(self):
        with self.assertRaises(SystemExit):
            F.answer(self.s, "defintion", "A tea club")
        with self.assertRaises(SystemExit):
            F.answer(self.s, "strategy", "go viral")
        with self.assertRaises(SystemExit):
            F.answer(self.s, "stage", "nearly there")


if __name__ == "__main__":
    unittest.main()
