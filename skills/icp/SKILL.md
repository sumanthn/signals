---
name: icp
description: >-
  Use when someone wants to decide who to sell to first, once stage 1.1 has settled what the product
  is: their ideal customer profile (ICP), target audience, best-fit customers, first segment or
  beachhead. Works for selling to companies and to consumers. Finds who already buys things like this
  from anyone, sorts them into kinds, puts the kinds in order with six checks, describes the first one
  so it can be picked out from public data, tests that description on companies or people it hasn't
  seen, asks only what the user knows, and saves one signed page. Also use for "who is our customer",
  "which industry should we target" or "who should the ads talk to". Not for lists of named people
  (leads-finder, market-mapper) or for writing copy.
metadata:
  version: 1.0.0
---

# Stage 2: who to sell to first

At the end the user has signed one page that names one kind of customer, says how to recognise them from public data, when they're ready to buy, whom to turn away and who decides. The finders, the ads and the later stages all read it, so a vague page here wastes money everywhere after it.

The engine in `engines/icp/` reads, counts and tests. You do the thinking with the user. Run commands from the repository root.

## The session

1. **Check that stage 1.1 exists.** This starts from its page. List `clients/*/` if you're not sure of the key. If there's no page, run the `foundation` skill first. If the page isn't signed, say so, and carry on if they want to.

2. **Say the cost, then look.**

   ```bash
   python3 engines/icp/icp.py start <client>/<product>
   ```

   Companies: about US$0.14 on treg and five to seven minutes. Consumers: about US$0.05 and two to three minutes. Both add some Claude use. Run it in the background and tell them what it's doing.

   - `--side companies` or `--side people` when both buy it. Ask which one brings in the money, then do the other as its own page if they want it.
   - `--market "..."` when the name from 1.1 is too new or too narrow for anyone to have bought. Use the commoner name buyers know.
   - `--place "Leeds"` for something people visit.

3. **Show what it found, then stop and listen.** In one short message give:
   - the kinds of customer it found, in order, with the one figure that matters most for each
   - the one it suggests, why, and what the runner-up does better
   - how the test went, in plain numbers: how many real customers it let in, and how many of the others
   - anything marked "our guess"

   Ask what looks wrong, and end your turn there. The user knows things no website shows: who pays on time, who leaves, who they like working with.

4. **Ask the rounds.** Run `next <key>`, pass its questions to AskUserQuestion without the `field` and `why` parts, and record each answer with `set <key> <field>="<answer>"`. `set` prints the next round. The recommended option is first. Repeat until the round is `done`. Choosing another kind describes and tests that one, which takes a minute.

5. **Correct the description in their words.**

   ```bash
   python3 engines/icp/icp.py set <key> must="Runs 20 or more sites; Leases them; Opened one this year"
   ```

   For companies, this tests the new description straight away. Tell them whether it did better. The retest uses the same companies each time, so after two or three corrections the figures flatter the description. Say so.

6. **Sign it.** Show the page (`show <key>`), ask whether they'd build a list from it on Monday, and run `sign <key> --by "<initials>"`. It refuses while a question is open. Any later change clears the signature.

7. **Hand over.** `brief <key>` prints what the next step needs: for companies, a lead finder command that's ready to run, and the LinkedIn filters; for consumers, search words, communities and a line for `influencer-finder`. Say what a list would cost before making one.

## Thinking with them

- One kind first. If they want three, ask which one they'd keep if they could serve only one this quarter. The others stay on the page.
- Look at everyone who sells in the category, never at one competitor's customers.
- Ask who their best customers are before asking who they'd like. Best means they paid, stayed and got the result, not that they're famous.
- Every must-have has to be something you could check without asking the customer. "Cares about quality" can't be checked. "Has more than 20 sites" can.
- "Whom should we turn away?" often gets a sharper answer than "who is ideal?" Ask it, and use their reasons.
- If the first kind barely beats the second, say so. A close call is the user's to make.
- If the page says nothing gives them a reason to pick you, stop there. Ask what customers say when asked why they chose them over the usual option. If they have a true answer, add it to what the customer gets on the stage 1.1 page (`python3 engines/foundation/foundation.py set <key> gets="..."`) and run `start` again. If they don't, the offer needs work before the ads do.
- If the test shut out real customers, loosen the must-have it names before spending anything on leads, and don't explain the result away.
- If it let nearly everyone in, industry and size are doing the sorting. That's fine: use the signs they're ready to decide whom to write to first. Don't tighten the must-haves just to be choosy. When we tried it on three products, it let in five of 20 real customers, where the looser version let in 15.
- If most of them are tiny businesses, such as cafes, salons or trades, say that LinkedIn misses many of them. The brief points to Google Maps, and none of our finders reads it yet.
- A marketplace has two sides. Start with the one that pays, and say that the other side needs its own page.
- If they have no customers yet, everything here is borrowed from other sellers' customers. Say that, and make the first ten conversations the real test.

## What `set` accepts

| Field | Value |
|---|---|
| `best` | One of the kinds, or who their best customers are in their own words. It moves that kind up |
| `type` | The kind to go after first: its name or its number |
| `size` | small, mid or large (companies only) |
| `avoid` | Whom to turn away, separated by semicolons. The ones listed keep their reasons |
| `room` | How many new customers they can take on in 90 days |
| `proof` | What proof they can show |
| `one_line`, `must`, `signs`, `today`, `worries`, `meet` | Corrections in their words, separated by semicolons |
| `titles` | The job titles to look for, separated by semicolons |

## Rules

- Never state a guess as a fact. Keep the page's marks: a source, "you said" or "our guess". "(not in the quotes: ...)" means that part of the line isn't backed.
- The counts are estimates. LinkedIn's totals include companies that don't fit, "so, in all" multiplies them by the share of a small sample that could use it, and people who write reviews aren't typical of all buyers.
- Never name a person. The page is about kinds of customer.
- Never sort people by health, religion, race, sexuality, politics or income for targeting. If buyers give a health reason themselves, it can shape the message, but ad platforms don't allow targeting by it.
- `clients/` is private and ignored by Git. Never commit it or paste it outside this machine.
