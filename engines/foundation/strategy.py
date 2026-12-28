"""Which strategy comes first? Sixteen of them, in four groups, live in strategies.json.

`recommend` turns the facts of stage 1.1 into up to three strategies in order, each with its reason,
and says which ones to hold back on. The rules are plain and tested; the user always has the last word.
"""
from __future__ import annotations

import json
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent / "strategies.json").read_text())
GROUPS = {g["id"]: g for g in DATA["groups"]}
PLAYS = {p["id"]: p for p in DATA["plays"]}
ASKS = DATA["asks"]

STAGES = ["idea", "prototype", "launched, few customers", "live with customers"]
BUYING = ["buys online", "starts free, then pays", "talks to sales", "buys in person", "buys through others"]
DEAR = 3.0  # US$ a click above which ads rarely pay back on something that starts free. Our rule of thumb.
TROUBLES = ["Not enough people know about it", "They look but don't buy", "They buy once or cancel early", "They misunderstand what it is"]


def cap(s: str) -> str:
    return s[0].upper() + s[1:]


def recommend(f: dict) -> dict:
    """f: stage, state (searched/open/quiet/unknown/None), searches, term, buying, audience, place_bound, repeat, sellers, trouble, price, ad_price."""
    picks, hold = [], []

    def add(i: str, why: str):
        if i not in [p["id"] for p in picks]:
            picks.append({"id": i, "why": why})

    def wait(i: str, why: str):
        if i not in [p["id"] for p in picks + hold]:
            hold.append({"id": i, "why": why})

    stage, state, trouble = f.get("stage"), f.get("state"), f.get("trouble")
    business = f.get("audience") != "consumers"
    big = f.get("buying") == "talks to sales" or str(f.get("price", "")).startswith(("US$1,000 to 10,000", "Over US$10,000"))
    # writing to buyers one by one only pays when each sale is worth it
    small = not big and f.get("buying") in ("buys online", "starts free, then pays", "buys in person")
    free, click = f.get("buying") == "starts free, then pays", f.get("ad_price") or 0
    n, term = f.get("searches"), f.get("term") or "it"
    looked = f"about {n or 0:,} people a month search for “{term}”"
    few = f"only {looked}" if n else f"hardly anyone searches for “{term}”"

    if stage in ("idea", "prototype"):
        add("test", "Nobody has paid for it yet, so find out whether anyone will before spending on marketing.")
        if business:
            add("accounts", "Ten buyers you talk to yourself will teach you more than a campaign.")
        else:
            add("borrow", "One person your buyers already trust can show it to them cheaply.")
        wait("paid", "Ads before anyone has paid buy visits, and don't tell you why people leave.")
        wait("brand", "There's no point being remembered for something that may still change.")
        return {"picks": picks, "hold": hold}

    if trouble == TROUBLES[2]:
        add("keep", "Customers leave after one purchase, so new ones would leak away too. Fix that first.")
    if trouble == TROUBLES[3]:
        add("reposition", "People take it for something else, and more reach would spread the wrong idea.")
    if stage == "launched, few customers":
        add("launch", "It's ready and has few customers, so the first job is a small group who pay and stay.")
    if f.get("place_bound"):
        add("local", "Customers have to come to a place, so work branch by branch.")

    if state in ("searched", "open"):
        if big:
            add("accounts", "Each sale is large, so go to the companies most likely to buy.")
            add("search", f"{cap(looked)}, so be found when they do.")
        elif trouble == TROUBLES[1]:
            add("search", f"{cap(looked)}. They look and don't buy, so fix the page before buying more visits.")
            wait("paid", "Visitors already leave without buying, and ads would only bring more of them.")
        elif free:
            add("selfserve", "It can be tried free, so let the product do the selling. Help new users to a first useful result quickly.")
            add("search", f"{cap(looked)}, so be found when they do.")
            if click >= DEAR:
                wait("paid", f"A click costs about US${click:.2f}, and most people who click will only try it free.")
        else:
            add("paid", f"{cap(looked)}, so there's demand to buy, if the margin covers the ads." + (f" A click costs about US${click:.2f}." if click >= 0.5 else ""))
            add("search", "The same searches can bring customers without paying for each click.")
    elif state == "quiet":
        if business and not small:
            add("accounts", f"Companies already sell this, but {few}. Go to the buyers directly.")
            add("borrow", "Partners and trade press already reach the few people who need it.")
        elif business:
            if free:
                add("selfserve", "It can be tried free, so the quickest proof is a new user getting something useful on day one.")
            add("borrow", f"Others sell this, but {few}. Get into the tools, lists and communities your buyers already use.")
            add("teach", "Show the job being done, so people who don't search for it still find it.")
            wait("accounts", "Each sale starts small, so writing to buyers one by one costs more than it brings. Keep that for the large ones.")
        else:
            add("borrow", f"Others sell it, but {few}. Use people your buyers already follow.")
        wait("paid", f"Search ads would run out of searches: {few}.")
    elif state == "unknown":
        add("teach", f"{cap(few)}, so people first need to learn that it exists.")
        if business and not small:
            add("accounts", "Meanwhile, take it straight to the buyers who feel the problem most.")
        else:
            add("borrow", "Meanwhile, let someone they trust show it to them.")
        wait("paid", f"There's no demand to buy yet: {few}.")
        wait("category", "Try a name people already know first. Teaching a new one takes a year or more.")

    if free:
        add("selfserve", "It can be tried free, so help new users to a first useful result quickly.")
    if stage == "live with customers" and f.get("repeat") == "regularly":
        if (f.get("sellers") or 0) >= 5:
            add("brand", "People buy it regularly and many companies sell it, so being remembered pays off.")
        add("refer", "Regular customers are the cheapest way to reach people like them.")
    if stage == "launched, few customers":
        wait("brand", "With few customers there's little proof to repeat. Come back to it later.")
    if not picks:
        add("launch", "Not enough is known to choose, and a small launch finds out the most.")
    return {"picks": picks[:3], "hold": [h for h in hold if h["id"] not in [p["id"] for p in picks[:3]]][:2]}


def table() -> str:
    out = []
    for g in DATA["groups"]:
        out.append(f"\n{g['name'].upper()}: {g['plain']}. {g['when']}.")
        for p in DATA["plays"]:
            if p["group"] == g["id"]:
                out.append(f"  {p['id']:<11}{p['name']} ({p['trade']})\n{'':13}fits when: {p['fits']}\n{'':13}not if:    {p['not_if']}\n"
                           f"{'':13}watch:     {p['number']}\n{'':13}asks:      {', '.join(ASKS[a]['header'].lower() for a in p['ask'])}")
    return "\n".join(out).strip()
