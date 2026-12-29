# ICP plan: choose who to sell to first, then prove it

Stage 2 takes the product page from stage 1.1 and works out which kind of customer to go after first. It starts from people and companies who already buy things like yours, and ends with a test on ones it hasn't seen.

29 December 2026

To use it in Claude Code, type `/icp`. The engine is in [`engines/icp`](../../engines/icp/README.md). ICP stands for ideal customer profile: the kind of customer who gets the most from what you sell, and is the easiest for you to win.

## What it settles

| Question | How it gets the answer | Done when |
|---|---|---|
| Who already buys things like this? | Reads what every kind of seller says about its customers, or what buyers wrote after they bought | There are five to eight real kinds, each with a count |
| Which kind comes first? | Six checks, each with a figure | You've chosen one |
| How do you know one when you see one? | Three or four must-haves | Each can be checked from public data, without asking |
| When are they ready to buy? | Looks for what happens shortly before | Each sign has a place to look for it |
| Whom should you turn away? | Looks at who seemed right and wasn't | You've ticked the ones you agree with |
| Who decides? | Job titles for companies; for consumers, who buys, who uses it and who has a say | A finder can search for them |
| What do they use now, and what stops them buying? | Their own words | Each has a quote or is marked a guess |
| Where can you meet many of them at once? | Suggests places, then checks on Google that they exist | Each has a link |
| Does the description work? | Tries it on companies or people it hasn't seen | You've seen the figures |

## How a session runs

1. It reads the page from stage 1.1. If that page isn't there, it sends you to `/foundation` first.
2. It finds the kinds of customer, puts them in order and describes the first. This takes two to seven minutes.
3. You say what looks wrong. You know things no website shows: who pays on time, who leaves, who you like working with.
4. It asks up to six questions, with its recommendation first. Choosing another kind describes and tests that one.
5. You sign the page. Any later change clears the signature.
6. It prints a brief for whatever comes next: a line for the lead finder and LinkedIn filters, or search words, communities and a line for the influencer finder.

## One method for companies and consumers

| Step | Selling to companies | Selling to consumers |
|---|---|---|
| Who already buys | Everyone who sells it. It reads 12 sellers, large, middling and small, and notes the customers they name | Up to 330 people who bought this kind of thing from anyone: Amazon, app stores, Google, Trustpilot and Reddit |
| Kinds | Grouped by industry or type of organisation, and by what they use it for | Grouped by why they bought, never by age or income |
| How many | LinkedIn's count of each kind in three sizes, times the share of a sample that could really use it | How many of the buyers are this kind, and how often people search in their words |
| The test | Mixes real customers it hasn't seen with ordinary companies of the same sizes, hides every name, and reads their websites. Does it let the real ones in and keep the others out? | Keeps about 30% of the people aside. Does the kind turn up as often among them? |

When both companies and consumers buy it, each gets its own page. A marketplace has two sides as well, so it starts with the side that pays.

It never builds the picture from one competitor's customers, because that only shows who that competitor chose to go after.

## How it chooses

Each kind gets a yes, partly or no on six checks. "Yes" scores two points and "partly" one. Two checks count double.

| Check | What it asks | Where the figure comes from |
|---|---|---|
| It does their job now | Can the product do what they'd buy it for, as it is today? They're out only if a stated fact shows it can't | The facts in stage 1.1 |
| They'd pick you (double) | Does a stated fact give them a reason to switch? What every seller offers doesn't count | The facts in stage 1.1 |
| They already buy this | Do people like them pay for this kind of thing? | The customers sellers name, or the share of buyers |
| You've sold to them (double) | Have you won any? | Your own site, your own reviews, or your word |
| There are enough of them | Can you build on this group? | Companies that could use it, or searches a month |
| You can find them | If you go looking, do you find them? | The share of a sample that could use it, or a place where they gather |

Your word beats its sums. When you say who your best customers are, that kind moves up. The page shows what the runner-up does better, and says so when it's a close call.

