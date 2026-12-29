# ICP: who to sell to first

Stage 2 of the agency. It starts from the page [stage 1.1](../foundation/README.md) saved and works out which kind of customer to go after first: the ideal customer profile, or ICP. It works for selling to companies and to consumers.

An ICP written in a meeting is a guess. This one starts with people and companies who already buy things like yours, from anyone, and ends with a test on ones it hasn't seen.

```bash
python3 icp.py start acme/tea                     # find the kinds, choose one, describe it and test it
python3 icp.py start acme/tea --side companies    # when both companies and people buy it
python3 icp.py show  acme/tea                     # the page, and what's still open
python3 icp.py next  acme/tea                     # the next questions, as JSON
python3 icp.py set   acme/tea type="Offices"      # record an answer, or correct the description
python3 icp.py brief acme/tea                     # what to give the finders and the ad platforms
python3 icp.py sign  acme/tea --by "initials"     # approve it; refuses while a question is open
```

In Claude Code, type `/icp`. The [`icp`](../../skills/icp/SKILL.md) skill runs the conversation. The `icp-finder` agent does the finding on its own, which suits several products at once, and brings the questions back to you.

`start` options: `--market "..."` (what to call this kind of product when the name from 1.1 is too new for anyone to have bought), `--place "Leeds"` (the city, for something people visit), `--budget` (default US$0.25), `--fresh` (ignore saved answers).

## How it finds companies

1. **Everyone who sells it.** The sellers in the category. It never starts from one competitor's customers.
2. **The kinds of customer they serve.** It reads the websites of 12 sellers, taking large, middling and small ones in turn, notes the customers they name, and groups them into five to eight kinds.
3. **How many there are.** For each kind, in three sizes (11 to 200 staff, 201 to 1,000, over 1,000), it takes LinkedIn's count and checks ten companies. LinkedIn lists the famous ones first, so it looks ten pages in, where the ordinary ones are.

   Kinds that share a LinkedIn industry, such as cafes and restaurant chains, each get companies of their own to check. Kinds that are mostly tiny businesses, such as cafes, salons and sole traders, count from one member of staff up. All kinds are judged side by side, so they get the same yardstick.

   The count times the share that could really use it gives the number to expect. Customers a seller names are left out of that share, because they'd flatter it, and a company that only shares a customer's name is dropped.
4. **What users say.** For software, reviews on G2 give job titles, company sizes and complaints.

## How it finds consumers

1. **What buyers wrote.** Up to 330 people who bought this kind of thing from anyone. It reads Amazon for products, both app stores for software, Google reviews for places, Trustpilot for services and marketplaces, and Reddit for all of them. When people also search for the narrower name stage 1.1 chose ("healthy burger restaurant" as well as "burger restaurant"), it takes half from each. It keeps their words and never their names.
2. **Why they bought.** Claude sorts them into four to seven kinds by their reason, using about 70% of the people. The rest are kept aside for the test.
3. **How many there are.** It counts each kind, and looks up how often people search for the phrases that only that kind would type.

## The six checks

Each kind gets a yes, partly or no on every check, with the figure behind it.

| Check | Yes, for companies | Yes, for consumers |
|---|---|---|
| It does their job now | The product does what they'd buy it for, today. They're out only if a stated fact shows it can't | The same |
| They'd pick you (counts double) | A stated fact gives them a clear reason to switch | The same |
| They already buy this | They have their fair share of the customers that sellers name. When few are named, half the sellers serve them | A quarter of the buyers we read |
| You've sold to them (counts double) | Three or more of the customers on your site, and at least a quarter of them. Two will do when that's more than half | A quarter of your own reviewers |
| There are enough of them | 1,000 that could use it | 5,000 US searches a month for a phrase that gives them away, fewer in smaller countries |
| You can find them | 70% of the companies we checked could use it, leaving out sizes where fewer than 40% could | Ten or more of them talk in one place |

The cut-offs are rules of thumb. Claude judges the first two checks from the facts in stage 1.1; the rest are counted. When you say who your best customers are, that kind moves up. When two kinds have the same points, the one with more reason to pick you goes first.

## The page

For the first kind it writes one line, three or four things that must be true (each checkable from public data), signs they're ready to buy, whom to turn away, who decides, what they use now, what stops them, and where to meet them. Each line carries quotes, which go through the same two checks as in stage 1.1: the quote has to be on the page it came from, and it has to back the line.

Meeting places are looked up on Google, so nobody is sent to one that doesn't exist. Communities for people who share something private, such as a health condition or a religion, are never suggested. What people write there still counts, but it's never quoted or linked.

