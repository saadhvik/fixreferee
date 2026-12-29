# 2. The monthly check on AWS

**Decision.** Three small Lambda containers, run in order by Step Functions once a month. Files in S3, records
in DynamoDB, SQL through Athena. Two Terraform folders, so the budget alerts exist before anything else.

**Why these parts**

- **Lambda, not a server or Spark.** One month is one small file and about a minute of work. A server would
  sit idle all month.
- **DuckDB inside the container.** It is the same version the referee was frozen with, so the answers match.
- **Step Functions, not one long Lambda.** Each step gets its own permissions, and a refusal ends the run at
  a step I can see.
- **Plain Parquet, not Iceberg.** Each month is written once and never updated. Iceberg would add upkeep and
  nothing I would use.
- **No Glue crawler.** The columns are fixed in Terraform, and Athena works out the months from the folder names.
- **CloudFront in front of a private bucket.** The site is two files, so there is nothing for a visitor to attack
  or run up a bill with, except traffic.

**What it does not do**

- It runs on yellow taxi files only. The query in use covers yellow.
- It asks for one month at a time, so it falls behind when TLC is late. The fix is written and tested, but not in
  AWS yet: check every Monday and load missing months in order. See [the late-file fix](../aws.md).
- If a run fails after saving a file, the next run judges that month first. A month that keeps failing holds up
  the ones after it on purpose, so it can't be missed.
- The site isn't updated by itself. A person reads the result first.
- `terraform apply` is run by hand. Letting GitHub deploy would need a role that can change the account.
