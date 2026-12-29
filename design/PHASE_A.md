# Phase A: plan for the four parts

Approved on 29 December 2026, with changes. This version includes them.

A plan, not application code. The page designs are in `phase-a/shots/`.

| File in `phase-a/` | What it gives |
|---|---|
| `measure.py` → `numbers.json` | Charges missing for each change, and the receipt's lookup values |
| `facts.py` → `facts.json` | Cost of the repair test, and when TLC's files arrive |
| `baseline.py` | How well a lookup table does, printed |
| `chicago.py` | A small look at Chicago's data, printed |
| `build.py`, `shoot.mjs` | The page designs and their pictures |

## 1. Conflicts and bad ideas

| The brief says | What I found | Proposal |
|---|---|---|
| A model closes the wrong-charge gap | None of the known wrong-charge cases gives us labelled trips that still add up. C02: 0 of 17,201 do. The $0.80 tax: 0 of 7,986. Vendor 7: 104 of 230 do, but nobody knows whether those hold a wrong charge | Don't claim a catch rate for that case. Ask a question the data can answer: one bad trip, or a new rule? Show the security test apart, labelled |
| Train a model | A simple lookup is already right on 99.7% or more of `mta_tax` and `improvement_surcharge`. Adding zones gives 98.4–99.1% on `congestion_surcharge`. Only `extra` leaves clear room (89.7% for vendor 1, 94.1% for vendor 2) | Build the lookup first. Train only where it is weak. Expect "the lookup is enough" |
| Measure whether feedback helps repair | 42 first tries weren't approved. Only 10 have a settled "bad" label, from 3 independent groups. 6 more are labelled bad, but those labels can be challenged, so they don't count | Report it as a small study. Even with no fooling in 3 groups, the true rate could be as high as 71% |
| Blind test on Chicago | It doesn't suit. See part 5 | Use future TLC months, as rule 15 already says. Use a second dataset only to test the platform |
| A second dataset with no core code changes | `judge.py` is frozen and has New York's columns and vendor rules written in | Aim for zero changes in the data platform. Don't claim it for the referee |
| Detect replaced months | This means asking TLC again about files we already hold. The job never does that today | Approved: one small "has it changed?" request a month, with no download |
| Parquet or Iceberg | ADR 0002 chose Parquet because a month is never rewritten. Replaced months weaken that reason | Measure both, then write a new ADR |
| GitHub plans and deploys to AWS | ADR 0002 refused a deploy role because it could change the account | Two roles. One can only read, and never runs for forks. The other needs your click. The repository was created on 27 December 2026, so GitHub's newer identity format applies and the AWS rule must match it |
| dbt in the pipeline | The judge step isn't short of memory. AWS reported 2,999 MB of 3,008 MB in the first October run, but that seems to include copies of files that Linux can drop. A later October run measured 1,779 MB really in use, with 1,254 MB still available | Run dbt as its own step anyway, so a dbt problem can't stop a verdict |
| "Extend Monitor" | "Try it live" isn't in the new brief | Dropped. It was the riskiest and most expensive part, and saved results tell the story |

Another problem already exists. The job asks for one file on the 15th of each month. Of the 34 yellow files since January 2024, 20 carry a date too late for that check. After one late file, the job stays a month behind until someone runs it by hand. The dates may include later re-uploads, so 20 is the most it could be.

**The fix comes first in Phase B.** Check weekly. Load missing months in order, one file at a time, until caught up. Stop at the first refusal.

## 2. Part 1: data platform (Phase B)

**Question.** Can the pipeline survive late, changed, repeated and broken files?

**Design**

    settings file → raw (never changed) → clean (every row, or set aside with a reason) → reporting tables
                          ↓                         ↓                                         ↓
                      checksum             rows in = rows out + set aside            totals match to the cent

- One settings file per dataset: columns, types, meaning, units, row key, charges, total, tolerance, allowed values, expected arrival, owner.
- Each change to a file's columns gets one of three answers: continue, hold for a person, or stop.
- A replaced file is saved beside the first one. We show what moved and ask a person.
- One command rebuilds any range of months and can resume. Counts, totals and checksums prove the result.
- dbt builds the clean and reporting tables, with tests, descriptions and lineage.
- The first Terraform folder's state moves to private, versioned storage in S3 with a lock. I test a restore before trusting it.
- The new pipeline runs beside today's job. We switch only when both match, and the runbook says how to switch back.

