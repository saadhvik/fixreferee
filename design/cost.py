# ruff: noqa: E501  (long page text)
"""Estimate what the web app adds each month. Writes design/numbers/cost.json."""

import json
from pathlib import Path

P = {
    k: v["usd"]
    for k, v in json.loads(Path("results/cost/aws_prices.json").read_text("utf-8")).items()
}
# Read from AWS's price list on 2026-12-29. Lambda requests: AWS's published $0.20 per million.
HTTP, LAMBDA_CALL, READ = 1.0e-6, 0.20e-6, 0.125e-6
RUNNER_GB, GATE_GB, IMAGE_GB = 3008 / 1024, 0.25, 0.22
NOW = json.loads(Path("results/cost/aws_monthly.json").read_text("utf-8"))
MONTH = 31 * 24 * 3600


def month(runs, seconds, refused, views):
    calls = runs + refused + views
    return {
        "Runner": runs * seconds * RUNNER_GB * P["lambda_gb_second"],
        "Gate, waiting": runs * (seconds + 1) * GATE_GB * P["lambda_gb_second"],
        "Gate, refusing": refused * 0.05 * GATE_GB * P["lambda_gb_second"],
        "Requests": calls * (HTTP + LAMBDA_CALL) + runs * LAMBDA_CALL,
        "DynamoDB": (runs * 4) * P["dynamodb_write_unit"] + (calls * 2) * READ,
        "Container storage": IMAGE_GB * P["ecr_gb_month"],
        "Logs": (calls * 400 / 1e9) * P["logs_gb"],
    }


usual = month(
    300, 10, 300, 1000
)  # 300 runs of 10 s. The 10 s is a guess until Phase 5 measures it.
# Every run hits its time limit, and someone calls the site at the throttle limit all month:
# one call every two seconds. A refusal only reads the counter, so it costs no write.
FLOOD = MONTH // 2
worst = month(50 * 31, 28, FLOOD, MONTH // 60)
out = {
    "assumes": {
        "usual_runs": 300,
        "usual_seconds": 10,
        "worst_runs": 1550,
        "worst_seconds": 28,
        "worst_refused_calls": FLOOD,
    },
    "usual_added": {k: round(v, 4) for k, v in usual.items()},
    "worst_added": {k: round(v, 4) for k, v in worst.items()},
    "usual_added_total": round(sum(usual.values()), 2),
    "worst_added_total": round(sum(worst.values()), 2),
    "usual_total": round(sum(usual.values()) + NOW["usual_total_usd"], 2),
    "worst_total": round(sum(worst.values()) + NOW["worst_total_usd"], 2),
}
Path("design/numbers/cost.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
print(json.dumps(out, indent=1))
