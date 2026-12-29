# People finder

The first Signals engine. It has two general tools and three specialists:
- **Look up a person.** Give it a name, a LinkedIn profile or a work email and it returns a professional profile, with the source and a confidence for every field.
- **Find people.** Describe the people you want in a sentence, such as "B2B marketing leaders in Texas at companies with 50 to 200 staff". It returns a list of matching LinkedIn profiles. You can look up any of them, or export the list.
- **Leads.** Buyers who fit your customer profile and have a reason to talk now: new in role, their company is hiring or just raised money, or they posted or commented about your topic.
- **Job seekers.** People looking for work, by role, place and experience, with a self-check that says how many matches are likely real.
- **Influencers.** Creators by niche, place, audience size and engagement, across Instagram, TikTok, YouTube, X and LinkedIn.

## Specialists

Each takes a sentence, read it into a brief, gather evidence from several sources, keep the people who fit, and rank them. Every row says why it's there, with the source link and date of each signal, or why it isn't a match. Every run is saved in `out/runs/` and can be exported to CSV.

```bash
python3 find.py field       "urban analysts in the United States"
python3 find.py field       "like https://www.linkedin.com/in/<someone>"
python3 find.py leads       "heads of marketing at B2B SaaS companies in Texas that are hiring"
python3 find.py market      "propheus.com, United States"
python3 find.py product     "https://propheus.com/digital-atlas"
python3 find.py jobseekers  "marketing people in Bangalore looking for jobs, max 3 years experience"
python3 find.py influencers "fitness creators in Sydney on Instagram with 10k-100k followers"
```

Options: `--parse-only` and `--dry-run` spend nothing; `--budget` caps the run (default US$0.50; job seekers US$0.25); `--count`, `--csv FILE`, `--json`. Follow-ups on a saved run: `find.py follow <file> check --n 20` (job seekers: read more profiles) and `find.py follow <file> emails --n 10` (leads: work emails, up to US$0.05 each).

Prices here are treg's list prices on 29 December 2026. Until 18 December it charged less (US$0.025 for a page of the lead search, now US$0.10), and the test runs described below were paid at those rates. The same run can now cost up to four times as much, so raise `--budget` or expect fewer people. Finding similar companies used to be free and is now US$0.0245 a search.

Prices will move again. When a tool charges more than the engine expects, the rest of that run counts it at its real price, so it stays inside the budget.

Each specialist also has a Claude Code agent in `.claude/agents/` at the repository root (`field-finder`, `leads-finder`, `market-mapper`, `product-users-finder`, `job-seeker-finder`, `influencer-finder`). Ask Claude Code for leads, job seekers or influencers and it uses the matching agent: it checks how the engine read the request, states the cost, runs it, judges the results, refines once if they're thin, and reports coverage, the top matches, the CSV and the cost.

### Field and lookalikes

Two ways in: name a field or role and a place ("urban analysts in the United States") to find the people who work in it and how many there are; or paste someone's LinkedIn profile ("like https://www.linkedin.com/in/…") to find more people like them. Add "200 people" for a longer list, "no researchers", or words that steer a lookalike search ("but more senior", "in consulting").

For a field, Claude writes the field's own titles and close variants, the wider discipline's titles, the broad titles its people also hold, phrases specific to it, namesakes to leave out (Urban Outfitters), descriptions for a semantic search, and research topics. For an example, the profile is read (about US$0.004) and Claude writes what makes someone alike: the job and its title variants, years of experience, skills, the kind of employer and its LinkedIn industries, education.

| Source | What it finds | Cost |
|---|---|---|
| LinkedIn lead search on the titles | The core list, in the place; its total says how many hold the titles. For an example, filtered to their years of experience and their employer's industries | US$0.10 for 25 |
| LinkedIn lead search on the wider discipline's titles (field only) and on broad titles with the field's phrases | Its size, and a "Data Analyst" who does urban analytics | US$0.10 for 25 |
| Exa and Parallel people search from the descriptions | People whose titles no filter would guess, with their work and education history | about US$0.03 for 25; US$0.005 for 100 |
| OpenAlex (field, or an academic example) | Researchers publishing in the field since three years ago, with institution, career stage and papers | free |
| The example's employer, and the profile's "people also viewed" (example only) | People in similar roles there, people who held them there before, and LinkedIn's own similar profiles | US$0.10 for 25; free |

