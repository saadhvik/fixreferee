"""Runs in the container before the frozen referee: is every original trip there exactly once?

The referee pairs trips by the filename and row number in the fix's own output. A fix that changed
those values would leave it with nothing to compare, and so nothing wrong to find. This check does
not trust them: each pair must match one row of the original files. If any does not, the verdict is
REJECT and the referee is not asked. Afterwards, no approval counts unless it saw every trip and
every column passes `check_columns.py`.
"""

from __future__ import annotations

import glob
import importlib.util
import json
import os
import sys
from typing import Any

import duckdb


def result(verdict: str, check: str, trips: int, why: str) -> dict[str, Any]:
    found = [{"check": check, "trips": trips, "why": why}]
    reject = verdict == "REJECT"
    return {"verdict": verdict, "reject": found if reject else [], "human": [] if reject else found}


def count_rows(con: duckdb.DuckDBPyConnection, files: list[str]) -> dict[str, int]:
    out = {}
    for f in files:
        row = con.execute("select count(*) from read_parquet(?)", [f]).fetchone()
        out[f] = int(row[0]) if row else 0
    return out


def wrong_rows(con: duckdb.DuckDBPyConnection, fix: str, source: dict[str, int]) -> tuple[int, str]:
    """How many rows are missing, repeated or not from the original files."""
    kinds = {r[0].lower(): r[1] for r in con.execute(
        "describe select * from read_parquet(?)", [fix]).fetchall()}  # fmt: skip
    want = sum(source.values())
    for column, kind in {"filename": "VARCHAR", "file_row_number": "BIGINT"}.items():
        if kinds.get(column) != kind:
            return want, f"{column} is missing or has the wrong type"
    row = con.execute("select count(*) from read_parquet(?)", [fix]).fetchone()
    returned = int(row[0]) if row else 0
    matched = 0
    for f, rows in source.items():
        # The same comparison the referee makes, one file at a time.
        row = con.execute(
            "select count(distinct file_row_number) from read_parquet(?) "
            "where filename = ? and file_row_number between 0 and ?",
            [fix, f, rows - 1],
        ).fetchone()
        matched += int(row[0]) if row else 0
    # Missing original rows, plus returned rows that are repeats or match nothing.
    wrong = (want - matched) + (returned - matched)
    return wrong, f"{want} original rows, {returned} returned, {matched} matched exactly once"


def load(name: str, path: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def judge(data: str, fix: str, given: str, new_file: str, referee: str) -> dict[str, Any]:
    try:
        files = sorted(glob.glob(f"{data}/*.parquet"))
        with duckdb.connect(
            config={"threads": 3, "memory_limit": os.environ.get("QUERY_MEMORY", "1800MB")}
        ) as con:
            room = os.path.dirname(os.environ.get("REFEREE_DB", "")) or "."
            con.execute(f"set temp_directory = '{room}/rows'")
            source = count_rows(con, files)
            want = sum(source.values())
            if not want:
                raise ValueError("There are no original rows to compare with")
            wrong, why = wrong_rows(con, fix, source)
        if wrong:
            return result("REJECT", "rows_match", wrong, why)
        module = load("referee_judge", referee)
        case = module.Case(data, fix, given, new_file)
        found = dict(case.decide())
        if any(x["check"] in ("columns", "rows") for x in found["reject"]):
            return found  # Rejected before any trip was paired.
        seen = int(case.one("select count(*) from t")[0])
        if seen != want and not found["reject"]:
            raise RuntimeError(f"The referee saw {seen} of {want} trips")
        # The monthly job judges today's query against itself, so no column can differ there.
        if not found["reject"] and fix != given:
            beside = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_columns.py")
            reject, human = load("referee_check_columns", beside).check(case, module)
            if reject:
                found |= {"verdict": "REJECT", "reject": reject}
            elif found["verdict"] == "APPROVE" and human:
                found |= {"verdict": "NEEDS_HUMAN", "human": human}
        return found | {"trips_seen": seen, "trips_in_files": want}
    except Exception as e:  # A check that could not finish is never an approval.
        return result("NEEDS_HUMAN", "referee_error", 0, f"{type(e).__name__}: {e}"[:600])


if __name__ == "__main__":
    json.dump(judge("/data", "/in/fix.parquet", "/in/given.parquet", sys.argv[1], "/judge.py"),
              sys.stdout)  # fmt: skip
