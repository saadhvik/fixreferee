# The AWS design and what it costs

**Nothing here has been created.** The Terraform is in [`infra/`](../infra). It has been checked offline, and
the container has run on my computer with Lambda's limits. It has not run in AWS, and its
download step has not been tried.

Once a month it asks TLC for one new file, records what changed, and has the frozen referee judge the query
in use against it.

```mermaid
flowchart LR
  E[EventBridge<br>once a month] --> S[Step Functions]
  S --> F[Lambda: fetch<br>one file, one try]
  F -->|not available| T[Email me, stop]
  F -->|new file| D[Lambda: detect<br>what changed]
  D --> J[Lambda: judge<br>query in use]
  J --> T2[Email me]
  F --> R[(S3 raw)]
  D --> DB[(DynamoDB)]
  J --> DB
  J --> C[(S3 clean)] --> A[Glue and Athena]
  W[Visitors] --> CF[CloudFront] --> P[(S3 site)]
```

## Monthly cost

| Part | What it does | Usual month | Bad month |
|---|---|---:|---:|
| S3 | Keeps TLC's original files, the cleaned trips, the changes found and the site | $0.13 | $0.13 |
| Athena | Runs SQL over the cleaned trips | $0.10 | $2.68 |
| ECR | Stores the container the Lambdas run | $0.04 | $0.04 |
| Lambda | Fetches the file, finds changes, runs the referee | $0.01 | $0.47 |
| CloudWatch Logs | Keeps each run's log for a month | $0.01 | $0.01 |
| DynamoDB | Records each month's fetch, changes and verdict | under $0.01 | $0.01 |
| Step Functions | Runs the steps in order and stops on a refusal | under $0.01 | under $0.01 |
| Glue | Tells Athena what columns the files have. No crawler | under $0.01 | under $0.01 |
| CloudFront | Serves the site over HTTPS | free | free |
| EventBridge, SNS, Budgets | Start the run, email the result, warn about spending | free | free |
| **Total** | | **$0.29** | **$3.34** |

- **Usual month:** 2 runs, 20 Athena queries over every cleaned month, and 12 months kept on top of 3.43 GB of history.
- **Bad month:** 10 runs that all hit their time limit, and 100 queries that all hit the size limit.
- **CloudFront** is free up to 1 TB and 10,000,000 requests a month. Traffic above that is charged and isn't in this table.
- Prices are AWS's own for us-east-1, saved in [`aws_prices.json`](../results/cost/aws_prices.json). Tax is not included.

**A budget alert only sends an email. It doesn't stop spending,** and AWS's cost data runs hours behind. The real
limits are the time limits on each step, the Athena size limit, and having nothing a visitor can start.

## What I checked on real data

- **Finding changes:** across 57 real month-to-month comparisons it listed 8 of 10 known changes in the month they began, and 36 months had nothing listed. It missed “Vendor 7 began reporting, but never fills in `extra` or a real drop-off time” and “Vendor 1 began sending ordinary metered trips with rate code 99”, because each began too small to pass its threshold. I already knew these changes when it was written, so this is a check, not a fair test.
- **A full run:** on `yellow_tripdata_2026-10.parquet` it took 80 seconds and 2,151 MB of the 3,008 MB allowed. It listed 0 changes. The verdict was **NEEDS HUMAN**: more vendor 6 uncoded trips fail since the new file (4,505 trips).

## How it stays safe

- **TLC's server:** one file per run, one try, no retry. TLC gives the same answer for "not published yet" and "refused", so both stop the run. It never downloads history. I would copy up the files I already have.
- **Permissions:** each step has its own role. Only `fetch` can add a raw file. No step can delete.
- **No outside code:** only the approved query in this repository runs here. Pull request queries run on GitHub, never in AWS.
- **Visitors** get two static files. There is no API, form or script.
- **It finds changes but doesn't explain them.** A person decides what a change means and whether to fix the query.

## Creating it

Budget alerts come first. `1-first` makes them before anything else, then a place for the container.

```bash
terraform -chdir=infra/1-first init
terraform -chdir=infra/1-first apply              # asks for my email, then shows the plan
docker build -t REPOSITORY:v1 -f infra/image/Dockerfile .
docker push REPOSITORY:v1                         # REPOSITORY is printed by the step above
terraform -chdir=infra/2-app init -backend-config="bucket=STATE_BUCKET"
terraform -chdir=infra/2-app apply -var image_uri=REPOSITORY@sha256:DIGEST
aws s3 cp data/raw s3://DATA_BUCKET/raw --recursive --exclude "*" --include "yellow_tripdata_*"
```

[Why it is built this way](adr/0002-aws-design.md)
