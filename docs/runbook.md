# Runbook: the data platform

Use this when a month arrives, a run fails, or a file changes. Nothing here touches AWS. Run every command
from the project folder.

## Before you start

You need [uv](https://docs.astral.sh/uv/) and about 1 GB of free memory. This makes the two environments. dbt has its own.

```powershell
uv sync
uv venv .venv-dbt --python 3.12
uv pip install --python .venv-dbt dbt-core==1.12.8 dbt-duckdb==1.12.0 duckdb==2.0.1
$env:PYTHONPATH = "src"
```

Every command below starts with `uv run --no-sync python -m fixreferee.intake`. I write it as `intake`.

## Is everything all right?

```
intake status yellow
```

It checks four targets and lists the months that miss one:

| Target | If it's missed |
|---|---|
| The newest month arrived on time | [A file is late](#a-file-is-late) |
| Every month is built | [A run failed or stopped](#a-run-failed-or-stopped) |
| Every row and cent is accounted for | Stop. Don't use that month. Run `intake rebuild yellow MONTH` and read the message |
| No replaced file is waiting for a person | [A month was replaced](#a-month-was-replaced) |

## Add a month

1. `intake add yellow PATH_TO_FILE` for a file you already have, or `intake fetch yellow` to ask TLC.
2. `intake rebuild yellow`. Months that are already right are skipped.
3. `intake status yellow`.

`fetch` asks for missing months in order, waits a minute between files and stops at the first refusal. Don't run it
again the same day after a refusal.

## A run failed or stopped

**Run the same command again:** `intake rebuild yellow`. A half-finished month is noticed and built again. The old tables
stay in use until the new ones pass every test.

If it fails again, read the word after the month:

| Word | Meaning | What to do |
|---|---|---|
| `FAILED` | A test failed or the counts don't match | Read the test's name. Its rule is in `warehouse/tests` or the settings file |
| `HOLD` | There is a new column nobody has explained | [A column changed](#a-column-changed) |
| `STOP`, a column | A column is missing or has a new kind of value | [A column changed](#a-column-changed) |
| `STOP`, checksum | The saved file was changed after it arrived | `add` the original again. It replaces the damaged copy |
| `no file` | That month was never added | [Add a month](#add-a-month) |

If it runs out of memory, close other programs, or set `$env:PLATFORM_MEMORY` and `$env:WAREHOUSE_MEMORY` lower,
such as `500MB`.

## A file is late

TLC usually publishes about seven weeks after the month ends. Up to 60 days is normal. After that, look at
[TLC's page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). If the file is there and `fetch` is refused, download it
in a browser and use `add`.

## A month was replaced

The new file is saved beside the old one. The old one stays in use.

1. `intake moved yellow MONTH` shows how many rows and how much money would change.
2. Find out why. TLC's page sometimes says.
3. To use the new file: `intake choose yellow MONTH FIRST_LETTERS_OF_ITS_SHA256`, then `intake rebuild yellow MONTH`.
4. To go back, choose the old one the same way. Both files are kept.

Any report already made from that month may need a correction. This is why a person decides.

## A column changed

1. Read TLC's notes to learn what it means. Don't guess from the values.
2. Edit `datasets/yellow.toml`: add the column, its unit and its first month. If TLC only renamed it, add the new name
   under `also`. If it is a charge, add it to `[total.adds]`, or totals will stop adding up.
3. `intake rebuild yellow`. A changed settings file rebuilds every month.

## Rebuild everything

Delete nothing. `intake rebuild yellow` rebuilds only what needs it. To prove a rebuild gives the same rows:

```
uv run --no-sync python -m fixreferee.intake.repeat yellow 2022-06 2025-01
```

## An alert says the weekly check has gone quiet

This is about the live job in AWS. No run has succeeded for 8 days, so at least one Monday was missed. The email comes
every day until a run succeeds.

1. Look for an earlier email called "the check failed". It holds the error.
2. In the AWS console, open Step Functions, then `fixreferee-monthly`. A red run failed: open it and read the red step. No run at all
   means the schedule didn't start one: open EventBridge, then Schedules, and check that `fixreferee-monthly` is enabled.
3. Fix the cause. The next Monday's run picks up whatever is unfinished, oldest first. Nothing is lost by waiting.

On the 1st of each month a short "still running" email comes instead. If it doesn't, the watcher itself is broken: look at
the log group `/aws/lambda/fixreferee-watch`.

"Could not compare a file" is not urgent. New months still load, and it tries again next month.

## Switching over from today's monthly job, and back

The platform runs beside the AWS job and doesn't replace it. `uv run --no-sync python -m fixreferee.intake.beside` compares them
row by row. Switch only when `different_answer` is 0 in every month. To switch back, use the AWS job's tables again:
the platform never writes to them.

## The site is broken: go back to the old page

The first one-page site is still in the bucket. Terraform points visitors at it and deletes nothing. Rehearsed on
30 December 2026 (UTC), once each way: **275 seconds to the old page and 285 seconds back**, from starting the plan to a visitor
seeing the change. Most of that is CloudFront's 5-minute cache, so allow up to 7 minutes.

1. Build the app first, with `npm run build` in `web/`. Terraform checks it even when it isn't shown.
2. In `infra/2-app`, plan with `-var live_site=page` and the container's current `image_uri`, and save the plan.
3. It must say **0 to add, 2 to change, 0 to destroy**, and name only the CloudFront distribution and the site bucket's access
   rule. If it says anything else, stop.
4. Apply that saved plan, then open the home page until it changes.
5. To return, do the same without `-var live_site=page`. The plan must say 0, 2, 0 again.

**While the old page is up, every other address breaks.** `/play/`, `/fixes/` and shared links show a plain "access denied"
(403), because the old site has only its home page. So fix the app rather than switch, unless the app is harmful or won't open.

## Break it on purpose

```
uv run --no-sync python -m fixreferee.intake.failures
```

It damages copies of real green taxi files in `data/platform-tests`, checks what happens, and deletes them.
