# FixReferee

**A data fix can pass every ordinary test and still be wrong. FixReferee checks it against the original data before anyone trusts it.**

**The problem.** In December 2022 a New York taxi surcharge rose to $1.00, and a data-cleaning query began marking trips that paid it as invalid. An AI model wrote a fix and said it solved this. The fix passed all {dbt_tests} ordinary dbt tests. It still marked {millions_of_trips} real trips, worth {money} in charges, as invalid.

**The result.** I scored {built_on} real AI fixes for changes like this: {bad_fixes} were wrong, {good_fixes} were good and {unsettled_fixes} couldn't be settled. dbt's ordinary tests approved all {bad_fixes} wrong ones. FixReferee approved none of them. Of the {good_fixes} good fixes it approved {good_approved}, sent the other {good_asked} to a person and rejected none.

**The biggest limit.** It sent {built_on_human} to a person, and I built it using these same changes, so this isn't a fair test. [A later test](docs/held-out.md) doesn't settle the question either: all {challenged} fixes labelled bad in it can be challenged.

**[See it: miss one fee and watch the report shrink](https://fixreferee.vercel.app)** · **[Try it: judge a real AI fix yourself]({live_site})**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/results-dark.svg">
  <img src="docs/img/results-light.svg" alt="Bar chart comparing three dbt setups with FixReferee on bad fixes approved, good fixes rejected and fixes sent to a person">
</picture>

By **Saadhvik Muddana** · [github.com/saadhvik](https://github.com/saadhvik)

## One fix, in detail

In December 2022, New York's taxi improvement surcharge rose from $0.30 to $1.00, and a data-cleaning query began marking every trip that charged it as invalid. I asked six AI models for a fix. GPT's fix left those trips just as the old query did, invalid, while claiming to accept them:

| | |
|---|---|
| **What it said** | “{said}…” |
| **What its code did** | `{query_line}`, which still does not allow $1.00 |
| **What it left broken** | {trips} genuine trips still marked invalid, worth {exact_money} in total charges, net of refunds |
| **dbt's {dbt_tests} ordinary tests** | ✅ all passed |
| **FixReferee** | ❌ **REJECT**: {still_failing} genuine trips in the new file still fail, and {wrong_totals} trips are accepted with totals that don't add up |

FixReferee checks a proposed fix against the original files and answers **APPROVE**, **REJECT** or **NEEDS HUMAN**. It never merges anything. **[See it reject this fix on a live pull request](https://github.com/saadhvik/fixreferee/pull/1).** All data is real: NYC taxi files, real changes and unedited AI replies.

## The live site

[Play five rounds]({live_site}/play/), [read every fix]({live_site}/fixes/), [see what a missed rule change would leave out]({live_site}/impact/), [see each month's check]({live_site}/monitor/) or [look at the data]({live_site}/monitor/data/).

<a href="{live_site}"><img src="docs/img/site-desktop.png" width="640" alt="The home page on a desktop: the first AI fix, a real taxi receipt, and buttons to approve or reject"></a>
<a href="{live_site}/monitor/"><img src="docs/img/site-phone.png" width="185" alt="The Monitor page on a phone: the newest month's verdict"></a>

## The reports

The same trips, for people who would rather open a report than a query:

- **[Power BI](powerbi/README.md):** what a report loses when its query misses a rule change, how fast anyone could have noticed, and what to do first.
- **[Tableau](tableau/README.md):** are the city's yellow taxis growing? Two ways of counting disagree, and the records explain why.
- **[The showcase](https://fixreferee.vercel.app):** the story as a website. Switch a rule off and watch the trips fall out of the report. [How it is built](showcase/README.md).

<a href="powerbi/README.md"><img src="showcase/public/report/summary.webp" width="415" alt="The Summary page of the Power BI report: checking daily leaves far less out than checking monthly, with five actions in a table"></a>
<a href="tableau/README.md"><img src="tableau/dashboard.png" width="320" alt="The Tableau dashboard: all charges rise on a year earlier while metered trips fall"></a>

## How it works

```mermaid
flowchart LR
  PR["Proposed query"] --> S["Sandbox<br>no network, no secrets"]
  T["Today's query"] --> S
  F[("Original TLC files")] --> S
  S --> R["Referee<br>frozen rules, no AI"]
  F --> R
  R --> A["APPROVE"]
  R --> X["REJECT<br>the files prove it wrong"]
  R --> H["NEEDS HUMAN<br>not proven either way"]
  A --> P["A person decides"]
  X --> P
  H --> P
```

The main idea: each trip reports its total. If the charges add up to it, the trip is genuine, and a fix that rejects it is wrong. [All the rules](docs/referee.md).

## On a pull request

The [GitHub Action](action.yml) runs the proposed query in the sandbox and comments the verdict. This is its comment on GPT's fix, on [the live pull request](https://github.com/saadhvik/fixreferee/pull/1), which stays open and unmerged:

<blockquote>

{comment}
</blockquote>

The Action and the referee come from the main branch, so a pull request can't change its own judge. [Why it is built this way](docs/adr/0001-pull-request-check.md).

## Running on AWS

The [site]({live_site}) and a weekly check are live, built with Terraform for about {aws_total} a month. The check asks TLC for each month it doesn’t have yet, one file at a time, lists what changed, and has the same frozen referee judge the query in use. {live_schedule}. Its first run, on October 2026, gave **{rh_verdict}**: {rh_why} ({rh_trips} trips). [What is running, what it costs and how to remove it](docs/aws.md).

## The three limits that matter most

1. **It has not passed a fair test yet.** The chart shows the fixes it was built on. On {held_fixes} later fixes it approved {held_false_approvals} "bad" ones, but all {challenged} of those labels can be challenged. A second count, **decided after scoring**, marks them unknown and leaves {after_bad} bad fixes. That says nothing about false approvals.
2. **One extra dbt test also catches the GPT fix:** "accepted trips must add up to their total". It approves {total_test_misses} bad fixes in the chart.
3. **Some of its agreement with the labels is built in.** Both use the rule that a trip whose total adds up is genuine. Claude, which drafted the references and the referee, is also one of the models tested.

[All the limits, with numbers](docs/limits.md)

## What this shows

- **Data engineering:** handling real schema and fee changes in monthly files, running untrusted SQL in a locked-down container, and a pull request check that can't be changed by the pull request it judges.
- **Data science:** rules and answers frozen before a held-out test, exact confidence intervals on independent groups, and a result I report even though it doesn't settle the question.
- **Analytics:** reconciling every trip's charges to its total, turning a one-line mistake into a dollar figure, and tracing each published number to a file.

## Try it

You need Python 3.12, Docker with 6 GB free, and three TLC files. The downloader asks for one file at a time and stops if TLC refuses.

```bash
docker build -t fixreferee-sandbox sandbox
python src/fixreferee/fetch.py tlc yellow_tripdata_2022-11.parquet yellow_tripdata_2022-12.parquet yellow_tripdata_2023-01.parquet
PYTHONPATH=src python -m fixreferee.check_pr --before examples/c01/clean_trips.sql --after examples/c01/gpt_fix.sql \
  --path examples/c01/clean_trips.sql --data tlc --new-file yellow_tripdata_2022-12.parquet --out out
```

## Licence

The code is under the [MIT licence](LICENSE). The trip data is not mine. It is published by the [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), and the licence does not cover it or the AI models' replies.

[The real changes](docs/real-changes.md) · [The data](docs/data-card.md) · [The project's rules](docs/rules.md) · [The data platform](docs/adr/0003-data-platform.md) and [its runbook](docs/runbook.md)

<sub>Every measured number here is filled in from `results/` by `python -m fixreferee.readme`, and a test fails if they drift apart.</sub>
