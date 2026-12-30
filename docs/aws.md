# What runs on AWS and what it costs

**This is running.** The site is at **[https://d87lriqk1c7mf.cloudfront.net](https://d87lriqk1c7mf.cloudfront.net)**. It runs by itself every Monday. Everything is made by the
Terraform in [`infra/`](../infra), in us-east-1.

Every Monday the check asks TLC for each month it doesn’t have yet, one file at a time. It records what changed in each
and has the frozen referee judge the query in use against it.

```mermaid
flowchart LR
  E[EventBridge<br>every Monday] --> S[Step Functions]
  S --> F[Lambda: fetch<br>one file, one try]
  F -->|not available| T[Stop. Email me if it is late]
  F -->|new file| D[Lambda: detect<br>what changed]
  D --> J[Lambda: judge<br>query in use]
  J --> T2[Email me]
  T2 -->|next month| F
  E2[EventBridge<br>every day] --> X[Lambda: watch<br>any success in 8 days?]
  X -->|no| T3[Email me]
  F --> R[(S3 raw)]
  D --> DB[(DynamoDB)]
  J --> DB
  J --> C[(S3 clean)] --> A[Glue and Athena]
  W[Visitors] --> CF[CloudFront] --> P[(S3 site)]
```

## The first run in AWS

I started it by hand on 2026-12-29, for October 2026. It took 57 seconds of Lambda time.

- **The download:** TLC allowed it. The file is identical to the copy I already had.
- **The verdict:** **NEEDS HUMAN**, because more vendor 6 uncoded trips fail since the new file (4,505 trips). My computer gave the same answer beforehand.
- **Athena:** its totals match my computer's exactly: 4,366,094 trips and $139,525,934.07 in total charges.
- **Memory looked full:** Lambda reported 2,999 MB of 3,008 MB for the judge step. That led to the two fixes below.

## A bug I found after launch, and the fix

**A month could be skipped for good.** Each run asked TLC for the month after the newest saved file. If a file was
saved but the judge step then failed, the next run moved on, and that month never got a verdict. The failed run would
have sent an email, but nothing would have gone back to finish it.

**A second way to the same bug turned up while testing the fix.** When DuckDB ran out of memory inside the referee, the
referee answered NEEDS HUMAN, as it should when it can't finish. The job then saved that as the month's verdict, so
a crash would have looked like a finished check.

**A third fault was in my own check.** I first ran the referee on the earlier 2026 months directly on Windows, where file
names use a different slash. It matched no trips, found nothing wrong and said APPROVE for all of them, and I published
that. Run properly in the container, it sends some of them to a person, as shown below. The scored results, the pull
request check and the AWS run all use Linux containers, so they weren't affected.

**The fix**

- A verdict counts only if the referee looked at every trip.
- A saved month with no verdict is judged first, and TLC isn't asked for it again. After that, the run looks for a new month as usual.
- A referee that could not finish counts as a failed step. No verdict is saved.
- DuckDB's memory limit went from 2,000 MB to 1,700 MB, and it uses the disk for the rest. The referee itself didn't change.

**How I tested it, on real files and under Lambda's limits**

- **Skipping:** I made October's judge step fail in two ways: DuckDB running out of memory, and the step being killed. Both times the next run finished October without asking TLC for it, and gave the same answer as before: NEEDS HUMAN, with 4,505 trips still failing. A stand-in answered for TLC, so its server wasn't contacted.
- **Memory:** on my largest month, 2025-05, with 4,591,845 trips, the peak fell from 2,194 MB to 1,925 MB. Across 12 months the least left free was 35%.
- **Verdicts:** all 12 stayed the same.

**October again, in AWS.** On 2026-12-29 I reran only the judge step, on the saved file. The verdict and evidence were
the same. The programs used 1,779 MB at most, and at least 1,254 MB was still available. Lambda's own figure
barely moved, to 2,924 MB of 3,008 MB. I think that is because it also counts copies of files that
Linux drops when it needs the room, so the judge step now records what the programs really use.

## A second bug: late files

**The job fell behind.** It asked for one month, once a month. TLC often publishes later than the 15th, and a missed month
was never caught up. I replayed the old and new rules over TLC's own dates for 34 files, up to 2026-12-26.

| | On the 15th, one month | Every Monday, all missing months |
|---|---:|---:|
| Months never loaded | 2 | 0 |
| Typical wait after TLC published, in days | 51 | 5 |
| Requests for files | 35 | 148 |

The longest wait under the new rules is 7 days. TLC puts a new date on a file it replaces, so some first dates may
really be earlier.

**The new rules**

- Every Monday, load missing months in order, one file at a time, with a minute between them. Stop at the first refusal.
- Don't ask for a month until 14 days after it ends.
- When no month is due, and at most once a calendar month, ask about one recent file: has it changed? This doesn't
  download it. If it has, email me and change nothing. If the question itself breaks, email me and keep loading.
- Email me about a missing month only when it is still missing 60 days after it ended.

I ran the real container and the real steps on my computer in 5 situations, with a stand-in for TLC. It adds at most
$0.02 a month, with the watcher below. AWS runs these rules now.

## If the job goes silent

No email could mean "nothing new" or "the job is dead". A separate step now looks once a day, on its own schedule:

- **No successful run for 8 days:** it emails me every day until one succeeds. One missed Monday is enough.
- **All well:** once a month it sends one short "still running" email. If that doesn't come, the watcher is broken.

Apart from its own log, it can only read the list of runs and send me an email. A run that ends because TLC has nothing yet
counts as successful: the job worked.

## 2026 in Athena

I prepared the 9 earlier months on my own computer, with the same approved query, and uploaded them. The AWS
job did not make them. Each was checked before it was used:

- Every trip in TLC's file is there.
- The frozen referee approved the query on 7 of the 9 months and rejected it on none. It sent 2026-02 and 2026-06 to a person, each time for the same reason as October: more vendor 6 trips without a payment code fail than before.
- For February to September, 29,854,510 trips were compared with the answers I had approved, leaving aside the ones those answers leave out. 0 differ.
- January was in none of the approved cases, so it has only the referee's check.

| Month | Trips | Marked invalid | Net total marked invalid |
|---|---:|---:|---:|
| 2026-01 | 3,724,889 | 6,941 | $246,874.15 |
| 2026-02 | 3,399,866 | 8,263 | $273,817.28 |
| 2026-03 | 3,952,451 | 11,599 | $407,466.85 |
| 2026-04 | 3,831,240 | 12,638 | $434,363.44 |
| 2026-05 | 4,090,836 | 10,547 | $371,471.20 |
| 2026-06 | 3,837,248 | 11,458 | $403,855.73 |
| 2026-07 | 3,530,109 | 10,285 | $362,212.27 |
| 2026-08 | 3,336,716 | 8,640 | $300,415.28 |
| 2026-09 | 3,876,044 | 8,110 | $293,957.35 |
| 2026-10 | 4,366,094 | 8,151 | $306,471.18 |

"Marked invalid" means the query found a problem with the trip's codes, fees or total. It doesn't mean fraud.

## Monthly cost

Launching it, with the uploads, the first run and two Athena queries, cost about $0.01. I worked that out from
AWS's own measurements and prices, because its bill runs about a day behind. The table is an estimate for a full month.

| Part | What it does | Usual month | Bad month |
|---|---|---:|---:|
| S3 | Keeps TLC's original files, the cleaned trips, the changes found and the site | $0.13 | $0.13 |
| Athena | Runs SQL over the cleaned trips | $0.10 | $2.68 |
| ECR | Stores the container the Lambdas run | $0.04 | $0.04 |
| Lambda | Fetches the file, finds changes, runs the referee, watches for silence | $0.03 | $0.49 |
| CloudWatch Logs | Keeps each run's log for a month | $0.01 | $0.01 |
| DynamoDB | Records each month's fetch, changes and verdict | under $0.01 | $0.01 |
| Step Functions | Runs the steps in order and stops on a refusal | under $0.01 | under $0.01 |
| Glue | Tells Athena what columns the files have. No crawler | under $0.01 | under $0.01 |
| CloudFront | Serves the site over HTTPS | free | free |
| EventBridge, SNS, Budgets | Start the run, email the result, warn about spending | free | free |
| **Total** | | **$0.31** | **$3.36** |

- **Usual month:** 2 runs that judge a file, 5 that only ask TLC, 20 Athena queries over every cleaned month, and 12 months kept on top of 3.43 GB of history.
- **Bad month:** 10 runs that all hit their time limit, and 100 queries that all hit the size limit.
- **CloudFront**, not counting its small address script, is free up to 1 TB and 10,000,000 requests a month. Traffic above that is charged and isn't in this table.
- Prices are AWS's own for us-east-1, saved in [`aws_prices.json`](../results/cost/aws_prices.json). Tax is not included.

**A budget alert only sends an email. It doesn't stop spending,** and AWS's cost data runs hours behind. The real
limits are the time limits on each step, the Athena size limit, and having nothing a visitor can start.

## What I checked on real data

- **Finding changes:** across 57 real month-to-month comparisons it listed 8 of 10 known changes in the month they began, and 36 months had nothing listed. It missed “Vendor 7 began reporting, but never fills in `extra` or a real drop-off time” and “Vendor 1 began sending ordinary metered trips with rate code 99”, because each began too small to pass its threshold. I already knew these changes when it was written, so this is a check, not a fair test.
- **A full run:** on `yellow_tripdata_2026-10.parquet` it took 28 seconds and 1,827 MB of the 3,008 MB allowed. It listed 0 changes. The verdict was **NEEDS HUMAN**: more vendor 6 uncoded trips fail since the new file (4,505 trips).

## How it stays safe

- **TLC's server:** one file at a time with a minute between, one try, no retry. The first refusal ends the run. TLC gives the same answer for "not published yet" and "refused", so the job treats them the same. It never downloads history. I uploaded the files I already had.
- **Permissions:** each step has its own role. Only `fetch` can add a raw file. No step can delete.
- **No outside code:** only the approved query in this repository runs here. Pull request queries run on GitHub, never in AWS.
- **Visitors** get files made in advance. Nothing they do can start a job, call a model or run code in AWS: there is no API or form.
- **Scripts:** the site's content policy lets the browser run only this site's own scripts, and talk only to this site.
- **Going back:** the first one-page site is still in the bucket. `-var live_site=page` switches visitors to it and deletes nothing.
- **It finds changes but doesn't explain them.** A person decides what a change means and whether to fix the query.

## Creating it

Budget alerts come first. `1-first` makes them before anything else, then a place for the container.

```bash
terraform -chdir=infra/1-first init
terraform -chdir=infra/1-first apply              # asks for my email, then shows the plan
docker build --provenance=false -t REPOSITORY:v1 -f infra/image/Dockerfile .
docker push REPOSITORY:v1                         # REPOSITORY is printed by the step above
terraform -chdir=infra/2-app init -backend-config="bucket=STATE_BUCKET"
terraform -chdir=infra/2-app apply -var image_uri=REPOSITORY@sha256:DIGEST
aws s3 cp data/raw s3://DATA_BUCKET/raw --recursive --exclude "*" --include "yellow_tripdata_*"
```

**On Windows,** `docker login` to AWS can fail with "The stub received bad data", because the temporary password is too long for Windows' password store. Write the sign-in to a `config.json` in a temporary folder instead, push with `docker --config FOLDER push`, then delete the folder.

Build the web app first, with `npm run build` in `web/`. Add `-var schedule_enabled=false` to the `2-app` line to create it with both schedules off.

## Removing it

One command, from the project folder on the computer that created it. It asks first, then deletes everything above,
including the uploaded files. The budget alerts go last. Add `-PlanOnly` to see the list without deleting anything.

```powershell
powershell -ExecutionPolicy Bypass -File infra\remove.ps1
```

[Why it is built this way](adr/0002-aws-design.md)
