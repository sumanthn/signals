# Story forms

A tagged library of ways to tell a story with data, used by Signals to choose a form for each signal.

- `catalog.json`: the source of truth. It holds 44 **formats** (reusable forms) and 106 **exemplars** (real pieces that show each form done well), every exemplar tagged on 12 facets, plus emerging forms, engagement evidence and sources.
- `index.html`: a browsable view of the catalogue, with a matrix of forms, teardowns of the two benchmarks, filters, and the tag schema. It loads `catalog.json` from beside it. To view it locally, run `python3 -m http.server` in this folder and open `http://localhost:8000`.

## The two benchmarks

They sit at opposite corners of the matrix.

| | [Invisible Barriers](https://barriers.socialurban.net/?city=14460&from=25025010600) | [England & Wales house prices](https://x.com/milos_gis/status/2130997288583454815) |
|---|---|---|
| Made by | Social Urban Networks Lab (Northeastern) with Indiana University, 2026. It accompanies a Science Advances paper. | Milos Popovic (@milos_gis), 10 Dec 2026 |
| Form | Guided intro, then explore; reach map; personal lookup | Time-lapse map video; 3D extruded map |
| Hook | "Close on the map, far in daily life." | "England's house prices are going mad!" |
| How it runs | Stepped intro from Back Bay, Boston: 15-minute drive line, then visible barriers (I-90, I-93), then invisible ones, then where trips really go. It then hands over: "Tap another place to start there." | 30 seconds at 4:5. 5 km hex columns step month by month from Jul 1995 to Sep 2026. A date stamp and the national price tick from £56,546 to £294,033 (×5.2, or ×2.4 after inflation). |
| Devices worth copying | Coloured words in the copy are the map legend. The URL holds the place, so every view is shareable. A hover card scores each barrier. Hatching marks the extremes, and grey marks places with too little data, with a FAQ that explains why. | The caption carries the emotion and the frame carries the facts. A running number. Sources and method on every frame. |
| Attention, effort | About 3 minutes; high effort; an agent can draft it but not finish it | About 30 seconds; medium effort; an agent can generate it from a feed |

What both do, and what a Signals story spec should require:

1. One sentence of tension.
2. A starting case the audience recognises.
3. One number that moves.
4. The legend inside the story.
5. A way to make it yours.
6. Sources and limits in view.

## Tags

Each exemplar's `tags` has these facets. The allowed values are in `catalog.json` under `facets`.

| facet | values |
|---|---|
| `format` | one or more format ids, the first being the main form |
| `structure` | author-driven, martini-glass, drill-down, reader-driven |
| `hook` | personal-stake, paradox, change-over-time, scale, prediction-gap, ranking, comparison, empathy-unit, awe, identity, myth-bust, local-pride, play, reveal |
| `interaction` | none, scroll, step, hover, search-place, input, sliders, drag, play |
| `data_shape` | geo, time-series, flows, distribution, ranking, part-to-whole, text, personal-records, model |
| `technique` | open vocabulary (3d-extrusion, isochrone, text-as-legend, counter-overlay, …) |
| `channel` | social-video, social-image, web-story, web-tool, in-app, ooh-print, report-pr, video-long |
| `attention` | 3s, 30s, 3m, 15m+ |
| `personalization` | none, by-place, by-input, by-own-data |
| `effort` | low, medium, high |
| `automatable` | yes, partial, no (can a Signals agent produce it from a data feed?) |
| `purpose` | reach, explain, persuade, engage, convert, earned-media |

Current counts:

- **Automatable:** 51 exemplars rated yes, 35 partial and 20 no.
- **Verification:**
  - 80 opened live.
  - 14 bot-blocked, but confirmed another way: an archived copy, a researcher's visit or press coverage.
  - 6 confirmed only through award or roundup listings.
  - 6 others carry their own note: timed out, server error, rate-limited, unavailable, data no longer updating, or domain lapsed (that one links to an archived copy).

## Which form for which signal

These starting points use format ids from the catalogue.

| Signal | Forms to consider |
|---|---|
| A place-level number changed over years (prices, rents, footfall, openings) | `timelapse-map-video`, `personal-lookup`, `iconic-minimal`, `before-after` |
| Where activity concentrates now | `3d-terrain-map`, `glow-trace-map`, `every-unit-map`, `cartogram` |
| Movement, catchment, access | `reach-isochrone`, `flow-map`, `guided-then-explore` |
| Ranking or share shifts among brands or competitors | `ranking-race`, `annotated-chart`, `small-multiples`, `trend-report` |
| A counterintuitive finding | `predict-then-reveal`, `meme-chart`, `visual-essay`, `scrollytelling` |
| Relationships between companies, people or texts | `network-map` |
| First-party customer activity | `personal-recap`, `data-billboard`, `quiz-identity`, `trend-report` |
| Something scorable (an address, a site, a store, a website) | `instant-score`, `personal-lookup` |
| A mechanism or a what-if | `explorable-simulation`, `calculator-whatif` |
| A number too big to grasp | `scale-scroller`, `unit-empathy` |
| An incident with time-stamped evidence | `event-reconstruction` |

## Adding an exemplar

Rules:

- Open the URL before adding it.
- Record how it was checked in `verified`.
- Use an archived copy when the original is gone.
- Set `hook_quoted: true` only when `hook_line` is verbatim.
- Every id in `tags.format` must exist in `formats`.

Check the file with:

```sh
python3 -c "import json;d=json.load(open('catalog.json'));ids={f['id'] for f in d['formats']};bad=[(e['id'],f) for e in d['exemplars'] for f in e['tags']['format'] if f not in ids];print(bad or 'ok')"
```
