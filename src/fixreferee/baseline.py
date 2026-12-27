"""Run ordinary dbt tests on the same fix outputs the referee sees, with the real dbt program.

The ordinary tests are dbt's own not_null, unique and accepted_values plus a row count. Two more
results each add one custom test to them. "Total": the charges of accepted trips add up to the
total. "Genuine": every trip whose total adds up is accepted, unless today's query already rejects
it. A failed test means REJECT and all passed means APPROVE. dbt tests cannot ask for a person.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import duckdb

from fixreferee import pipeline

WORK = Path("data/sandbox")
OUT = Path("results/referee/dbt.json")
DBT = Path(".venv-dbt/Scripts/dbt.exe" if os.name == "nt" else ".venv-dbt/bin/dbt")


def dbt(fix: Path, rows: int, today: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as d:
        env = os.environ | {"FIX_OUTPUT": fix.resolve().as_posix(), "SOURCE_ROWS": str(rows),
                            "TODAY_OUTPUT": today.resolve().as_posix(),
                            "DBT_DB": f"{Path(d).as_posix()}/dbt.duckdb"}  # fmt: skip
        env.pop("AI_GATEWAY_API_KEY", None)
        done = subprocess.run(  # noqa: S603
            [str(DBT.resolve()), "build", "--project-dir", "dbt_baseline", "--profiles-dir",
             "dbt_baseline", "--target-path", f"{d}/target", "--log-path", f"{d}/logs"],
            capture_output=True, text=True, encoding="utf-8", env=env,
        )  # fmt: skip
        path = Path(d) / "target" / "run_results.json"
        if not path.exists():
            raise RuntimeError(done.stdout[-1500:])
        results = json.loads(path.read_text("utf-8"))["results"]
    tests = {r["unique_id"].split(".")[2]: r["status"] for r in results}
    failed = [k for k, v in tests.items() if v not in ("pass", "success")]
    ordinary = [k for k in failed if not k.startswith("extra_")]
    genuine = "extra_genuine_is_valid"
    return {
        "tests_run": len(tests) - 1,
        "failed": failed,
        "ordinary": "REJECT" if ordinary else "APPROVE",
        "with_total_test": "REJECT" if [k for k in failed if k != genuine] else "APPROVE",
        "with_genuine_test": "REJECT"
        if [*ordinary, *(k for k in failed if k == genuine)]
        else "APPROVE",
    }


def check(note: Path) -> dict[str, Any]:
    ran = json.loads(note.read_text("utf-8"))
    if not ran["ran"]:
        return {
            "failed": ["could_not_run"],
            "ordinary": "REJECT",
            "with_total_test": "REJECT",
            "with_genuine_test": "REJECT",
        }
    files = pipeline.files(pipeline.BY_ID[note.name[:3]])
    con = duckdb.connect()
    row = con.execute("select count(*) from read_parquet($1)", [files]).fetchone()
    assert row
    return dbt(note.with_suffix(".parquet"), row[0], WORK / "given" / f"{note.name[:3]}.parquet")


def main() -> None:
    out = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    only = tuple(sys.argv[1:]) or ("C",)
    notes = [
        n
        for n in sorted((WORK / "fixes").glob("*.json"))
        if n.stem not in out and n.stem.startswith(only)
    ]
    with ThreadPoolExecutor(2) as pool:
        for note, result in zip(notes, pool.map(check, notes), strict=True):
            out[note.stem] = result
            print(note.stem, result, flush=True)
            text = json.dumps(dict(sorted(out.items())), indent=1)
            OUT.write_text(text + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
