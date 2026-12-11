# Findings: how data stories work, and which ones an agent can make

Research for Signals, 11 December 2026. The evidence is in [`catalog.json`](catalog.json): 44 story forms and 106 exemplars, each tagged on 12 facets. Browse them in [`index.html`](index.html).

## In one paragraph

The stories that work open with one sentence of tension, start in a place the audience recognises, move one number, put the legend inside the story, let readers find themselves, and keep sources in view. The forms a Signals agent can produce end to end are the short ones (a glance or one watch) and, counter-intuitively, the personalised ones. Recomputing a template per place or per user is what agents do well. Long reads, simulations and handmade work still need people.

## 1. Six traits shared by the best stories

Taken from the two benchmarks:

- [Invisible Barriers](https://barriers.socialurban.net/?city=14460&from=25025010600), a guided intro that then lets you explore.
- [Milos Popovic's England & Wales house prices](https://x.com/milos_gis/status/2130997288583454815), a 30-second 4:5 time-lapse of a 3D hex map.

Both checked against the rest of the catalogue:

| Trait | Invisible Barriers | House prices |
|---|---|---|
| One sentence of tension, not a topic label | "Close on the map, far in daily life." | "England's house prices are going mad!" |
| A starting case the audience recognises | "Let's start in Back Bay, Boston." | London and the South East darkening first |
| One number that moves | Share of the 15-minute area rarely reached | £56,546 to £294,033 (×5.2; ×2.4 after inflation) |
| The legend inside the story | Coloured words in the text match the map layers | 3D legend and labelled cities in the frame |
| A way to make it yours | Pick any neighbourhood; the URL holds it | Find your own town on the map |
| Sources and limits in view | Hatching for extremes, grey for thin data, a FAQ | Sources and method on every frame |

These six traits are the start of a Signals story spec: an agent's draft should fill each one, or say why it can't.

## 2. Short and personalised is what an agent can make

| Attention needed | Exemplars | Agent can generate | Agent drafts | Bespoke |
|---|---|---|---|---|
| A glance (3s) | 12 | 9 | 3 | 0 |
| One watch (30s) | 33 | 29 | 3 | 1 |
| A few minutes (3m) | 46 | 12 | 26 | 8 |
| A sit-down (15m+) | 15 | 1 | 3 | 11 |

| Personalisation | Exemplars | Agent can generate |
|---|---|---|
| By the user's own data (recaps) | 13 | 10 (77%) |
| By place (lookups, local maps) | 24 | 16 (67%) |
| By the user's input (quizzes, calculators) | 15 | 7 (47%) |
| None | 54 | 18 (33%) |

Forms an agent can produce from a feed, most-used first:

- personal lookup
- personal recap
- open explorer
- trend report
- scale scroller
- flow map
- identity quiz
- annotated chart
- reach map
- 3D extruded map
- live tracker
- glow map
- AI-as-subject audit
- instant score
- time-lapse map video
- predict-then-reveal
- calculator
- one-rule meme chart
- iconic minimal graphic
- ranking race
- cartogram
- small multiples
- carousel
- conversational data story

Forms an agent can draft but a person must finish: scrollytelling, unit charts, serious games, visual essays, data films, every-unit maps, event reconstructions, data billboards, network diagrams, guided-then-explore, sonification, before-and-after.

Forms that stay bespoke: explorable simulations, drag-to-compare toys, handmade data art, data comics, interactive documentaries, stories on a running clock, physical data objects.

**Recommendation for Signals v1:** start with forms that are short, place-aware and generatable:

- time-lapse map video
- personal lookup
- instant score
- ranking race
- annotated chart and carousel
- trend report

Treat guided-then-explore, the Invisible Barriers pattern, as the flagship that an agent drafts and a person finishes.

## 3. Hooks: what the catalogue leans on, and what it rarely uses

Hook tags across the 106 exemplars:

| Hook | Count |
|---|---|
| Local pride | 29 |
| Identity | 24 |
| Awe | 21 |
| Personal stake | 17 |
| Change over time | 17 |
| Myth-bust | 16 |
| Play | 15 |
| Comparison | 14 |
| Scale | 13 |
| Ranking | 13 |
| Empathy | 12 |
| Reveal | 9 |
| Prediction gap | 2 |
| Paradox | 1 |

The two rarest hooks belong to the strongest pieces. Paradox opens Invisible Barriers. Prediction gap is the NYT's You Draw It. Both are underused, which leaves room to stand out. These tags were assigned during research, so read the counts as direction, not measurement.

Hooks that recur in marketing:

- you as the subject (a rank, a type, a matched city)
- an oddly specific number about one anonymous person
- "enter your address"
- rankings and overtakes
- surprising comparisons
- a named trend next to a percentage
- timing to a moment (year end, Halloween)
- a borrowed template (a festival poster, a score)

## 4. What travels in feeds

The evidence and its sources are in `catalog.json` under `engagement_evidence`.

- **Format:** carousels get the most engagement. On Instagram they average 0.55%, against 0.52% for Reels and 0.37% for single images. On LinkedIn, carousel and PDF posts had a median of 21.77% against 7.35% for video. Reels reach about 1.36 times as many people.
- **Frame:** 4:5 fills more of the feed than a square. TikTok and Reels use 9:16.
- **The first seconds:** views of 3 seconds or less still raised ad recall by 47% (Facebook and Nielsen).
- **One chart, one takeaway:** Our World in Data reports this is how its work is shared most.
- **Reach isn't conversation:** the house-price video had 90,234 views but 90 likes and 4 replies in 17 hours. The caption and the final frame have to carry the point.

## 5. Cautions

- **Creepy beats clever when data feels personal.** Spotify's "Dear person who played 'Sorry' 42 times" billboards worked. Netflix's tweet calling out "the 53 people" who watched A Christmas Prince for 18 days read as surveillance.
- **Fine-grained location data can expose people.** Strava's global heatmap revealed military bases in 2018.
- **Personal lookups make coverage gaps visible.** Plan suppression rules and an honest reason when a place has no answer, as Invisible Barriers does with its grey places.
- **Copycat fatigue is real.** r/dataisbeautiful banned bar chart races for a while, and year-end recaps are crowded.

## 6. Emerging, 2024–2026

- AI-voiced personal recaps: Spotify Wrapped's podcast, made with NotebookLM.
- AI models as the subject of the story: Texty's audit of 27 models.
- AI classification shown on the page.
- Photoreal 3D scans: NZZ's Gaussian-splat scenes.
- Walkable data spaces.
- Satellite change detection at continental scale (Green to Grey).
- Living indexes refreshed on a schedule.
- **Open gap:** no major newsroom yet has a chatbot that draws charts from a dataset. Google's Data Commons Explore comes closest. A conversational data story is a space Signals could own.

## How this was checked

- **Opened live:** 80 exemplars.
- **Bot-blocked, confirmed another way:** 14, through an archived copy, a researcher's visit or press coverage.
- **Award or roundup listings only:** 6.
- **Carry their own note:** 6 (timed out, server error, rate-limited, unavailable, data no longer updating, or domain lapsed and linked to an archive).
- **Hook lines:** quoted only when `hook_quoted` is true; the rest are paraphrases.
- **Not mined:** the Malofiej and SND awards, and the NYT, WaPo, Economist and Bloomberg year-in-graphics pages.
