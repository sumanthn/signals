---
name: humanizer
description: >-
  Use as the final prose pass on any page, article, story, email, report, README or UI copy
  to remove the patterns that make text read as machine-written: inflated significance,
  promotional adjectives, corporate verbs, "it's not X, it's Y" reveals, reflexive triads,
  throat-clearing openers, tidy closers, stacked hedges, vague attribution, em-dashes and
  mechanical bold-label lists. Pairs with ogilvy-persuasion and nyt-article-style.
metadata:
  version: 1.0.0
---

# Humanizer

The last pass before anything is published. It changes how the text sounds, never what it says. `ogilvy-persuasion` decides the argument and the facts; `nyt-article-style` sets the structure and the copy-desk rules; this pass removes what is left of the machine voice.

## The rule behind every fix

Write what a sharp colleague would say across a table. When a sentence sounds like a brochure, a press release or a chatbot, find the plain fact it is reaching for and say that. If there is no fact under it, cut the sentence.

Never add a fact, a number, a cause or a quote while humanizing. If a sentence needs one to stand up, flag the gap instead.

## Patterns to remove

Write the examples below in your head, not in the copy.

| Pattern | Looks like | Do instead |
|---|---|---|
| Inflated significance | `stands as a testament to`, `plays a pivotal role`, `underscores the importance`, `marks a turning point`, `a rich tapestry`, `the evolving landscape` | Say what happened and to whom: `Lismore flooded twice in 2022.` |
| Copula dodging | `serves as`, `stands as`, `functions as`, `boasts` | Use `is` and `has`. |
| Promotional adjectives | `seamless`, `robust`, `cutting-edge`, `revolutionary`, `game-changing`, `world-class`, `powerful`, `vibrant`, `nestled`, `breathtaking` | Replace with the measurement or delete it. |
| Corporate verbs | `leverage`, `utilize`, `optimize`, `empower`, `unlock`, `streamline`, `foster`, `harness`, `elevate`, `facilitate`, `delve` | `use`, `improve`, `let`, `cut`, `help`, `look at`. |
| Reveal construction | `It's not X, it's Y`, `not just X but Y`, `This isn't about X. It's about Y.` | State Y. Mention X only if a reader actually believes it. |
| Reflexive triads | `faster, smarter, and more reliable`; `No X, no Y, no Z` | Keep the one item with proof behind it, or list the real items in a plain sentence. |
| Throat-clearing openers | `In today's fast-paced world`, `In an era of`, `At its core`, `It's worth noting that`, `It's important to note`, `Let's dive in` | Start with the fact. |
| Tidy closers | `In conclusion`, `Ultimately`, `The bottom line is`, `The future is bright`, a one-line dramatic kicker | End on the last concrete point or the next step. |
| Participle tails | `..., highlighting its commitment to`, `..., reflecting a broader trend`, `..., showcasing` | End the sentence at the fact. Give the implication its own sentence, with evidence. |
| Stacked hedges | `may potentially`, `could possibly`, `arguably somewhat` | One hedge, placed where the doubt is real. |
| Vague attribution | `experts say`, `studies show`, `many believe`, `it is widely recognized` | Name the source and date, or cut the claim. |
| Synonym cycling | `the city ... the municipality ... the urban centre` for one place | Repeat the plain noun. |
| Chatbot residue | `Great question`, `Certainly!`, `I hope this helps`, `Here's a breakdown`, `Feel free to` | Delete. |
| Dashes | em-dash (U+2014), `&mdash;`, a spaced en-dash (U+2013) | Comma, colon, semicolon, parentheses, or two sentences. A tight en-dash in a range (`2026–27`) is fine. |
| Mechanical formatting | every list item starting with a bold label and a colon; headings in Title Case; emoji as bullets | Plain sentences or plain lists; sentence-case headings. |
| False range | `from small towns to global cities` when nothing between is meant | Name the actual cases. |

## The pass, in order

1. **Read it aloud.** Mark every sentence you would not say to a colleague.
2. **Find the fact under each marked sentence.** Rewrite it around that fact, or cut it.
3. **Sweep the table above.** Headings, captions, `<title>`, `<meta>` descriptions, button labels, alt text and footers count as copy.
4. **Check rhythm.** Mix sentence lengths. Break any sentence that carries more than two clauses. Keep paragraphs short.
5. **Run the checker** and fix every error; read every warning and decide.

   ```bash
   node scripts/check_ai_tells.mjs <file-or-dir> [...]
   ```

   It reads Markdown, HTML and text. Errors (exit code 1): dashes, reveal constructions, throat-clearing openers, tidy closers and chatbot residue. Warnings: the word lists above, stacked hedges, participle tails and vague attribution, which are sometimes the right words. Code blocks, inline code and `<script>`/`<style>` are skipped.

6. **Compare with the original.** Every fact, number, name and caveat must still be there. If the pass dropped a limit or a source, put it back.

## What not to do

- Do not swap one cliché for another (`unlock` for `supercharge`).
- Do not make the text breezy or add jokes. Plain is the goal, not casual.
- Do not strip technical terms an expert reader needs; explain them once in plain words instead.
- Do not touch quoted speech, proper names, code, data values or citations.