For companies, the draft is first tried on up to eight real customers that the writer was allowed to see. If a third of them fail a line, or nothing public shows it for two thirds of them, the must-haves are written once more with those figures in hand. The page says how many lines changed. With fewer than three such customers, this step is skipped.

## The test

**Companies.** Up to 12 real customers of each kind are kept away from the writer, and so is anything the sellers' pages say about them. They're then mixed with 16 ordinary companies of the same kind, in the same mix of sizes. A reader who isn't told which is which checks each must-have, using the company's record and the telling parts of its own website. A company gets in if at least half the must-haves are shown to be true and none is shown to be false, so one that can't be seen from outside doesn't sink it.

The names are taken out first, because sellers name famous customers and the reader might recognise them.

Letting real customers in matters most: a description that shuts them out is wrong. How many of the others pass shows how much it narrows the field beyond industry and size. Those that pass aren't mistakes; they're the companies to call.

The page gives both figures, names the must-have that shut real customers out or that nothing public settles, and says how many companies you'd check to build a list of 100. A free count then shows at how many of those that passed someone holds one of the jobs. It returns no names. When few do, the page says that the owner or chief executive probably decides.

Correct the must-haves, the size, the job titles or whom to turn away, and it runs the test again.

**Consumers.** The kinds are made from about 70% of the people. The test is whether the chosen kind turns up as often among the rest.

If nothing in the facts gives the first kind a reason to pick you, the page says so at the top. When another kind scores within two points of the first, the page says it's a close call: one double check judged a step differently would bring them level. It ends with up to six questions only you can answer, and a brief for the finders and the ads.

How it did on 12 products is in the [plan](../../research/virtual-agency/icp-plan.md#what-the-tests-showed). On average a description let in about three in four real customers it hadn't seen, and four in ten of the others.

## Files

Each page is saved as `clients/<client>/icp/<product>.md` for people and `.json` for the other modules. The evidence behind it stays in `engines/icp/out/`. Git ignores both folders, so the page can be corrected anywhere, but only tested again on the machine that made it.

## Cost and privacy

| | Companies | Consumers |
|---|---|---|
| treg | About US$0.14 | About US$0.05 |
| Claude, at list price | About US$1.30 | US$0.30 to 0.70 |
| Time | Five to seven minutes | Two to three minutes |

`--budget` caps what it spends on treg. It needs the `claude` and `treg` commands. Answers are saved, so running it again costs little.

It searches by the kind of product, never by the client's name, and leaves the client's address out of every company lookup. One case remains: if the client's own app, product or restaurant is among the best known of its kind, its public reviews are read along with the others', and nothing marks it as the client.

It reads the client's own site directly. It does the same for companies in the test, and goes through treg's page reader when a site won't open. Claude sees the facts from stage 1.1 and the evidence. Reviewers' names are dropped before anything is saved.

## Limits

- The kinds are the ones sellers already serve, or buyers already write about. A kind nobody serves yet won't turn up. If you suspect one, name it when it asks about your best customers.
- LinkedIn's counts include companies that don't belong, and ten a size is a small sample. Read the totals as rough sizes.
- LinkedIn misses many of the smallest businesses. For cafes, salons and trades the page says to treat the count as the least there are, and the brief points to Google Maps, which no finder here reads yet.
- The company test uses four to 12 real customers. It can show that a description is bad; it can't prove that one is good.
- Whether a company could use it is Claude's judgement from a short record. Only selling to them shows whether they'd buy.
- Look at the same product twice and a close call can come out the other way, because some websites open one day and not the next. Your own answer to "Who are your best customers today?" settles it better than a second run.
- People who write reviews aren't typical buyers, and about a third of them say why they bought.
- Some sites can't be read by software. The page says "not known" where that leaves a gap.

## Tests

`python3 -m unittest -q` checks everything that doesn't need the web or Claude: 54 tests, under a second.

## Ideas it borrows

No text or code was copied. The ideas came from these open-source skills, all under the MIT licence: [`defining-icp`](https://github.com/RefoundAI/lenny-skills) (one kind at a time, who all buy for the same reason), [`crossing-the-chasm`](https://github.com/wondelai/skills) (drop those with no strong reason to buy), [`beachhead-segment`](https://github.com/phuryn/pm-skills) (score each kind on need and whether you can win), [`icp-builder`](https://github.com/OpenClaudia/openclaudia-skills) (use traits a list tool can filter on) and [`customer-research`](https://github.com/coreyhaines31/marketingskills) (say how many sources back a finding).