**Simplest version worth building.** Yellow taxis on this computer: settings file, three layers, quarantine, rebuild command, seven failure tests on labelled copies, runbook. AWS comes second, with your yes.

**What could make it fail**
- TLC has no trip number, so there is no true row key. The file and row number identify a row. Trips that look identical are counted, never deleted.
- This computer had about 1.2 GB of memory free when I checked. Months must be built one at a time.
- Moving Terraform's state badly could make it lose track of real resources.

**Not using**
- Spark: one month fits in DuckDB on a laptop.
- Airflow: Step Functions already runs three steps a month.
- Kafka: files arrive monthly.

**Cost.** Nothing on this computer. Under $1 in AWS, to be priced again before each change.
**Cut first.** Iceberg, unless replaced months prove we need it. Then green taxis.

## 3. Part 2: analysis (Phase C)

**Question.** What broke our revenue report, and what should be fixed first?

**Design.** One table of trips by month, vendor and change, with three small lookup tables. KPI definitions, readable Athena SQL, a memo outline and the Impact page all use it.

**What the first look shows.** For each change, the latest month in its test files:

| Change | Charges missing if nobody updated the query | Share of that month |
|---|---|---|
| Improvement surcharge, Jan 2023 | $82.7 million | 99.8% |
| Congestion-zone fee, Feb 2025 | $41.9 million | 46.8% |
| Airport fee $1.75, May 2023 | $20.8 million | 20.5% |
| Airport fee $2.00, Apr 2026 | $18.4 million | 16.0% |
| New request source, Sep 2026 | $17.2 million | 13.8% |

**Simplest version worth building.** This ranking, the tables, the definitions and the Impact page. You build the dashboard and write the recommendation.

**What could make it fail**
- These are what-if figures. No real report lost this money.
- Changes overlap, so the figures can't be added up.
- $82.7 million covers January 2023 only, with an unchanged query. The home page's $112.4 million is a different measure: the trips one AI's fix still rejected, over all three test files (November 2022 to January 2023). The page says so.
- Ranking by dollars hides C02, which hit 17.8% of a much smaller taxi fleet.

**Cost.** Cents. **Cut first.** The Tableau version. One dashboard is enough.

## 4. Part 3: one bad trip, or a new rule? (Phase D)

**Question.** Is this one bad trip, or has the rule changed?

**Design**
- **Expected charges.** For each trip, work out what each charge should be from its time, zones, vendor and rate code. Never use the total, or any charge that gives the answer away. A test proves it.
- **Change detection.** Each day, for each vendor and charge, count how many trips miss their expected charge. A few scattered misses are bad trips. A lasting jump is a changed rule.
- **Compare against today's rule.** The monthly job lists a share that moves by 15 points or more between two files. Any new method has to beat it.
- Compare the ways to expect a charge in this order: fare rules, lookup table, linear model, boosted trees. Keep the simplest one that isn't clearly worse.
- Vendor 1 puts some fees inside `extra`, so it gets its own rules and its own results.
- A separate check file may turn APPROVE into NEEDS HUMAN. It can never approve or change a REJECT. Its results sit beside the frozen ones.

**What I measure, beside today's rule**

| Measure | Meaning |
|---|---|
| Changes found | Of the real changes a method like this could see, how many it flags |
| Days until detection | From the first day of the change to the flag |
| False alarms per year | Flags with no known change behind them |

The files arrive monthly, so I report two delays: days of trips needed, and days until the file was available.

**Splits.** By time only, committed before any training. Each day is judged using earlier days only.

**What was already seen.** All 12 changes (C01 to C12) and the 7 unexplained ones (U01 to U07). I found them before writing this plan, so no past month is a blind test. C01 to C08 were also used to tune the referee. February and March 2024 were used for the first lookup test. Only TLC months published from now on are unseen.

**Simplest version worth building.** The lookup, plus a daily count of misses with one threshold.

**What could make it fail**
- There are few real changes. Each one found or missed moves the score a lot.
- A flag with no known change may be a real change nobody has explained. I list each one and don't call it an error without checking.
- A change that starts very small, like C06 and C11, may stay hidden for weeks. Today's rule missed both.
- The check could send good fixes to a person. I report how many.

