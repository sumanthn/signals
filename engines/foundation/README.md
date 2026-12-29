# Foundation

Stage 1.1 of the agency's foundation: work out what the product is before anyone markets it. Give it a website, one page, a file of notes or an idea in a sentence. It drafts one page saying what the thing is, how it works, which category buyers will put it in and which strategy should come first, then asks only what it couldn't find out.

```bash
python3 foundation.py start "acme.com"                         # a website
python3 foundation.py start "https://acme.com/product"         # one page
python3 foundation.py start "an app that ..."                  # an idea, or a .txt/.md file of notes
python3 foundation.py next  acme/product                       # the next questions, as JSON
python3 foundation.py set   acme/product stage="prototype"     # record an answer, or correct a fact
python3 foundation.py again acme/product --notes "..."         # draft again with what you've learned; answers are kept
python3 foundation.py show  acme/product                       # the page so far
python3 foundation.py sign  acme/product --by "initials"       # approve it; refuses while a question is open
python3 foundation.py strategies                               # all 16 strategies
```

In Claude Code, type `/foundation` and what you want defined. The [`foundation`](../../skills/foundation/SKILL.md) skill runs the conversation. The `product-definer` agent does the reading and drafting on its own, which suits several sites at once, and brings the questions back to you.

`start` options: `--country au` (search demand in another country), `--product "..."` (which one, when several are sold), `--notes "..."`, `--client NAME`, `--direct` (never pass the site's address to the paid page reader), `--budget` (default US$0.06), `--no-check` (skip the paid category check), `--fresh` (ignore saved answers).

## What it does

1. **Reads.** Up to seven pages: the homepage or your page, then product, pricing, how it works, FAQ and about. It fetches them itself and follows robots.txt. A page that is blocked or nearly empty goes through treg's reader.
2. **Drafts.** Claude writes the facts and three definitions: by what it does, who uses it and what it replaces. For an idea it also gives three forms the product could take, the riskiest belief and a test for this week.
3. **Checks its quotes.** Every fact carries up to three quotes and is marked "from the site", "you said" or "our guess". Two checks follow. First, each quote has to be on the page it came from. Then Claude, seeing only the fact and its quotes, says whether they back it. If they back only part, the page names the rest: "(not in the quotes: ...)". If they back none of it, the fact becomes a guess. Where two pages contradict each other, it shows both lines.
4. **Tests the words.** Each definition goes to a reader who sees nothing else, and what they understood is compared with the facts. Jargon and unexplained abbreviations are flagged. Your own wording gets the same test.
5. **Checks the category.** Three names (one buyers know, that name narrowed, a new one), each with two measurements: how many people search for it, and how many companies sell under it.
6. **Recommends a strategy.** Up to three of the 16 in [`strategies.json`](strategies.json), each with a reason, and up to two to hold back on. It weighs how far along the product is, the category's state, how people buy, what a click costs and what you say holds sales back. The rules are in [`strategy.py`](strategy.py). You decide.

## The category test

| State | Test | What it means |
|---|---|---|
| Searched | 500 or more US searches a month, and at least two companies sell it | Meet the demand that's there |
| Open | 500 or more, and fewer than two companies sell it | Take it before someone else does |
| Quiet | Fewer searches, and five or more companies sell it | Go to the buyers yourself |
| Unknown | Fewer searches, and fewer than five companies | Teach people, or use a name they know |
| Taken | People use the name for something else | Don't use it |

The 500 and the five are our rules of thumb, and the 500 shrinks with the country's size. Searches come from Serpstat and SE Ranking, using the best month of the past year from either, because one alone was sometimes badly off: for "digital twin", Serpstat said 10 a month and SE Ranking 9,900. Claude counts sellers from one page of Google results, and only when what a company sells is the category itself. Counting the same results three times gave 24 to 28 for "location intelligence" and nine to 12 for "geospatial mcp server".

From the three names, it keeps the known one if the client is already listed under it or few companies sell it. A narrower name wins if it's open and the client is listed there. If others lead it, it narrows the name to the buyers the client serves best, unless hardly anyone types the narrower name (under ten searches a month); then it keeps the known one. If nobody searches for either, it takes the one that says who it's for. An invented name comes last.

On 14 US categories whose state we wrote down before counting sellers, it agreed on 13. The other, "geospatial mcp server", had nine sellers where we expected almost none. The thresholds were set with those search figures in view, so this shows the rule is sensible and doesn't prove it.

## Files

Each client gets a folder in `clients/` at the repository root, with a `.md` page for people and a `.json` file for the other modules. Git ignores that folder. Correcting a fact or changing an answer clears the signature and is logged.

## Cost and privacy

A run costs about US$0.02 on treg, plus Claude use worth US$0.05 to 0.20 at list price, and takes about a minute. It needs the `claude` command. Without `treg` it still runs, and skips the category check.

Claude sees the pages or the idea. The keyword and search services see only general category words, and any phrase containing the client's or product's name is dropped first.

## Limits

- It reads what's public. It can't see sales, margins or how many customers stay, so it asks.
- Some sites block software, or show their text only in a browser. When both ways of reading a page fail, paste the text into a file and use that.
- Search counts are estimates, and new terms often show none.
- The reader who tests the wording is Claude playing a stranger. Try the final wording on five real buyers.

## Tests

`python3 -m unittest -q` checks everything that doesn't need the web or Claude: 35 tests, under a second.

## Ideas it borrows

No text or code was copied. The ideas came from these open-source skills, all under the MIT licence: [`product-marketing`](https://github.com/coreyhaines31/marketingskills) (one context file that everything else reads), [`office-hours`](https://github.com/garrytan/gstack) (payment and use count, praise doesn't), [`brainstorming`](https://github.com/obra/superpowers) (look before you ask, then offer choices) and [`obviously-awesome`](https://github.com/wondelai/skills), which summarises April Dunford's positioning method (narrow a known category before inventing one).