Claude checks everyone: in the field (core, near, or not) with a reason, or, for an example, how alike they are (0-3) with what is the same and what differs; the closest whose history isn't known yet are read and checked again (about US$0.006 each). A lookalike list keeps at most three people from one employer. People outside the place are set aside only when their location names another country. The notes give the field's size; "Find more" pages further through the title search (about US$0.10 for 25), and "Find work emails" works as in the other tabs.

Tests: "urban analysts in the United States" found that about 198 people in the US hold an urban-analyst title, 270,000 hold the wider discipline's titles, and 16,500 broad titles mention urban analytics; 168 of 290 people were judged in the field, 63 shown (13 of them researchers), for US$0.22. "Like" a city-government spatial data analyst found 45 of 209 alike, in city data offices from Fort Worth to Minneapolis, for US$0.31.

### Leads

**Give it your website.** `python3 find.py leads "acme.com"`. This is the method to use; the sentence-only path below it finds signals first and qualifies afterwards, and most of what it finds are vendors and consultants.

1. **Who buys.** It reads the homepage and up to four more pages (customers, solutions, about, product; US$0.00025 a page). It looks the company up for free, and finds companies like it (US$0.0245), which are mostly its competitors. Claude then writes the profile: what it sells, the buyer companies, industries, sizes, countries, buyer titles, the customers the site names, and up to 10 competitors.
2. **Competitors' customers.** For six competitors it reads their customers and case-study pages and runs two web searches (about US$0.0004 each). For the first three it also takes PredictLeads' list of websites that name it as a vendor (US$0.04 a competitor). Claude keeps the real customers and drops investors, partners, media and the like.
3. **More companies.** It finds companies like those customers (US$0.0245 for 25) and LinkedIn companies in the buyer industries and sizes (US$0.004 for 50).
4. **Fit.** It leaves out the seller, its competitors and its own customers. Claude judges every remaining company as a buyer, competitor, partner or not a fit, with a reason.
5. **Buyers.** At the companies that fit, LinkedIn lead search looks for the buyer titles, 25 companies a call (US$0.10 a page), keeping at most three people a company. Claude checks each title is the person who chooses or signs.
6. **Timing.** It records whether the company uses a competitor, is hiring for a role that implies the need (LinkedIn jobs, last 30 days), or the buyer is new in role. People are ranked by company fit, buyer fit and timing.

**Name the competitor that matters:** `"acme.com vs rival.com"`. That competitor gets the deep treatment:
- every case study linked from its customer pages is read;
- six web searches run, leaving out press that only cites its data;
- PredictLeads vendor links are added;
- LinkedIn people in the buyer roles who name it on their profile are found (US$0.10 for 25). Each one is confirmed by reading the profile (about US$0.006 each) and marked as a user or as a former employee.

These people come first in the results, and their companies count as the competitor's customers. With `--csv`, the judged companies go to a second file, `<name>-companies.csv`, with the evidence for each.

Add words to steer it: `"acme.com, retail chains in the United States"`. `"acme.com at a.com, b.com"` searches exactly those companies; `"acme.com like a.com, b.com"` finds more like them. A run costs about US$0.10 to 0.25 on treg and 2 to 5 minutes. Claude's part runs through the `claude` command under your own Claude Code sign-in, and its answers are cached, so a rerun costs little. Each run saves the profile (`icp`) and every judged company (`accounts`) with the people.

Test runs:
- **gong.io:** 33 of 44 people were buyers, such as CROs and VPs of Revenue Operations at BambooHR, Workday, Dayforce and Stripe. It cost US$0.09.
- **propheus.com:** 57 of 66 were buyers, mostly heads of real estate and strategy at Kroger, Costco, Albertsons, CAVA, Gap and Advance Auto Parts. T-Mobile and Jack in the Box came through as customers of CARTO and Foursquare. It cost US$0.22.

**From a sentence.** The brief names the buyer (role, seniority, place, company size, industry) and, optionally, signals and a time window. With no signal named, it looks for buyers new in their role and checks whether their companies are hiring.

| Signal | Source | Price |
| --- | --- | --- |
| New in role | LinkedIn lead search, changed jobs in the last 90 days | US$0.10 for 25 |
| Hiring | LinkedIn job posts by place and role, or for the companies already found (25 companies a call) | US$0.0005 a call |
| Funding | A feed of rounds from US and European news, kept when country, size and industry fit | under US$0.001 a round |
| Posting | LinkedIn posts on the topic, and comments on the busiest of them | US$0.001 for 50 posts |

In a London test on "marketing attribution", none of the 94 people posting or commenting was a London CMO or head of marketing. They were mostly vendors and people elsewhere. Starting from the website avoids this.

### Market map

