---
name: nyt-article-style
description: >-
  Use when drafting, editing, or reviewing articles, case studies, research essays,
  web headlines, subheads, decks, ledes, nut grafs, chart captions, or editorial
  landing sections that need New York Times newsroom and Upshot craft, clean
  headline punctuation, neutral attribution, or copy-desk verification.
metadata:
  version: 1.0.0
---

# NYT Editorial & Article Style

Apply New York Times newsroom and *The Upshot* editorial craft, with strict web punctuation hygiene, so every headline, article, case study, and landing section reads like a finished front-page piece rather than a blog post or AI draft.

## When to Use

Use this skill for:
- Research articles, deep dives, empirical case studies, and explainer essays
- Website hero headlines, decks (subheadlines), section headings (`H1`–`H4`), and figure/table captions
- Copy-desk audits before staging or publishing any editorial page

Pair with sibling skills by role (do not duplicate their work):
- **Argument & proof:** Use `ogilvy-persuasion` for Big Idea selection, Electric-Clock facts, and voluntary honesty.
- **Voice polish:** Use `humanizer` as the final prose sweep to strip remaining AI phrasing.

Do not use this skill for raw API reference schemas, changelogs, or legal contracts.

---

## The Structural Recipe (Positive Contract)

### 1. Article & Case Study Architecture

Every article or case study follows this exact sequence:

1. **Single `H1` Headline (no full stops):** One crisp, sober, concrete line (typically 6–14 words). One `H1` per document.
2. **Deck / Subheadline (1–2 complete sentences):** Placed directly beneath the `H1`. Expands the headline with concrete scope or tension. Ends with normal terminal periods.
3. **Byline & Vintage Strip:** Author/team, publication date (`14 December 2026`), and data snapshot or vintage.
4. **Lede (Paragraph 1):**
   - *Hard-news / empirical piece:* State the concrete event, place, date, and core finding in 1–2 sentences (5 Ws, zero throat-clearing).
   - *Narrative / feature piece:* Open on one specific, verified scene or place (2–3 sentences max).
5. **Nut Graf (Paragraph 2, mandatory after a scene lede, BEFORE the first `H2`):** Answer three questions explicitly without repeating the lede's fact verbatim: *What is this piece actually about? Why does it matter now? What is the broader verified scale?*
6. **Body Sections with Scannable `H2` / `H3` Subheads:** Break prose every 3–5 short paragraphs (each paragraph 2–4 lines, roughly 35–75 words). Every subhead is a crisp 3–7 word newsroom beat (never generic `Overview`, `Background`, `Conclusion`, or formulaic `Why X...` / `Where Y stops...` AI templates).
7. **Graphics, Tables & *Upshot*-Style Captions:** Every figure or table carries a two-part caption:
   - *Lead line:* The exact takeaway in plain English (no throwaway `Figure 1:` or `Table 1:` prefix burying the point).
   - *Source line:* Named primary source + exact vintage date (e.g., `Source: National electricity market feeds and reservoir storage records, 13 December 2026.`).
8. **Earned Kicker (Closing Paragraph):** End on a sharp concrete implication, verified boundary, or forward watchpoint. Never summarize with `"In conclusion..."` or generic future-gazing.

### 2. Website Page Display Copy

- **`H1` Hero Headline:** Zero full stops. Present-tense or vivid declarative rhythm. Keep unit pairs glued with non-breaking spaces in HTML (`90%&nbsp;full`, `40&nbsp;°C`, `100&nbsp;MW`) so numbers never orphan across a line break.
- **Hero Lead (Deck):** 1–2 complete sentences with standard periods, naming the concrete receipt and who it serves.
- **Section `H2` / Card `H3`–`H4`:** Zero full stops. State the concrete point, not a category bucket.

---

## Copy-Desk Standards (Quick Reference)

