"""Which kind of customer comes first? Six checks, each shown with the figure behind it. No web and no Claude here.

The first check is a gate: if a stated fact shows the product can't do their job, they're out. The rest score 2, 1 or 0. Customers you
already have, and a reason for them to switch, count double: a sale says more than any estimate, and without a reason to
switch nobody does. The cut-offs are rules of thumb.
"""
from __future__ import annotations

import re

CHECKS = {"job": "It does their job now", "edge": "They'd pick you", "buying": "They already buy this", "yours": "You've sold to them",
          "enough": "There are enough of them", "findable": "You can find them"}
WEIGHT = {"yours": 2, "edge": 2}
MARK = {2: "yes", 1: "partly", 0: "no", None: "not known"}
TELLING = ("yours", "buying", "edge", "findable", "enough", "job")  # the order we'd give reasons in


def level(x, high, low):
    return None if x is None else 2 if x >= high else 1 if x >= low else 0


def buying(named: int, in_all: int, kinds: int, sellers: int, read: int) -> int:
    """Named customers are the best proof. A kind passes with its fair share of them or, when few are named at all, when half the sellers serve it."""
    if in_all >= 20:
        return 2 if named >= max(5, in_all / kinds) else 1 if named >= 3 or sellers / read >= 0.5 else 0
    return level(sellers / read if read else 0, 0.5, 0.2)


def sold(mine: int, in_all: int) -> int:
    """Three or more of your customers, and at least a quarter of those you name. Two are a pattern only when they're most of them."""
    return 2 if mine >= 3 and mine >= in_all / 4 or mine >= 2 and mine > in_all / 2 else 1 if mine else 0


def plain(name: str) -> str:
    """A customer whose name is hidden reads as a description, so it starts with a small letter: 'a coffee chain with 40 shops'."""
    return re.sub(r"^(A|An|One|The)(?= [a-z0-9])", lambda m: m.group().lower(), name)


def findable(sizes: dict) -> tuple[int, int, str]:
    """How many of those we checked could use it, in the sizes worth selling to: there are no large independent cafes, and that doesn't make the small ones hard to find."""
    good = [b for b, s in sizes.items() if s["checked"] >= 5 and s["fit"] / s["checked"] >= 0.4]
    use = good or list(sizes)
    words = [{"mid": "mid-sized"}.get(b, b) for b in good] if 0 < len(good) < len(sizes) else []
    return sum(sizes[b]["checked"] for b in use), sum(sizes[b]["fit"] for b in use), " and ".join(words) + " " * bool(words)


def company_marks(k: dict, read: int, country: str, site_read: bool, in_all: int = 0, kinds: int = 1, yours: int = 0) -> dict:
    sellers, named, mine = len(k["sellers"]), len(k["named"]), k["yours"]
    checked, fit, which = findable(k["sizes"])
    return {
        "job": [level(k["does"], 3, 1), k["does_why"]],
        "edge": [k["edge"], k["edge_why"]],
        "buying": [buying(named, in_all, kinds, sellers, read),
                   f"{sellers} of the {read} sellers we read serve them" + (f", and {named} of the {in_all} customers they name are this kind" if named and in_all else "")],
        "yours": [sold(len(mine), yours) if site_read or mine else None,
                  f"{len(mine)} of the {yours} customers on your site: {', '.join(map(plain, mine[:4]))}" if mine else "none on your site" if site_read else "we couldn't read your site"],
        "enough": [level(k["likely"], 1000, 100), "not counted" if k["likely"] is None else f"about {k['likely']:,} companies{(' in the ' if country.startswith('United') else ' in ') + country if country else ''} could use it"],
        "findable": [level(fit / checked, 0.7, 0.4) if checked >= 5 else None, f"{fit} of the {checked} {which}companies we checked could use it" if checked else "not checked"],
    }


def people_marks(k: dict, heard: int, own_heard: int, scale: float) -> dict:
    share = k["n"] / heard if heard else 0
    place, there = (k["places"] or [["", 0]])[0]
    return {
        "job": [level(k["does"], 3, 1), k["does_why"]],
        "edge": [k["edge"], k["edge_why"]],
        "buying": [level(share, 0.25, 0.1), f"{k['n']} of the {heard} buyers we read ({share:.0%})"],
        "yours": [level(k["own"] / own_heard, 0.25, 0.1) if own_heard >= 10 else None,
                  f"{k['own']} of the {own_heard} reviewers of your own product" if own_heard >= 10 else "too few reviews of your own product"],
        "enough": [level(k.get("searches"), 5000 * scale, 500 * scale), "no phrase that only they would search for" if k.get("searches") is None else
                   f"{k['searches']:,} searches a month for “{k['searched_as']}”" if k["searches"] >= 10 else "hardly any searches in their words"],
        "findable": [level(there, 10, 3), f"{there} of them talk{'s' * (there == 1)} in {place}" if there else "no place where they gather turned up"],
    }


def rank(kinds: list[dict]) -> list[dict]:
    for k in kinds:
        k["out"] = k["marks"]["job"][0] == 0
        k["score"] = sum(WEIGHT.get(c, 1) * (m or 0) for c, (m, _) in k["marks"].items()) + (2 if k.get("said_best") else 0)  # their word beats their website
    kinds.sort(key=lambda k: (k["out"], -k["score"], -(k["marks"]["edge"][0] or 0), -k["weight"]))  # a tie goes to the ones with more reason to pick you
    return kinds


def why(k: dict) -> str:
    """The two or three strongest reasons, as sentences."""
    good = [k["marks"][c][1].rstrip(".") for c in TELLING if k["marks"][c][0] == 2][:3]
    return " ".join(f"{g[0].upper()}{g[1:]}." for g in good) or "Nothing stands out, so treat it as a bet."


def close(first: dict, kinds: list[dict]) -> list[str]:
    """The kinds within two points of the first: one double check judged a step differently, and they'd be level."""
    return [k["name"] for k in kinds if k is not first and not k["out"] and k["score"] >= first["score"] - 2]


def instead(first: dict, other: dict) -> str:
    """What the runner-up does better."""
    better = [c for c in TELLING if (other["marks"][c][0] or 0) > (first["marks"][c][0] or 0)]
    return "; ".join(f"“{CHECKS[c].lower()}” ({other['marks'][c][1].rstrip('.')})" for c in better[:2])