Give a website or a category, and a country: `propheus.com, United States`. It maps the category, then finds a simple set of leads in each kind of customer and size:

1. **Providers.** Claude lists vendors in the category; web searches and a lookalike database (US$0.0245 a search, four or five a run) add more. Each is checked from its free company record and marked as a direct competitor, an adjacent provider, or too far afield (dropped).
2. **Customer types.** The direct competitors' industry, solution and customer pages are read. Claude groups who they serve into 6-12 segments (commercial real estate, retail, logistics...), each with its LinkedIn industries, the titles that choose it, pay for it or use it every day, and the customers the providers name.
3. **Companies by segment and size.** LinkedIn company search for each segment in three sizes: small (11-200 staff), mid-sized (201-1,000) and large (over 1,000). The providers' named customers come first, with the page that names them. Claude checks the top 15 in each cell, and each likely buyer's size is confirmed from its company record (free).
4. **Leads.** Up to 5 companies per segment and size (`3 per size` changes it). Large and mid-sized companies are searched for the segment's titles; small ones for owners and leaders. At most two people per company, each checked by Claude.
5. **Timing.** Named as a customer by a provider (with the page), hiring for the related roles this month (every work word of the title must match, so "Operations Site Lead" doesn't count for "Site Selection Analyst"), new in role within six months.

The CSV comes with `-providers.csv`, `-segments.csv` and `-accounts.csv` beside it; the web page shows the segment and size grid and the provider list above the leads, with filters by segment and size, and downloads for each table. Test on propheus.com in the US: 64 providers (15 direct), 11 segments, 1,740 companies (232 likely buyers), and 73 of 115 people judged the buyer, 43 of them at a provider's named customer, for US$0.58 of treg calls and about 7 minutes.

### Product users

Give a product's page: `https://propheus.com/digital-atlas`. It reads the page and up to five pages it links to; Claude says what the product does, how it's used (MCP, API) and where its data is live. Then four groups:

| Group | How | Cost |
|---|---|---|
| Practitioners using AI | LinkedIn lead search for the product's user titles with an AI word on the profile (MCP, Claude, LLM, AI agents); each profile is read to confirm it, ignoring other meanings ("MCP" as Master of City Planning, a person named Claude) | US$0.10 a search, about US$0.006 a profile |
| Posting about it | LinkedIn posts from the last three months, and commenters on the busiest | US$0.004 a search |
| Builders | Web search for GitHub repositories doing the same job (MCP servers, agents), then the owners' GitHub profiles; an organization's account is listed but doesn't count as a person | about US$0.006 a profile |
| Academics | Recent papers from OpenAlex (free) on the product's research topics, judged by Claude; their authors, with h-index, institution, papers, and any commercial data they used (SafeGraph, Data Axle) that the product could stand in for; at most two authors per paper | free |

Posts are judged by Claude before their authors are kept, and commenters come only from relevant, busy posts; the keepers' profiles are read for place and employer. People at the maker or at a competitor (Claude lists the competitors from the page) are set aside, as are practitioners from posts who work outside the countries where the data is live. Someone found in two groups is merged into one row and ranks higher. Academics show their career stage (from h-index), lead-author papers, and their institution's domain, so the work-email follow-up can find an institutional address.

Say `academics only`, `builders`, or `30 each` to narrow it. Test on Digital Atlas: 39 people pass (15 practitioners naming AI tools, 5 from posts, 4 builders, 15 academics) for US$0.35 of treg calls and about 3 minutes.

### Job seekers

It looks where job seekers say so themselves: headline phrases ("seeking opportunities", "aspiring", "fresher"), posts from the last 30 days ("I'm open to work"), and the open-to-work badge. It reads profiles to check experience and place, starting with any read in the last 30 days, which cost nothing. Then it reads a random sample of the matches judged only from their headline. If at least 8 are read, it gives an estimate with a range: "about 150 of 242 likely real (130 to 170)".

### Influencers

It picks platforms for the niche when the sentence names none: LinkedIn, X and YouTube for business topics; Instagram, TikTok and YouTube for lifestyle; YouTube, X and Instagram for finance; YouTube, X and TikTok for tech.

| Platform | Source | Price |
| --- | --- | --- |
| Instagram, TikTok, YouTube | A creator database searched by what creators post about, with follower, place and engagement filters | about US$0.007 a creator |
| YouTube | YouTube's own channel search | US$0.001 a page |
| X | X's people search; place checked on each account's location | US$0.0003 a page |
| LinkedIn | Authors of last month's posts on the niche, ranked by reactions and comments per post; profiles read for place and followers | US$0.001 for 50 posts, about US$0.006 a profile |

It keeps people, not brands: a name such as "Academy" or "Pvt Ltd", or a bio that speaks as "we" without "I", reads as a business. It does that unless the sentence says brands are fine. With no audience given, the floor is 1,000 followers. On LinkedIn the floor is 10 reactions and comments a post. Contact emails are only those a creator lists publicly for work.

## Web page

```bash
python3 app.py          # opens http://127.0.0.1:8787
```

The page has five tabs: the two below, and one per specialist (Leads, Job seekers, Influencers). A specialist tab takes a sentence and a spending cap. It then shows how it read the sentence, notes on what it searched, a self-check where there is one, and each person with their reasons. A row that isn't a match says why. "Check more profiles" (job seekers) and "Find work emails" (leads) continue a saved run. Export CSV gives every column.

**Look up a person.** One search box takes a name, a LinkedIn link or a work email. Company and location are optional.
- **Result card:** every field shows its confidence and source. The work email has a copy button.
- **Several matches:** if a name fits more than one person, it lists them with a "This person" button on each.
- **Past lookups:** a sidebar reopens them at no cost.
- **Balance:** your treg balance is shown in the header.

**Find people.** Write a sentence and press Search.
- **How it read your sentence.** The page shows the filters it took from your sentence: keywords, place, seniority, job function, company size, years of experience, signals and how many people. "Edit filters" lets you correct any of them and search again.
- **Results table.** Each row has the person's name, linked to LinkedIn, plus their role and location. A row also shows any of these signals:
  - open to work;
  - hiring;
  - new in role (under six months);
  - open profile, which means anyone can message them on LinkedIn for free.
- **Next steps.** "Look up" runs the full lookup for one person. Tick several and "Look up selected" finds their work emails and profiles two at a time, about US$0.02 each. "Export CSV" downloads the list, including any emails found. "Load more" fetches the next page.
- **Past searches.** The sidebar reopens them at no cost.

The server only listens on your own machine (127.0.0.1) and refuses requests from other websites. That's because results contain personal data and every lookup spends treg credit. Stop it with Ctrl+C.

## Command line

```bash
python3 people_finder.py --linkedin https://www.linkedin.com/in/<handle>
python3 people_finder.py --name "Jane Citizen" --company "Acme"      # or --domain acme.com.au, --location Sydney
python3 people_finder.py --email jane@acme.com.au
```

A name on its own often matches several people. The engine then lists the candidates and stops; re-run with `--pick N`, or add `--company` or `--location`. It never guesses between two people.

To find people from the command line:

```bash
python3 prospect.py "B2B marketing leaders in Texas"
python3 prospect.py "CMOs at companies with 50-200 employees in Austin, TX" --csv cmos.csv
python3 prospect.py "product designers in London open to work" --count 50
python3 prospect.py "heads of sales at SaaS startups in Sydney who changed jobs recently" --parse-only
```

`--parse-only` shows how it read the sentence without spending anything. `--mode quick|detailed` overrides its choice of search.

## How "Find people" works

The sentence is read by rules in `prospect.py`, with no AI model and no cost. They pick out these parts:

| Part | Examples it understands |
|---|---|
| Place | US states and their codes ("Texas", "in TX", "Austin, TX"), countries, regions (APAC, EMEA, DACH, Nordics), large cities in the US, UK, Europe, Australia and Asia. Any other capitalised place after "in" is checked against LinkedIn. |
| Seniority | CMO, CEO, C-level, VP, director, head of, manager, founder, owner, senior, junior. "Leaders" and "executives" mean director and above. |
| Job function | Marketing, sales, engineering, IT, finance, HR, operations, product, legal, customer success, design and 15 more |
| Company size | "50-200 employees", "under 50 staff", "1000+ employees", startups, SMBs, mid-market, enterprises |
| Experience | "10+ years of experience", "3-5 years experience" |
| Signals | "changed jobs recently", "new in role", "posting on LinkedIn", "open to work", "seeking opportunities", "hiring", "open profiles" |
| Company | "at Atlassian", "at Bank of America" |
| How many | "find 50 ..." (default 25, maximum 100) |

Everything else becomes keywords. A place is turned into a LinkedIn location ID with a free lookup.

It then runs one of two LinkedIn searches:

| Search | Filters it can apply | Cost (US$) |
|---|---|---|
| Quick (LinkedIn people search) | Keywords, one place, company name | about 0.004 for 10 people |
| Detailed (LinkedIn lead search, the Sales Navigator filters) | All of the above, plus seniority, function, company size, experience, several places, changed jobs in the last 90 days, posted in the last 30 days, open profile | about 0.025 for 25 people |

It uses quick search unless the sentence needs a detailed filter, and says why on the page.

**Open to work and hiring.** No LinkedIn search can filter on these. The engine adds a keyword ("seeking opportunities" or "hiring") and then checks each person's profile, at about US$0.006 a person. A row counts as confirmed if the person shows the LinkedIn badge, or if their own headline says so. Rows that aren't confirmed are dimmed and marked.

**Job-seeker sweep.** When the sentence asks for people looking for work, and has no filter that needs the detailed search, the engine runs the phrases job-seekers put in their headlines: "seeking opportunities", "looking for opportunities", "actively looking", "aspiring", "fresher" and "graduate seeking". Each is combined with the role and place. A person counts when their headline says they're looking and names the role. This costs about US$0.0001 a person, and in a Bangalore marketing test it found 27 times as many matches as the badge check alone.

**Experience limits.** LinkedIn's experience bands are coarse, and its filter is loose: "max 3 years" can only ask for "3-5 years" and below. When the sentence sets a limit, the engine works out each person's career length from the earliest job on their profile. Anyone more than half a year over the limit is not a match. That check costs about US$0.006 a person, so a large list is first judged from the headline ("fresher", "student", "MBA 2026" read as junior; "manager", "senior", "8 years" as too senior), and "Check experience" confirms more within your budget. In a sample of 15 junior-looking headlines, 9 were within three years of their first job. The rest were career-switchers who call themselves freshers in marketing. People who show open to work only to recruiters can't be seen by any tool. Expect about a third of the rows to be confirmed.

## What a lookup finds

| Field | How | Typical cost (US$) |
|---|---|---|
| Name, headline, current role, other current roles, location, career, education, skills, followers | LinkedIn profile (HarvestAPI, falling back to treg's routed profile lookup) | 0.002 |
| LinkedIn profile from a name | LinkedIn people search, scored on name, company and location | 0.004 |
| LinkedIn profile from a work email | treg's routed reverse-email lookup | 0.02 to 0.04 |
| Company: domain, industry, size, headquarters, description | treg's routed company enrichment, from the employer's LinkedIn page or domain | 0.001 to 0.02 |
| Work email, with a deliverability check | treg's routed email finder (35 providers, cheapest first) plus a verifier; must match the company domain | 0.001 to 0.05 |
| Public profiles: X, GitHub, YouTube, Medium, Substack, Crunchbase, personal website | Websites listed on their LinkedIn profile (high confidence), then Google results whose title carries their full name (high when the company or headline also appears, medium otherwise) | 0.001 |
| Web mentions: news, talks, bios | Google results for their name and company | 0.001 |

A lookup usually costs US$0.01 to 0.02. `--budget` caps it (default US$0.15), and each routed call carries its own ceiling. Results are cached for 30 days in `out/cache/`, so a re-run is free; `--fresh` ignores the cache. `--dry-run` lists the calls without spending anything.

Output is a Markdown card on screen and a JSON record in `out/<name>-<date>.json`. Use `--json` to print the record.

## What it does not collect

The engine does not collect:
- personal phone numbers;
- home addresses;
- personal email addresses bought from data brokers;
- family members;
- dates of birth;
- personal Instagram, Facebook or TikTok accounts.

This is deliberate. Outreach from Signals is business-to-business, and these fields are where the legal risk sits:
- **Commercial email in Australia.** The Spam Act 2003 requires consent. A work address the person publishes supports inferred consent only for messages relevant to their role.
- **Calls and texts in Australia.** Calling or texting a mobile number runs into the Do Not Call Register.
- **Personal information.** The Privacy Act limits collecting it beyond what the purpose needs.
- **EU and UK contacts.** Outreach needs a lawful basis under GDPR.

## Before using results for outreach

- **Suppression list.** Put opted-out people, customers you don't prospect, and anyone else who must never be looked up in `suppress.txt` (copy `suppress.example.txt`). It is checked before any paid call, and again once the person and their company are known.
- **Unsubscribe.** Every message needs a working unsubscribe, and the address goes on the suppression list when someone uses it.
- **Medium-confidence fields.** These matched on name only. Check them before use.

## Requirements

- Python 3.9 or later, standard library only.
- The [treg](https://treg.to) CLI, signed in (`treg login`). treg holds the provider keys and bills the team balance.

The suppression list also applies to "Find people": anyone on it is left out of the results.

`out/` and `suppress.txt` are git-ignored because they hold personal data. Keep it that way.