| Element | Rule (NYT Craft + Clean Web Punctuation) | Example |
|---|---|---|
| **Headline full stops (`H1`–`H4`)** | **Zero trailing periods and zero two-sentence period breaks.** Link paired clauses with a semicolon, colon, or conjunction (`but`, `while`, `as`), or move the second sentence into the deck. | Bad: `Models stop at step one. Costs arrive later.`<br>Good: `Most risk models stop at step one, but the real cost arrives three steps later` |
| **Dashes (Zero-dash web rule)** | **Zero em-dashes (U+2014) and zero spaced en-dashes (U+2013 with spaces)** anywhere in headlines, decks, body copy, captions, titles, or metadata. Use commas, colons, semicolons, parentheses, or short sentences. (Tight en-dashes for numeric ranges like `2026–27` or `15–20%` are fine.) | Bad: `City reservoirs sat full [em-dash] yet evening prices tripled.`<br>Good: `City reservoirs sat full, yet evening prices tripled.` |
| **Attribution verbs** | Default to neutral verbs: `said`, `showed`, `recorded`, `reported`, `found`. Avoid editorialized verbs (`claimed`, `admitted`, `boasted`, `slammed`, `revealed`) unless strictly warranted. | Good: `Market operator data reported evening prices above $213/MWh.` |
| **Fact discipline** | **Never extrapolate unstated causes.** Every mechanism, number, or claim must come from the provided brief or verified source. Name gaps explicitly in plain terms. | Bad: inventing causes not in the brief.<br>Good: stating only the verified drivers plus the named data blind spot. |
| **Serial (Oxford) comma** | Follow clarity-first punctuation: stay consistent across a piece and include a serial comma whenever omitting it creates ambiguity in complex items. | `heat, still air, and overhead line limits` |
| **Numbers & dates** | Spell out narrative counts `one` through `nine`; use figures for `10` and above, and always use figures for measurements, percentages, currency, ages, scores, and dates (`5 GW`, `90.2%`, `$213/MWh`, `13 December 2026`). Avoid starting a sentence with a bare digit. | Good: `Three corridors hit heat limits; 343 metro suburbs saw line derating.` |
| **Subheads (`H2`/`H3`)** | 3–7 words, concrete nouns and active verbs, zero full stops, zero formulaic `Why X...` / `Where Y stops...` symmetry. | Good: `Stagnant air over full dams` / `The distribution blind spot` |
| **Captions** | Takeaway first, `Source:` + date second. Never start with `Figure 1:` or `Table 1:` followed by a wall of text. | Good: `Evening prices tripled past $213/MWh while city reservoirs sat 90.2% full. Source: Market operator and bureau storage records, 13 December 2026.` |

---

## Hard Red Flags & Rationalization Traps

| Excuse to break the rule | Copy-desk reality |
|---|---|
| "The brief asked for two punchy short sentences in the headline." | Keep the two-beat contrast, drop the full stops. A semicolon, colon, or `, but` delivers the same punch without halting the reader's eye. |
| "I'll add a bit of logical domain context to smooth the paragraph." | Adding an unverified cause contaminates an empirical report. If it is not in the receipt, cut it or flag it as unknown. |
| "Starting the caption with `Table 1:` is standard academic style." | This is NYT/Upshot editorial style, not a journal appendix. Lead with what the reader should notice, then cite the source and date. |
| "A scene lede can jump straight into the first `H2` section." | Without a Nut Graf before the first `H2`, busy readers never learn why the anecdote matters at scale before they bounce. |
| "Em-dashes feel journalistic like print columns." | On the web, em-dashes are a top AI tell and clutter scannable copy. Use clean colons, semicolons, commas, or two crisp sentences. |

---

## Before/After Micro-Example

**Before (baseline draft):**
> `# Your map stops at the postcode. The road doesn't.`
> `## Why postcode scoring hides correlated loss for insurers and lenders`
> `*Table 1: Road-network dependency in San Remo [em-dash] showing 1,700 residents vs. 13,796 island residents.*`

**After (NYT editorial pass):**
> `# Postcode maps end at San Remo, while one road carries 13,796 island residents`
> `## One coastal bottleneck, 13,796 linked households`
> `One single-lane approach turns a 1,700-resident mainland town into the sole lifeline for 13,796 Phillip Island residents. Source: Public federal road network data, 13 December 2026.`

---

## Mandatory Copy-Desk Verification

Before declaring any article, case study, or editorial HTML page done, run the bundled linter from this skill directory through Node:

```bash
node scripts/check_nyt_style.mjs <path-to-file-or-dir>
```

The script fails on:
- Any full stop (trailing or two-sentence) in `H1`–`H4` headings (Markdown or HTML)
- Duplicate `H1` headings in a single file
- Any em-dash (U+2014), spaced en-dash (U+2013 with spaces), or `&mdash;` entity
- Throwaway `Figure N:` / `Table N:` caption prefixes

It also warns on overly long paragraphs (`> 95` words), wordy headings (`> 11` words), editorialized attribution verbs, and unguarded unit pairs in HTML headings (such as `90% full` or `40 °C` without `&nbsp;`). Fix every error and review every warning before shipping.
