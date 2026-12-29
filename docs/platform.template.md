# 3. The data platform

**Decision.** One settings file per dataset, plain Parquet files split by month, and DuckDB run by dbt on one computer.
A month is built in a work folder, tested, and only then put in place. It runs beside the AWS job and doesn't replace it.

**What it has done.** It built {pl_months} months, {pl_trips} trips. {pl_aside} are set aside with a reason, and every trip and cent
matches TLC's files. On {pl_beside} months, each clean trip gets the same answer as from the query the AWS job uses. {pl_repeat} months
built again from nothing gave the same rows. A second dataset, green taxis, needed a settings
file, no new SQL, and one new rule for a column that is always empty.

## Parquet, not Iceberg

I stored the same {fm_months} months both ways and asked three common questions. Times are the middle of five runs, in milliseconds.

| | Plain Parquet, one file a month | Iceberg |
|---|---:|---:|
{fm_formats}
| Size, MB | {fm_pq_mb} | {fm_ice_mb} |

- **What Iceberg would give me:** replacing a month in one step, and reading the table as it was before.
- **How I get that now:** each table is swapped in whole, and both published files are kept, so either version can be rebuilt.
- **What it would cost:** a catalog to run, and old files to clean up. After one month was replaced, it held {fm_ice_after} MB, and {fm_ice_other} bookkeeping files.
- **What would change my mind:** several writers at once, or changing single rows often.

The two were written by different tools on one busy laptop, and the Iceberg copy leaves out one list column. It isn't a general speed ranking.

## One file a month

| Files | How many | Size, MB | {fm_questions} |
|---|---:|---:|---:|---:|---:|
{fm_layouts}

A month is also what TLC publishes, replaces and gets wrong, so it is the piece I rebuild. Splitting by day makes the
one-day question {fm_day_change}, but means many small files, and Athena reads many small files slowly.

## Not Spark, Airflow or Kafka

- **Spark** spreads work over many machines. The slowest month took {pl_slowest} seconds on this laptop.
- **Airflow** manages many linked jobs. There is one job here, and Step Functions already runs it in AWS.
- **Kafka** moves events as they happen. TLC publishes one file a month.

## Rules worth knowing

- **Trip identity:** TLC gives trips no number. A trip is known by its file and its row in that file. In all the files, {pl_same} trips are exact copies of another in the same file. They are kept, not deleted.
- **Setting aside or marking invalid:** a trip is set aside only if it can't belong in the table: it starts more than a day outside its month, or a value can't be read. A trip that fails a check stays, marked invalid.
- **Changed columns:** go on if nothing is lost, hold if there is something new, stop if something needed is missing.
- **Money is added in whole cents**, so sums are exact and can be compared.

[How to run it, and what to do when it breaks](../runbook.md)
