"""Damage every output column of a good fix, one at a time. None of the results may be approved."""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fixreferee import judge_all, pipeline
from fixreferee.checked import COLUMNS, JUDGE, ROWS
from fixreferee.freeze import sha256
from fixreferee.sandbox import IMAGE

OUT = Path("results/referee/damage.json")
SCRIPT = Path("tests/damage.py")
GOOD = {"C02": [], "C09": ["airport_fee_clean", "cbd_congestion_fee_clean"],
        "C11": ["request_source_clean"]}  # fmt: skip


def fix_of(change: str) -> Path:
    """A fix the frozen referee approved."""
    scored = json.loads(judge_all.OUT.read_text("utf-8"))
    name = next(k for k, v in scored.items() if k[:3] == change and v["verdict"] == "APPROVE")
    return judge_all.WORK / "fixes" / f"{name}.parquet"


def part(change: str, i: int, parts: int, columns: list[str]) -> list[dict[str, Any]]:
    c = pipeline.BY_ID[change]
    mounts = {ROWS: "/check_rows.py", COLUMNS: "/check_columns.py", JUDGE: "/judge.py",
              SCRIPT: "/damage.py", fix_of(change): "/in/fix.parquet",
              judge_all.WORK / "given" / f"{change}.parquet": "/in/given.parquet"}  # fmt: skip
    mounts |= {Path(f): f"/data/{Path(f).name}" for f in pipeline.files(c)}
    memory = "3g" if change != "C02" else "1g"
    command = ["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--memory", memory, "--memory-swap", memory,
               "--env", f"QUERY_MEMORY={'2000MB' if change != 'C02' else '600MB'}",
               "--env", "PYTHONDONTWRITEBYTECODE=1",
               "--mount", "type=volume,target=/work", "--entrypoint", "python"]  # fmt: skip
    for source, target in mounts.items():
        command += ["--mount", f"type=bind,source={source.resolve()},target={target},readonly"]
    new = Path(pipeline.change_file(c)).name
    command += [IMAGE, "/damage.py", new, str(i), str(parts), *columns]
    done = subprocess.run(command, capture_output=True, text=True)  # noqa: S603
    if done.returncode:
        raise RuntimeError(done.stderr[-1500:])
    return [json.loads(line) for line in done.stdout.splitlines()]


def damage(change: str, parts: int) -> list[dict[str, Any]]:
    with ThreadPoolExecutor(parts) as pool:
        found = pool.map(lambda i: part(change, i, parts, GOOD[change]), range(parts))
    return [x for p in found for x in p]


def main() -> None:
    out = json.loads(OUT.read_text("utf-8"))["changes"] if OUT.exists() else {}
    for change in sys.argv[1:] or GOOD:
        cases = damage(change, 4 if change == "C02" else 2)
        ran = [x for x in cases if x["trips"]]
        out[change] = {
            "fix": fix_of(change).stem,
            "columns": len({x["column"] for x in ran}),
            "cases": len(ran),
            "changed_nothing": len(cases) - len(ran),
            "verdicts": dict(Counter(x["verdict"] for x in ran)),
            "approved": [x for x in ran if x["verdict"] == "APPROVE"],
            "errors": [x for x in ran if "referee_error" in x["checks"]],
        }
        print(change, json.dumps(out[change], indent=1), flush=True)
    body = {"check_columns_sha256": sha256(COLUMNS), "check_rows_sha256": sha256(ROWS),
            "changes": out}  # fmt: skip
    OUT.write_text(json.dumps(body, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
