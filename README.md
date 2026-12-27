# FixReferee

**An AI said it fixed the pipeline. dbt's tests passed. The fix still threw out $112.4 million of real taxi trips.**

In December 2022, New York's taxi improvement surcharge rose from $0.30 to $1.00, and a data-cleaning query began rejecting every trip that charged it. We asked six AI models for a fix. This is GPT's:

| | |
|---|---|
| **What it said** | “Accept the signed $1.00 improvement surcharge without rewriting it…” |
| **What its code did** | `abs(improvement_surcharge_clean) IN (0, 0.30)`, which still rejects $1.00 |
| **What it left broken** | 4,118,277 genuine trips still rejected, worth $112,406,318.26 in total charges, net of refunds |
| **dbt's 9 ordinary tests** | ✅ all passed |
| **FixReferee** | ❌ **REJECT**: 1,129,426 genuine trips in the new file still fail, and 10,627 trips are accepted with totals that don't add up |

FixReferee checks a proposed fix against the original files and answers **APPROVE**, **REJECT** or **NEEDS HUMAN**. It never merges anything. All data is real: NYC taxi files, real changes and unedited AI replies.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/results-dark.svg">
  <img src="docs/img/results-light.svg" alt="Bar chart comparing three dbt setups with FixReferee on bad fixes approved, good fixes rejected and fixes sent to a person">
</picture>

**Where it loses:** it sends 22 of 40 fixes (55%) to a person. dbt sends none.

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

## FixReferee

❌ **REJECT**: the original files show this query is wrong.

| | Evidence | Count | Check |
|---|---|---:|---|
| ❌ Wrong | Accepts trips whose charges do not add up to the total | 10,627 | `accepts_wrong_total` |
| ❌ Wrong | Genuine vendor 1 coded trips still fail since the new file | 300,375 | `change_not_handled` |
| ❌ Wrong | Genuine vendor 2 coded trips still fail since the new file | 829,051 | `change_not_handled` |
| 🟡 Not proven | More vendor 1 uncoded trips fail since the new file | 8,475 | `still_failing` |
| 🟡 Not proven | More vendor 2 uncoded trips fail since the new file | 25,673 | `still_failing` |

Checked `examples/c01/clean_trips.sql` against 3 original TLC files. The new one is `yellow_tripdata_2022-12.parquet`.

Only that query was checked, not other files in this pull request. The referee comes from the base branch, so this pull request cannot change it. It never merges anything. A person decides.

<sub>Referee `a79a15dfacd4`</sub>

</blockquote>

The Action and the referee come from the base branch, so a pull request can't change its own judge. [Why it is built this way](docs/adr/0001-pull-request-check.md).

## Honest limits

- **The chart is not a fair test.** Those fixes were used to build the referee. Only 3 independent groups of changes had a bad fix, so its true false-approval rate by group could still be as high as 71%.
- **The held-out test doesn't settle it.** On 17 later fixes it approved 0 of 6 bad ones (dbt: 6 of 6), rejected 0 of 9 good ones and sent 10 of 17 to a person. But all 6 "bad" labels can be challenged. A second count, **decided after scoring**, marks them unknown. That leaves 0 bad fixes, so it says nothing about false approvals. [Both counts](docs/held-out.md).
- **One extra dbt test also catches the GPT fix:** "accepted trips must add up to their total". It approves 9 of 10 bad fixes in the chart.
- **GPT's fix didn't break those trips.** The old query already rejected them. The fix claimed to repair them and didn't.
- **The labels and the referee share a rule,** that a trip whose total adds up is genuine, so some agreement is built in. Against the older labels it approved 3 of 25 bad fixes and rejected 1 of 14 good ones.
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
