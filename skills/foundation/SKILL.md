---
name: foundation
description: >-
  Use when someone wants to work out what a product, service or idea is before marketing it, starting
  from a website, one web page, a file of notes or an idea in a sentence. Runs stage 1.1 of the
  foundation with them: drafts what it is and how it works with a quote behind each fact, checks which
  category buyers look for, asks only what's missing, helps them choose between 16 strategies
  (go-to-market, performance, brand, growth), and saves one signed client page. Also use when they ask
  "what are we selling", "which marketing strategy should come first", "performance or growth?", or want
  a positioning start for a new client. Not for finding buyers or writing copy.
metadata:
  version: 1.0.0
---

# Foundation, stage 1.1: what is the product?

At the end the user has signed one page that says what the thing is in words a stranger understands, which category buyers will put it in, and which strategy comes first. Every later stage and every campaign reads that page, so a mistake here gets repeated everywhere.

The engine in `engines/foundation/` reads, measures and remembers. You do the thinking with the user. Run commands from the repository root.

## The session

1. **Get one thing to start from.** A website, a page, a file or an idea in a sentence. If they gave one, don't ask for anything else yet. Look first.

2. **Say the cost, then draft.** About US$0.02 on treg plus some Claude use, and about a minute.

   ```bash
   python3 engines/foundation/foundation.py start "<what they gave>"
   ```

   Add `--country au` when they sell outside the US, `--notes "..."` for anything they've told you, `--product "..."` when they've named one of several, and `--direct` if the site's address mustn't go to a third-party page reader. The last line on stderr gives the client key, such as `acme/tea`.

3. **Settle which product.** Run `next <key>`. If the round is `which product`, ask that question on its own. A different choice needs its own page, and `set` prints the command for it.

4. **Show the draft, then stop and listen.** In one short message give:
   - the plain definition, and what a stranger took it to mean if they got it wrong
   - what the customer gives and what they get back
   - the suggested category, with its searches and how many companies sell it
   - anything the pages contradict, and anything marked "our guess"
   - for an idea: the three forms it could take, the riskiest belief and the test for this week

   Then ask what's wrong or missing, along with the questions under `open`. End your turn there. This is where they think, so don't put a dialog in front of it.

5. **Record what they say**, in their words.

   ```bash
   python3 engines/foundation/foundation.py set <key> users="cafe owners with one or two shops" open1="From door sensors we fit"
   ```

   If it changes what the thing is, run `again <key> --notes "..."`. It drafts afresh with their notes and keeps every answer.

6. **Ask the rounds.** Run `next <key>`, pass its questions to AskUserQuestion without the `field`, `why` and `open` parts, and record each answer with `set <key> <field>="<answer>"`. `set` prints the next round. The recommended option is first. Repeat until the round is `done`: what it is, which strategy, the first move, then the three facts that strategy needs.

7. **Sign it.** Show the finished page (`show <key>`), ask whether they'd put their name to it, and run `sign <key> --by "<initials>"`. It refuses while a question is open. Any later change clears the signature.

8. **Say what comes next.** Who to sell to first, with the `icp` skill. Pains, the offer, the difference and the value sentence (1.5, 1.2, 1.3 and 1.4) come after it, because each of them has to belong to someone. The plan is in `research/virtual-agency/foundation-plan.md`.

## Thinking with them

- Bring versions to react to. "Which of these three is least wrong?" gets further than "describe your product".
- Ask what people did. Someone who paid, or uses it every week, counts for more than someone who said they liked it.
- Push once on a vague answer. "Small businesses" becomes "which ones bought last month?" If it's still vague, record it and mark it as a guess.
- Show them the stranger's reading. "Someone who read only this thought it was a rota app" settles arguments about wording.
- Prefer a category people already know, narrowed to the buyers they serve best. A new name takes a year or more to teach.
- Look at everyone who sells in the category. Never build the picture from one competitor.
- Recommend a strategy even when they haven't named one, and give the reason in a sentence. If they choose another, record theirs and tell them the one thing that would make it fail (the `not if` line in `strategies`).
- Watch for an answer that rules the strategy out. If someone has already paid, there's nothing left to test. If they can't name ten buyers, a launch is early. Say so, and offer to change it.
- If they ask for "performance" or "growth" without knowing which kind, show the four strategies in that group and when each fits.

## What `set` accepts

| Field | Value |
|---|---|
| `product`, `definition`, `category`, `form` | One of the options, its number, or their own words. Their own wording gets the same jargon and stranger checks as ours |
| `stage` | idea; prototype; launched, few customers; live with customers |
| `trouble` | What's holding sales back: one of the options |
| `group`, `strategy` | An id, a name or a trade name, such as `growth`, `keep` or `SEO` |
| `what`, `users`, `own_words`, `gives`, `gets`, `first_result`, `buying`, `price` | A correction in their words |
| `steps`, `needs`, `limits`, `used_today` | Several at once, separated by semicolons |
| `audience`, `repeat`, `place_bound` | businesses, consumers or both; once, now and then or regularly; yes or no |
| `open1` to `open3` | Answers to what the pages didn't say |
| The three facts a strategy needs | Named in `field` by `next` |

## Rules

- Never state a guess as a fact. The page marks each one "from the site", "you said" or "our guess"; keep those marks when you talk about it. "(not in the quotes: ...)" means the site backs only part of the line, so ask about the rest.
- Search counts are estimates from two services, and the seller count is what one page of Google results shows. Say so if a decision hangs on them.
- Don't move on to pains, offers or copy until the page is signed, unless they ask to.
- `clients/` is private and ignored by Git. Never commit it or paste it outside this machine.
