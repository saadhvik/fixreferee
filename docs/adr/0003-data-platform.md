# 3. The data platform

**Decision.** One settings file per dataset, plain Parquet files split by month, and DuckDB run by dbt on one computer.
A month is built in a work folder, tested, and only then put in place. It runs beside the AWS job and doesn't replace it.

**What it has done.** It built 58 months, 205,804,139 trips. 1,078 are set aside with a reason, and every trip and cent
matches TLC's files. On 10 months, each clean trip gets the same answer as from the query the AWS job uses. 3 months
built again from nothing gave the same rows. A second dataset, green taxis, needed a settings
file, no new SQL, and one new rule for a column that is always empty.

## Parquet, not Iceberg

I stored the same 3 months both ways and asked three common questions. Times are the middle of five runs, in milliseconds.

| | Plain Parquet, one file a month | Iceberg |
|---|---:|---:|
| One month by vendor | 29 | 43 |
| One fee across months | 22 | 60 |
| One day's invalid trips | 43 | 104 |
| Size, MB | 212 | 241 |

- **What Iceberg would give me:** replacing a month in one step, and reading the table as it was before.
- **How I get that now:** each table is swapped in whole, and both published files are kept, so either version can be rebuilt.
- **What it would cost:** a catalog to run, and old files to clean up. After one month was replaced, it held 312 MB, and 17 bookkeeping files.
- **What would change my mind:** several writers at once, or changing single rows often.

The two were written by different tools on one busy laptop, and the Iceberg copy leaves out one list column. It isn't a general speed ranking.

## One file a month

| Files | How many | Size, MB | One month by vendor | One fee across months | One day's invalid trips |
|---|---:|---:|---:|---:|---:|
| One file a month | 3 | 212 | 29 | 22 | 43 |
| One file a day | 93 | 217 | 49 | 47 | 35 |
| One file for everything | 1 | 212 | 41 | 50 | 50 |

A month is also what TLC publishes, replaces and gets wrong, so it is the piece I rebuild. Splitting by day makes the
one-day question 8 milliseconds faster, but means many small files, and Athena reads many small files slowly.

## Not Spark, Airflow or Kafka

- **Spark** spreads work over many machines. The slowest month took 22 seconds on this laptop.
- **Airflow** manages many linked jobs. There is one job here, and Step Functions already runs it in AWS.
- **Kafka** moves events as they happen. TLC publishes one file a month.

## Rules worth knowing

- **Trip identity:** TLC gives trips no number. A trip is known by its file and its row in that file. In all the files, 15 trips are exact copies of another in the same file. They are kept, not deleted.
- **Setting aside or marking invalid:** a trip is set aside only if it can't belong in the table: it starts more than a day outside its month, or a value can't be read. A trip that fails a check stays, marked invalid.
- **Changed columns:** go on if nothing is lost, hold if there is something new, stop if something needed is missing.
- **Money is added in whole cents**, so sums are exact and can be compared.

[How to run it, and what to do when it breaks](../runbook.md)
