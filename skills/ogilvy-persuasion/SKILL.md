---
name: ogilvy-persuasion
description: >-
  Use when writing, rewriting, or auditing website pages, landing pages, product pages,
  articles, research essays, case studies, decks, or marketing emails that need David Ogilvy's
  persuasion principles, concrete factual proof, headline discipline, voluntary honesty,
  plain English, and pre-publish quality checks.
metadata:
  version: 1.0.0
---

# Ogilvy Persuasion & Editorial Craft

Write copy that respects an intelligent reader, proves every claim with concrete facts, and earns trust through radical honesty. Never write clever slogans, corporate fluff, or generic AI prose.

## Core Principles (First-Principles Foundation)

### David Ogilvy's 10 Laws
1. **Respect the reader's intelligence:** *"The consumer isn't a moron. She is your wife."* Write as an informed peer speaking across a table. Never talk down, never hype, never manipulate.
2. **Excavate before writing (The 3-Week Research Rule):** Persuasion is dug out of real product data, engineering specs, dates, and verified outcomes. Never invent copy before gathering the real numbers.
3. **Spend 80% of effort on the headline:** Five times as many people read the headline as read the body. Lead with a concrete truth, specific benefit, or sharp tension, never a vague category label or insider acronym. Never put a full stop (period) at the end of a headline or break a headline into two period-terminated sentences (Ogilvy + NYT rule: periods stop the eye; join paired thoughts with a conjunction, semicolon, or colon instead).
4. **The "Electric Clock" Rule (Facts Over Fluff):** One astonishing, verifiable specific (*"At 60 miles an hour the loudest noise in this new Rolls-Royce comes from the electric clock"*) beats ten adjectives. Cut empty praise (*revolutionary, seamless, best-in-class, cutting-edge, world-leading*).
5. **Demonstrate through stacked proof:** People engage emotionally and justify with logic. Stack verified numbers, real examples, and observable mechanics so the reader reaches the conclusion on their own.
6. **Voluntary honesty multiplies belief:** Openly admitting a real limit, a miss, or what is still unknown makes every positive claim twice as credible.
7. **One Big Idea per piece:** Clever layout cannot save a dull idea. Every page or article needs one central insight that genuinely changes how the reader sees the problem.
8. **Write the way you talk (*How to Write*, 1982):** Short words, short sentences, short paragraphs. Kill pretentious corporate jargon (*leverage, optimize, reconceptualize, synergy, holistic, ecosystem* used lazily).
9. **Sell the concrete outcome, not internal machinery:** Lead with what changes for the reader (what risk they catch, what cost they avoid, what decision they can defend), not internal codenames or sub-brand clutter.
10. **Make captions, subheads, and CTAs do real work:** Captions and subheads are read roughly twice as often as body paragraphs; every one should carry a real fact or clear takeaway. End with one specific, low-friction next step.

### Complementary Craft Folded In
- **Awareness Matching (Eugene Schwartz):** Meet the reader where they actually start. Never open a headline or top section with internal acronyms or mathematical notation before anchoring the real-world problem in plain English.
- **Plain-English Hygiene (George Orwell):** Never use a long word where a short one works. Cut any word that can be cut. Prefer active verbs over passive hedging. Never use technical jargon when an everyday phrase says the exact same thing with equal precision.
- **Zero AI Tells (paired with `humanizer` and `nyt-article-style`):** Strictly ban *"It's not X, it's Y"* reveals, *"No X, no Y, no Z"* triads, filler throat-clearing (*"In today's fast-paced world..."*, *"At its core..."*), **all em-dashes (U+2014) and spaced en-dashes (U+2013 with spaces)**, mechanical bold-label lists, one-line dramatic closers, and inflated closing platitudes. Pair with `nyt-article-style` for newsroom headline punctuation, lede/nut-graf structure, Upshot-style captions, and automated copy-desk linting.

---

## 5-Step Execution Workflow

Run these steps in order whenever drafting or revising a website page or article:

### Step 1: Excavate the Facts (Before Writing Any Copy)
- Inspect the underlying product data, research docs, benchmarks, dates, or source code first.
- List **3 to 5 "Electric Clock" facts**: hyper-specific, verifiable details that make a skeptical expert pause (*real dates, exact counts, surprising contrasts, verified misses*).
- Identify **what the product does NOT do or does NOT know yet** (the voluntary honesty anchor).

### Step 2: Lock the Big Idea & Test 3 Headline Candidates
- State the **One Big Idea** in a single plain-English sentence.
- Draft **3 distinct headline options** before choosing one:
  1. **The Contrast / Tension Headline:** Exposes what conventional tools miss vs. what actually happens.
  2. **The Specific-Fact ("Electric Clock") Headline:** Leads directly with an astonishing verified receipt.
  3. **The Direct-Outcome Headline:** States clearly what the reader gets or avoids.
- Reject any headline containing unexplained jargon, vague abstractions, or empty adjectives.

### Step 3: Structure for Scannable Proof
- **Website pages:** Above the fold must deliver Headline + Electric-Clock Lead + Concrete Example/Visual + One Primary CTA + Stacked Proof Ledger (cleanly readable without a wall of prose).
- **Articles / Essays:** Open with a concrete scene, date, or paradox (never a textbook definition). Make every `H2`/`H3` subhead tell the narrative arc on its own so a skimmer gets the entire argument from subheads alone.
- **Captions & tables:** Never write throwaway labels (*"Figure 1: Overview"*). Put the real finding right in the caption.

### Step 4: Plain-English, Short-Rhythm & Humanizer Pass
- Run a full `humanizer` pass over every section (including headings, `<title>`, `<meta>`, footers, and UI strings).
- Cut unnecessary adjectives and adverbs.
- Break long multi-clause sentences into crisp, natural rhythm.
- Replace internal acronyms/codenames on public-facing headlines with plain human language (keep exact technical receipts in proof blocks, tables, or footnotes where experts look for them).
- Keep punctuation clean: **zero em-dashes (U+2014) and zero spaced en-dashes (U+2013 with spaces)** anywhere (replace with periods, commas, colons, or parentheses); **zero full stops in `<h1>`–`<h4>` headings** (no trailing periods and no two-sentence period breaks; use a conjunction, semicolon, or colon if linking two ideas); no trailing periods on tags or short noun fragments; normal periods on complete body and subheadline sentences.
- Read every key paragraph aloud. Rewrite any phrase you wouldn't actually say to a sharp colleague across a table.

### Step 5: Mandatory Pre-Publish Checklist Gate (Non-Negotiable)
Before finalizing **any website page or article**, read and run the full pass/fail gate in:
- [Pre-Publish Page & Article Checklist](./references/PAGE-AND-ARTICLE-CHECKLIST.md)

Every item in the applicable checklist section (**Universal Gate** + **Website Page Gate** or **Article Gate**) must **PASS** (or explicitly flag a documented blocker/missing receipt to the user) before publishing or declaring copy done.
