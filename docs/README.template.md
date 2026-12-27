# FixReferee

**An AI said it fixed the pipeline. dbt's tests passed. The fix still threw out {money} of real taxi trips.**

In December 2022, New York's taxi improvement surcharge rose from $0.30 to $1.00, and a data-cleaning query began rejecting every trip that charged it. We asked six AI models for a fix. This is GPT's:

| | |
|---|---|
| **What it said** | “{said}…” |
| **What its code did** | `{query_line}`, which still rejects $1.00 |
| **What it left broken** | {trips} genuine trips still rejected, worth {exact_money} in total charges, net of refunds |
| **dbt's {dbt_tests} ordinary tests** | ✅ all passed |
| **FixReferee** | ❌ **REJECT**: {still_failing} genuine trips in the new file still fail, and {wrong_totals} trips are accepted with totals that don't add up |

FixReferee checks a proposed fix against the original files and answers **APPROVE**, **REJECT** or **NEEDS HUMAN**. It never merges anything. All data is real: NYC taxi files, real changes and unedited AI replies.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/results-dark.svg">
  <img src="docs/img/results-light.svg" alt="Bar chart comparing three dbt setups with FixReferee on bad fixes approved, good fixes rejected and fixes sent to a person">
</picture>

**Where it loses:** it sends {built_on_human} fixes ({built_on_human_share}) to a person. dbt sends none.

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

The [GitHub Action](action.yml) runs the proposed query in the sandbox and comments the verdict. This is its comment on GPT's fix, from a local run:

<blockquote>

{comment}
</blockquote>

The Action and the referee come from the base branch, so a pull request can't change its own judge. [Why it is built this way](docs/adr/0001-pull-request-check.md).

## Honest limits

- **The chart is not a fair test.** Those fixes were used to build the referee. Only {bad_groups} independent groups of changes had a bad fix, so its true false-approval rate by group could still be as high as {groups_upper}.
- **The held-out test doesn't settle it.** On {held_fixes} later fixes it approved {held_false_approvals} bad ones (dbt: {held_dbt}), rejected {held_false_rejections} good ones and sent {held_human} to a person. But all {challenged} "bad" labels can be challenged. A second count, **decided after scoring**, marks them unknown. That leaves {after_bad} bad fixes, so it says nothing about false approvals. [Both counts](docs/held-out.md).
- **One extra dbt test also catches the GPT fix:** "accepted trips must add up to their total". It approves {total_test_misses} bad fixes in the chart.
- **GPT's fix didn't break those trips.** The old query already rejected them. The fix claimed to repair them and didn't.
- **The labels and the referee share a rule,** that a trip whose total adds up is genuine, so some agreement is built in. Against the older labels it approved {v1_false_approvals} bad fixes and rejected {v1_false_rejections} good ones.
- **The builder is also a contestant.** Claude Opus 5.6 drafted the reference fixes and the referee, and is one of the six models tested. A person approved the references.
- **It only knows NYC taxi files.** The Action has not run on GitHub yet.

## Try it

You need Python 3.12, Docker with 6 GB free, and three TLC files. The downloader asks for one file at a time and stops if TLC refuses.

```bash
docker build -t fixreferee-sandbox sandbox
python src/fixreferee/fetch.py tlc yellow_tripdata_2022-11.parquet yellow_tripdata_2022-12.parquet yellow_tripdata_2023-01.parquet
PYTHONPATH=src python -m fixreferee.check_pr --before examples/c01/clean_trips.sql --after examples/c01/gpt_fix.sql \
  --path examples/c01/clean_trips.sql --data tlc --new-file yellow_tripdata_2022-12.parquet --out out
```

[The real changes](docs/real-changes.md) · [The data](docs/data-card.md) · [The project's rules](docs/rules.md)

<sub>Every measured number here is filled in from `results/` by `python -m fixreferee.readme`, and a test fails if they drift apart.</sub>