The cut-offs are rules of thumb, listed in the [engine's notes](../../engines/icp/README.md).

## Every question it can ask

| Question | Choices | Why it asks |
|---|---|---|
| Who are your best customers today? (only if you have some) | The top three kinds, or someone else | A customer you already have says more than any estimate |
| Who should we go after first? | Up to four kinds, best first, each with its reasons | One kind gets a message that fits; three get a vague one |
| Which size should we start with? (companies only) | Small, 11 to 200 staff, or anything up to 200 where most are tiny, such as cafes; mid-sized, 201 to 1,000; large, over 1,000. Each shows how many there are and how many already buy | Size changes who decides and how long it takes |
| Who should we turn away? | The ones it found, as many as you like | Turning people away is what makes the rest of the list worth working |
| How many new customers could you take on in the next 90 days? | Under 10; 10 to 100; 100 to 1,000; More than 1,000 | It decides how narrow to go |
| What proof can we show? | Customer results with numbers; Named customers; A demo people can try; Nothing yet. For consumers, the middle two are reviews and star ratings, and a sample or free trial | The first kind should be one your proof speaks to |

## What the tests showed

Twelve products went through it: seven sold to companies and five to consumers. One is only an idea. The customers to expect were written down before each first run, and ten of the 12 first choices were on those lists.

The marketplace came close: it chose people with one job to get done at home, but for trades such as tiling, where odd jobs were expected. The burger chain missed, because it was reading reviews of harbour restaurants. That's fixed, and it now matches.

Claude wrote those lists and also does the judging, so this only shows that it stays on track. Selling to the first kind is what proves the choice.

**Companies.** Each description was tried on real customers it hadn't seen, mixed with other companies of the same kind and size. The reader couldn't see any names.

| What it sells | Real customers let in | Others let in |
|---|---|---|
| Warehouse software (first run) | 8 of 10 | None of 16 |
| Vehicle tracking (first run) | 2 of 5 | 4 of 16 |
| An AI agent for customer service | 8 of 8 | 6 of 16 |
| Location data for AI assistants | 4 of 4 | 11 of 16 |
| Robot arms | 3 of 5 | None of 16 |
| Creative work for marketing teams | 2 of 4 | 10 of 16 |
| A forecasting app that is still an idea | Too few to test | 9 of 16 |

Only the first two rows are a fair test, because nothing had been adjusted to suit them. One went well and one didn't. The other five products were used to find and fix faults, so their figures, from the finished version, flatter it.

The tracking company showed three faults. Sellers name customers from all over the world, and an Australian haulier was turned away for having no American licence. Two customers on a website counted as a pattern. And a line that listed some trades shut out all the others. All three are fixed.

With everything fixed, all seven were run once more. Across the six that could be tested, the descriptions let in 29 of 37 real customers and 37 of 96 others: about three in four, against four in ten. When a description shuts real customers out, the page says so and names the line to loosen. Do that before building a list.

**Consumers.** This test is weaker. It only checks that the group turns up as often among people who were kept aside.

| What it sells | Share of the people it used | Share of those kept aside | What the page says |
|---|---|---|---|
| A low-sugar soda | 22% | 18% | It holds up |
| A meditation app | 14% | 20% | It holds up |
| A dental chain | 19% | 7% | Treat it as a hunch |
| A burger chain | 12% | None | Treat it as a hunch |
| A marketplace for home jobs | 25% | Two of eight people | Treat it as a hunch |

**Running it twice.** Two products were looked at again from fresh evidence, and the first two kinds came out in the same order. The tracking company didn't hold: trucking came first, then construction. The page had called it a close call without naming construction. It now says how many kinds are close.

Testing also changed how it works:

- **Try the draft first.** Two early descriptions shut out most of the real customers, because they asked for things that weren't so, or that no website shows. Now a draft is tried on customers the writer may see, and corrected once, before the test. Those two had let in two of nine real customers. Three later runs let in eight, seven and five.
- **Mark each line on its own.** One line that couldn't be checked from outside used to sink every company, real customers included.
- **Loose beats strict.** Told to be choosier, it let in only five of 20 real customers, where the looser version let in 15. It kept the looser one.
- **Compare like with like.** Sellers name their largest customers. At first the descriptions looked better than they were, because they were mostly telling large companies from small ones. Both sides now have the same mix of sizes.
- **Hide the names.** A reader might recognise a famous customer. Hiding every name hardly changed the result, and it's now how the test is run.
- **Count the smallest.** For an app for cafe owners, it first put restaurant chains on top, because independent restaurants and cafes had never been sampled. Independent restaurants now come first.
- **Leave private communities alone.** It once suggested an ADHD forum as a place to find dental patients. Such communities are now read but never suggested, quoted or linked.

## Skills to borrow

A search of GitHub found several ICP skills. All of them are templates to fill in: none looks at who really buys, and none tests its own description. So this is our own, and it borrows ideas from six of them.

| Skill | What we took from it |
|---|---|
| [`defining-icp`](https://github.com/RefoundAI/lenny-skills) | One kind at a time, where everyone buys for the same reason and can be reached the same way |
| [`crossing-the-chasm`](https://github.com/wondelai/skills) | Choose one kind, and drop those with no strong reason to buy |
| [`beachhead-segment` and `ideal-customer-profile`](https://github.com/phuryn/pm-skills) | Score each kind on need, willingness to pay and whether you can win |
| [`icp-builder`](https://github.com/OpenClaudia/openclaudia-skills) | Every trait has to be one a list tool can filter on, and the people you turn away become the list to leave out |
| [`customer-research`](https://github.com/coreyhaines31/marketingskills) | Say how many separate sources back each finding, and who the sample misses |

All five collections are under the MIT licence. No text or code was copied.

## What comes next

Run stages 1.1 and 2 with one real client, and get both pages signed. That's the test no automatic check can replace.

Then build 1.5, the pains. Stage 2 has already collected reviews and posts for the chosen kind of customer, so 1.5 starts from them. After it come 1.2, 1.3 and 1.4, as set out in the [stage 1 plan](foundation-plan.md).

- [x] Engine, tests, skill and agent for stage 2
- [x] Tested on seven products sold to companies and five sold to consumers
- [ ] First real client through 1.1 and stage 2, both signed
- [ ] First list built from a signed page, and ten conversations from it
- [ ] Correct the must-haves with what those ten say
- [ ] 1.5, starting from the reviews and posts stage 2 collected