**Cost.** Nothing. It runs here, one heavy job at a time.
**Cut first.** Boosted trees, then the linear model.

## 5. Part 4 and the blind test (Phases E and F)

### Repair loop

**Question.** Does evidence help an AI repair its fix, or teach it to fool the referee?

**Design.** The same saved first try goes three ways: no feedback, "tests failed", or the referee's evidence. Up to two retries each. Every retry is scored against the frozen reference. Fooling is reported first.

| Which first tries | Retries | At first-try prices |
|---|---|---|
| The 10 with a settled "bad" label | 60 | $2.83 |
| All 42 not approved | 252 | $13.09 |

Retries carry longer prompts, so I'd plan for up to $20 for all 42. That is a guess until I count the tokens.

**Simplest version worth building.** Those 10 fixes, three ways. Then stop and look. The good fixes come next, because they show whether feedback breaks work that was already right.

**What could make it fail**
- A few retries per case are noisy, and three groups are few. The page must show the 71% limit beside any result.
- The code is public, so a model may have seen the referee.
- Claude built this and is also one of the models tested. The page must say so.

**Models.** The first tries came through the gateway. Using the same models there keeps the test fair. Bedrock's price pages list some of these model families, but I couldn't confirm the same versions. I'd check your account before Phase E and compare cost, choice and setup then.

**Cut first.** Models, never the three kinds of feedback.

### Blind test

**Chicago doesn't suit.** I read its column list and one 15-minute slot on each of 11 dates (4,042 trips).
- The city says the total is the sum of fare, tips, tolls and extras. In the samples it is often exactly $0.50 higher: 52 of 207 trips in January 2024, and 257 of 372 in November 2026. No published column holds that $0.50.
- It is one live table, not a new file each month, so it doesn't break the way monthly files do.
- Times are rounded to 15 minutes. The samples show few clear changes.

**Washington DC** publishes monthly taxi files. Nobody opens that data yet, so it stays unseen.

**Proposal.** Split the two claims:
1. **Referee:** freeze it now, and publish the test plan. Then use TLC months published afterwards. This is truly blind, but it depends on real changes arriving.
2. **Platform:** load a second dataset and count the core lines that changed.

Until enough real changes arrive, we can claim "tested on 12 real changes in 8 independent groups, 3 of them held out". We can't claim "works on any dataset".

**Cost.** Nothing until a change arrives. Then about $1 or less for each change, going by the first round's $4.74 for 12.

## 6. Pages

- Today's menu: Home, Play, Explore, Monitor, Code.
- New menu: Play, Fixes, Impact, Monitor, Code. The name FixReferee links home, and Explore becomes Fixes.
- "Which charge is wrong?" sits inside Play. "Can an AI repair its own fix?" sits inside Fixes. The data view is a tab in Monitor.
- Dashed boxes mark what isn't measured yet. No number is a placeholder.
- The speed limits stay as they are.

| Page | Desktop | Phone |
|---|---|---|
| Impact | `shots/impact-desktop.png` | `shots/impact-phone.png` |
| Which charge is wrong? | `shots/charge-desktop.png` | `shots/charge-phone.png` |
| Can an AI repair its own fix? | `shots/repair-desktop.png` | `shots/repair-phone.png` |
| Monitor, data view | `shots/monitor-data-desktop.png` | `shots/monitor-data-phone.png` |

## 7. Money

| | Spent | Planned, at most |
|---|---|---|
| First AI fixes | $4.74 | |
| AWS launch | $0.01 | |
| AWS storage | | about $0.12 a month |
| Phases B to D | | under $2 |
| Repair test | | $20 |
| Blind test | | $5 |
| **Total** | **$4.75** | **about $32 of $75** |

## 8. Decisions

| Question | Your answer, 29 December 2026 |
|---|---|
| May the job ask TLC once a month whether one saved file has changed? | Yes, with no download |
| Drop "Try it live"? | Yes |
| May GitHub have a read-only AWS role? | Yes |
| And a deploy role? | Later |
| Use future TLC months for the blind test? | Yes |
| Open the Washington DC data? | Not yet |
| Gateway or Bedrock? | Open. Decide in Phase E |
