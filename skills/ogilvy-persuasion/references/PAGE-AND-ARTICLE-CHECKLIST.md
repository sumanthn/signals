# Mandatory Pre-Publish Checklist: Every Website Page & Article

Every website page, landing page, product page, case study, and article **must pass** this checklist before publishing or shipping to staging/production.

- **Website pages** must pass **Part A (Universal Gate)** + **Part B (Website Page Gate)**.
- **Articles / Essays / Case Studies** must pass **Part A (Universal Gate)** + **Part C (Article Gate)**.
- If a check fails because a verified fact is missing, **do not invent a number**. Flag the gap explicitly to the user and name the exact evidence that would unlock the claim.

---

## Part A: Universal Gate (Every Page & Every Article)

### 1. Headline & Big Idea
- [ ] **One unmistakable Big Idea:** A busy reader can repeat the core point in one sentence after a 5-second glance.
- [ ] **Headline earns 80% of the attention:** Specific, benefit- or curiosity-driven, and immediately clear. Zero vague category slogans (*"Empowering next-generation intelligence"*) and zero unexplained insider acronyms.
- [ ] **Subheads carry the story alone:** Reading only the `H1` + `H2` + `H3` headings reveals the complete logical argument.

### 2. Electric-Clock Specificity & Proof
- [ ] **At least one "Electric Clock" fact above the fold / in the opening:** A concrete, verifiable date, number, paradox, or real-world case that instantly commands attention.
- [ ] **Zero unsubstantiated superlatives:** Cut words like *revolutionary, seamless, unmatched, best-in-class, cutting-edge, world-leading, game-changing, powerful* unless replaced by hard proof.
- [ ] **Every numeric claim is traceable:** Every figure matches verified source receipts, keeps native physical/business units (never opaque scores), and matches numbers elsewhere on the site.

### 3. Voluntary Honesty & Respect for the Reader
- [ ] **Limits, scope, or misses stated openly:** Explicitly clarifies what is live vs. roadmap, what data is missing, or where a test missed, earning credibility rather than hiding caveats.
- [ ] **Respectful peer tone:** Reads like a sharp, calm expert explaining something genuinely useful to an intelligent adult, with zero condescension, zero hype, and zero fake urgency.

### 4. Plain English & Zero AI Tells
- [ ] **Talk-across-the-table test:** Short words, clear active verbs, natural cadence; no pretentious corporate jargon (*leverage, optimize, holistic, synergy, unlock, empower, reconceptualize*).
- [ ] **Zero AI prose patterns (`humanizer` pass):** Zero *"It's not X, it's Y"* reveals, zero *"No X, no Y, no Z"* triads, zero throat-clearing openers (*"In today's rapidly evolving..."*), zero preachy one-line closers, and **zero em-dashes (U+2014) or spaced en-dashes (U+2013 with spaces)** anywhere across body copy, headings, `<title>`, `<meta>`, footers, or JS strings.
- [ ] **Clean punctuation discipline (NYT + Ogilvy rule):** Zero trailing periods and zero two-sentence full-stop breaks in any `<h1>`–`<h4>` heading (join linked thoughts with a conjunction, semicolon, or colon, or move the second sentence to the subheadline); no stray trailing periods on kickers, tags, or short noun fragments; standard periods on full grammatical body and subheadline sentences; non-breaking spaces before units (`40 °C`, `100 MW`) so units never orphan on a new line.
- [ ] **Zero internal sub-brand clutter or leakage:** No unannounced internal codenames, raw database/table identifiers, local paths, or unconfirmed commitments.

---

## Part B: Website Page Gate (Landing, Product, About, Solutions)

- [ ] **5-Second Above-the-Fold Clarity:** On a standard desktop screen (`1440×860`), a visitor immediately sees: (1) who/what this is, (2) the concrete problem/outcome, (3) one Electric-Clock proof or worked example, and (4) one clear primary action, all without scrolling.
- [ ] **One Primary Action Per View:** Primary CTA is a concrete, low-friction verb tied to a real outcome (*"Run a check on one region →"*, not generic *"Submit"* or *"Learn more"*). Secondary links visually recede.
- [ ] **Captions, Labels & Proof Ledgers Work Hard:** Every metric tile, diagram caption, and table header states a meaningful takeaway in plain English rather than cryptic shorthand.
- [ ] **Scannable Without Scroll Fatigue:** Sections breathe and fit naturally in desktop viewports (no giant repetitive walls of boxed cards where a crisp horizontal stack, split reader, or interactive switcher is cleaner).
- [ ] **Consistent Cross-Site Truth:** Counts, product names, navigation, and claims agree 100% with the rest of the website.
- [ ] **Visual & Accessibility Verification:** Checked in a real browser on desktop (`1440px`) and mobile (`390px` / `320px`) with `0px` horizontal overflow, clean contrast, valid links, and zero clipped text/SVGs.

---

## Part C: Article, Essay & Case Study Gate

- [ ] **Concrete Opening Hook (First 3 Sentences):** Opens with a real place, date, paradox, or observable event, never a dry dictionary definition or generic throat-clearing.
- [ ] **One Clear Narrative Arc:** Moves cleanly from *What people assume* → *What the evidence actually shows* → *Why it happens (mechanism)* → *What it means for real decisions*.
- [ ] **Concrete Named Examples Throughout:** Anchors abstract ideas in real places, numbers, and named comparisons, never floating in theory for more than 2 consecutive paragraphs.
- [ ] **Visuals & Tables Have Informative Captions:** Every chart, diagram, or table has a caption that tells the reader what to notice.
- [ ] **Source & Vintage Attribution:** Clearly states data dates, primary sources, and methodological boundaries (e.g., separating live corroboration from prospective validation, or historical context from current measurements).
- [ ] **Clean, Earned Ending:** Ends on a sharp takeaway or practical next step, never trailing off into generic summary fluff (*"In conclusion, as we look to the future..."*).

---

## Quick Pre-Ship Scorecard Template

When auditing a page or article, output this compact scorecard before shipping:

```markdown
### Ogilvy & Editorial Pre-Ship Gate: `<Page or Article Title>`
- **Big Idea & Headline:** PASS / FIX (<1-line check>)
- **Electric-Clock Fact & Proof:** PASS / FIX (<exact specific fact used>)
- **Voluntary Honesty & Limits:** PASS / FIX (<exact boundary/miss disclosed>)
- **Plain English & Zero AI Tells:** PASS / FIX (<jargon/em-dash/cliché count>)
- **Page / Article Specifics (CTA, Scannability, Sources):** PASS / FIX (<1-line check>)
- **Verdict:** READY TO SHIP / REVISE BEFORE SHIPPING
```
