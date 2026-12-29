"""Work out what the AWS design would cost each month. Creates nothing and needs no AWS account.

`prices` saves today's us-east-1 prices from AWS's public price files. `cost` multiplies them by
what the rehearsal measured. Free allowances that end or depend on the account are ignored, so a new
account would pay less.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from typing import Any

URL = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/{}/current/us-east-1/index.json"
PRICES = Path("results/cost/aws_prices.json")
COST = Path("results/cost/aws_monthly.json")
SO_FAR = Path("results/cost/aws_so_far.json")
WEEKLY = Path("results/cost/aws_weekly.json")
# name: (service, usage type). The first price band is used.
WANTED = {
    "s3_gb_month": ("AmazonS3", "TimedStorage-ByteHrs"),
    "s3_write": ("AmazonS3", "Requests-Tier1"),
    "s3_read": ("AmazonS3", "Requests-Tier2"),
    "lambda_gb_second": ("AWSLambda", "Lambda-GB-Second"),
    "lambda_disk_gb_second": ("AWSLambda", "Lambda-Storage-GB-Second"),
    "step_functions_transition": ("AmazonStates", "USE1-StateTransition"),
    "dynamodb_write_unit": ("AmazonDynamoDB", "WriteRequestUnits"),
    "dynamodb_gb_month_after_25_free": ("AmazonDynamoDB", "TimedStorage-ByteHrs"),
    "ecr_gb_month": ("AmazonECR", "TimedStorage-ByteHrs"),
    "athena_tb": ("AmazonAthena", "USE1-DataScannedInTB"),
    "logs_gb": ("AmazonCloudWatch", "USE1-DataProcessing-Bytes"),
    "glue_object_month": ("AWSGlue", "USE1-Catalog-Storage"),
    "email_after_1000_free": ("AmazonSNS", "DeliveryAttempts-SMTP"),
}
GB = 10**9
STEPS_PER_RUN = 7  # Fetch, Detect, Judge, the email, two choices and the end.
RUNS, QUERIES, MONTHS_KEPT = 2, 20, 12  # Two runs allows one repeat a month.
LOG_GB, RECORD_KB, IMAGES = 0.01, 400, 2
FETCH_SECONDS, FETCH_GB = 330, 0.5  # Not measured, so the longest it is allowed to run.
# The limits set in infra/2-app, for the worst month.
MOST = {"detect": 300.0, "judge": 600.0}
MOST_RUNS, MOST_QUERIES, QUERY_LIMIT_BYTES = 10, 100, 5 * 1024**3


def prices() -> None:
    out: dict[str, Any] = {}
    files: dict[str, Any] = {}
    for name, (service, usage) in WANTED.items():
        if service not in files:
            with urllib.request.urlopen(URL.format(service), timeout=120) as r:  # noqa: S310
                files[service] = json.load(r)
        data = files[service]
        found = []
        for sku, product in data["products"].items():
            if product["attributes"].get("usagetype") != usage:
                continue
            for term in data["terms"]["OnDemand"].get(sku, {}).values():
                bands = sorted(
                    term["priceDimensions"].values(), key=lambda b: float(b["beginRange"])
                )
                paid = [b for b in bands if float(b["pricePerUnit"]["USD"])]
                if paid:
                    found.append((float(paid[0]["pricePerUnit"]["USD"]), paid[0]["description"]))
        if len(set(found)) != 1:
            raise SystemExit(f"{name}: expected one price, found {found}")
        out[name] = {"usd": found[0][0], "aws_says": found[0][1], "service": service,
                     "usage_type": usage, "price_file_date": data["publicationDate"]}  # fmt: skip
    PRICES.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


def cost() -> None:
    p = {k: v["usd"] for k, v in json.loads(PRICES.read_text("utf-8")).items()}
    run = json.loads(Path("results/monthly/rehearsal.json").read_text("utf-8"))
    files = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
    sizes = [f["bytes"] for f in files if f["file"].startswith("yellow_")]
    memory = run["limits"]["memory_mb"] / 1024
    clean = next(v for k, v in run["saved_bytes"].items() if k.startswith("clean/"))
    seconds = {k: v["seconds"] for k, v in run["steps"].items()}
    image = run["limits"]["image_bytes"] / GB

    def compute(took: dict[str, float], runs: int) -> float:
        disk = took["detect"] * 0.5 + took["judge"] * 3.5  # GB above the 0.5 that is included.
        work = sum(took.values()) * memory + FETCH_SECONDS * FETCH_GB
        return float(runs * (work * p["lambda_gb_second"] + disk * p["lambda_disk_gb_second"]))

    def month(took: dict[str, float], runs: int, scanned: float) -> dict[str, float]:
        stored = (sum(sizes) + MONTHS_KEPT * (max(sizes) + clean)) / GB
        return {
            "S3": stored * p["s3_gb_month"] + 1000 * (p["s3_write"] + p["s3_read"]),
            "Lambda": compute(took, runs),
            "ECR": IMAGES * image * p["ecr_gb_month"],
            "Athena": scanned / 1e12 * p["athena_tb"],
            "Step Functions": runs * STEPS_PER_RUN * p["step_functions_transition"],
            "DynamoDB": runs * 3 * RECORD_KB * p["dynamodb_write_unit"],
            "CloudWatch Logs": LOG_GB * p["logs_gb"],
            "Glue": (2 + MONTHS_KEPT) * p["glue_object_month"],
        }

    usual = month(seconds, RUNS, QUERIES * MONTHS_KEPT * clean)
    worst = month(MOST, MOST_RUNS, MOST_QUERIES * QUERY_LIMIT_BYTES)
    out = {
        "assumes": {
            "runs": RUNS,
            "athena_queries": QUERIES,
            "months_kept": MONTHS_KEPT,
            "history_gb": round(sum(sizes) / GB, 2),
        },  # fmt: skip
        "usual_usd": {k: round(v, 4) for k, v in usual.items()},
        "usual_total_usd": round(sum(usual.values()), 2),
        "worst_assumes": {"runs": MOST_RUNS, "athena_queries": MOST_QUERIES},
        "worst_usd": {k: round(v, 4) for k, v in worst.items()},
        "worst_total_usd": round(sum(worst.values()), 2),
    }
    COST.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


def weekly() -> None:
    """What checking every Monday adds: more short runs that only ask, never more months judged."""
    p = {k: v["usd"] for k, v in json.loads(PRICES.read_text("utf-8")).items()}
    # At most 5 Mondays, each ending with one refused request, plus one question about an old file.
    asks, steps = 6, 5
    seconds = asks * FETCH_SECONDS * FETCH_GB
    extra = seconds * p["lambda_gb_second"] + asks * steps * p["step_functions_transition"]
    WEEKLY.write_text(json.dumps({
        "assumes": {"extra_requests_a_month": asks, "seconds_each": FETCH_SECONDS,
                    "steps_each": steps},
        "extra_usd_a_month": round(extra, 4),
    }, indent=1) + "\n", "utf-8", newline="\n")  # fmt: skip
    print(f"at most ${extra:.4f} a month more")


def so_far() -> None:
    """The launch, priced from what AWS measured, because its own bill runs about a day behind."""
    p = {k: v["usd"] for k, v in json.loads(PRICES.read_text("utf-8")).items()}
    first = json.loads(Path("results/monthly/first_run.json").read_text("utf-8"))
    trend = json.loads(Path("results/monthly/live.json").read_text("utf-8"))["athena"]
    files = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
    sizes = [f["bytes"] for f in files if f["file"].startswith("yellow_")]
    sizes += [f.stat().st_size for f in Path("data/clean").glob("2026-*.parquet")]
    steps = first["steps"]
    work = sum(s["billed_seconds"] * s["memory_mb"] / 1024 for s in steps.values())
    disk = steps["detect"]["billed_seconds"] * 0.5 + steps["judge"]["billed_seconds"] * 3.5
    # Athena charges for at least 10 MB a query. Large uploads are sent in 8 MB parts.
    read = sum(max(b, 10**7) for b in (first["athena"]["bytes_read"], trend["bytes_read"]))
    requests = sum(b // (8 * 1024**2) + 3 for b in sizes)
    image = json.loads(Path("results/monthly/rehearsal.json").read_text("utf-8"))
    once = {
        "Lambda": work * p["lambda_gb_second"] + disk * p["lambda_disk_gb_second"],
        "Step Functions": 5 * p["step_functions_transition"],  # The first run took 5 steps.
        "Athena": read / 1e12 * p["athena_tb"],
        "S3 uploads": requests * p["s3_write"],
    }
    monthly = {
        "S3": sum(sizes) / GB * p["s3_gb_month"],
        "ECR": image["limits"]["image_bytes"] / GB * p["ecr_gb_month"],
    }
    out = {
        "launch_usd": {k: round(v, 5) for k, v in once.items()},
        "launch_total_usd": round(sum(once.values()), 4),
        "storage_usd_a_month": {k: round(v, 4) for k, v in monthly.items()},
        "stored_gb": round(sum(sizes) / GB, 2),
    }
    SO_FAR.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"prices": prices, "cost": cost, "so_far": so_far, "weekly": weekly}[sys.argv[1]]()
