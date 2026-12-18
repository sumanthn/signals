# signals

Signals is an agentic marketing product. It finds signals (trends, place and market data, competitor moves) and turns them into data stories built for a channel.

## What's here

| Path | What it is |
|---|---|
| [`engines/people_finder/`](engines/people_finder/README.md) | People finder. Look up one person from a name, LinkedIn profile or work email, or describe people in a sentence and get a checked list from LinkedIn. Six specialists, each with a Claude Code agent in `.claude/agents/`: field and lookalikes (everyone in a field such as urban analysts, with its size, or more people like one example profile), leads (buyers from a company's website), market map (providers, customer segments, companies by size, decision makers), product users (people who would use a product page or MCP server), job seekers and influencers. Professional data only |
| [`skills/`](skills/) | Writing skills for Claude Code, loaded from `.claude/skills/`: `ogilvy-persuasion` (one idea, verified facts, stated limits, a pre-publish checklist), `nyt-article-style` (headline, lede and caption craft, with a checker script) and `humanizer` (the final pass that removes machine-sounding prose, with a checker script). Run every Signals story through all three |
| [`research/storytelling/FINDINGS.md`](research/storytelling/FINDINGS.md) | What makes a data story work, and which forms an agent can produce |
| [`research/storytelling/catalog.json`](research/storytelling/catalog.json) | Story-form library: 44 forms and 106 verified exemplars, each tagged on 12 facets |
| [`research/storytelling/index.html`](research/storytelling/index.html) | A browsable view of the catalogue (run `python3 -m http.server` in that folder) |
| [`research/storytelling/README.md`](research/storytelling/README.md) | Tag schema, which form to use for which signal, and how to add exemplars |
