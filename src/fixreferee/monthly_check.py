"""Try the monthly steps on real files already on this computer. Contacts neither AWS nor TLC.

`backtest` compares every yellow file with the one before it and asks which known changes the
detector lists. The thresholds were not tuned on this, but the changes were already known when the
detector was written, so it is a check, not a test. `rehearse` runs detect and judge in the real
container with Lambda's limits.
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fixreferee.monthly import detect

RAW = Path("data/raw")
OUT = Path("results/monthly")
IMAGE = "fixreferee-monthly"
MEMORY_MB, CPUS = 3008, 1.7  # Lambda gives about 1.7 processors at this memory size.
# What must be listed, in the month the change began, to count as found.
WANTED = {
    "C01": "improvement_surcharge = 1",
    "C03": "RatecodeID: DOUBLE to BIGINT",
    "C04": "airport_fee to Airport_fee",
    "C05": "airport_fee is 1.75, among trips that pay it",
    "C06": "vendor 7",
    "C07": "cbd_congestion_fee",
    "C09": "airport_fee is 2.00, among trips that pay it",
    "C10": "request_source",
    "C11": "ratecodeid = 99",
    "C12": "request_source = HV0005",
}


def save(name: str, body: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(body, indent=1) + "\n", "utf-8", newline="\n")


def backtest() -> None:
    files = sorted(RAW.glob("yellow_tripdata_*.parquet"))
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(detect, files, files[1:]))
    months = {f.stem[-7:]: r for f, r in zip(files[1:], found, strict=True)}
    known = {c["id"]: c for c in json.loads(Path("results/phase0/real_changes.json").read_text())}
    changes = []
    for id_, want in WANTED.items():
        month = known[id_]["month"]
        seen = [f"vendor {x['vendor']}" if want == "vendor 7" and "vendor" in x else x["what"]
                for x in months[month]]  # fmt: skip
        changes.append({"id": id_, "month": month, "looked_for": want, "found": want in seen})
    save("backtest.json", {
        "months": len(months),
        "months_with_nothing_listed": sum(not r for r in months.values()),
        "known_changes": len(changes),
        "known_changes_found": sum(c["found"] for c in changes),
        "changes": changes,
        "listed": {m: r for m, r in months.items() if r},
    })  # fmt: skip


def rehearse() -> None:
    newest = max(RAW.glob("yellow_tripdata_*.parquet")).name
    here = Path.cwd().as_posix()
    volume = "fixreferee-rehearsal"
    command = ["docker", "run", "--rm", "--network", "none", "--read-only",
               "--memory", f"{MEMORY_MB}m", "--memory-swap", f"{MEMORY_MB}m", "--cpus", str(CPUS),
               "--volume", f"{volume}:/tmp",
               "--mount", f"type=bind,source={here}/data/raw,target=/bucket/raw,readonly",
               "--mount", f"type=bind,source={here}/infra/image/rehearse.py,"
                          "target=/var/task/rehearse.py,readonly",
               "--env", "BUCKET=x", "--env", "TABLE=x", "--env", "AWS_DEFAULT_REGION=us-east-1",
               "--env", "QUERY_MEMORY=2000MB", "--entrypoint", "python", IMAGE,
               "/var/task/rehearse.py", newest]  # fmt: skip
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=600)  # noqa: S603
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
    size = subprocess.run(  # noqa: S603
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"],  # noqa: S607
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    limits = {"memory_mb": MEMORY_MB, "cpus": CPUS, "image_bytes": int(size.stdout)}
    save("rehearsal.json", {"limits": limits, **json.loads(done.stdout)})


if __name__ == "__main__":
    {"backtest": backtest, "rehearse": rehearse}[sys.argv[1]]()
