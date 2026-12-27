"""Freeze the approved reference fixes and the requests, and check that nothing has changed since.

`python -m fixreferee.freeze` writes the record once. After that it only checks.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from fixreferee import pipeline
from fixreferee.reference import TABLES

RECORD = Path("results/reference/frozen.json")
SQL = Path("results/reference/sql")


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def reference_sql(change_id: str) -> str:
    c = pipeline.BY_ID[change_id]
    return pipeline.render(c.taxi, pipeline.after(change_id))


def files() -> list[Path]:
    raw = {Path(f) for i in pipeline.ORDER for f in pipeline.files(pipeline.BY_ID[i])}
    fixed = [Path("results/reference/exceptions.parquet"), Path("results/reference/summary.json")]
    prompts = Path("results/fixes/prompts").glob("*.txt")
    return sorted([*raw, *fixed, *SQL.glob("*.sql"), *TABLES.glob("*.parquet"), *prompts])


def changed() -> list[str]:
    """Everything that no longer matches the frozen record."""
    record = json.loads(RECORD.read_text("utf-8"))
    now = {f.as_posix(): f for f in files()}
    out = [f for f, h in record["sha256"].items() if f not in now or sha256(now[f]) != h]
    out += [f"{f} (new)" for f in now if f not in record["sha256"]]
    out += [
        f"{i} rule"
        for i in pipeline.ORDER
        if (SQL / f"{i}.sql").read_text("utf-8") != reference_sql(i)
    ]
    return out


def rows_fingerprint(path: Path) -> str:
    """Same rows in any order give the same value, so a rebuilt table can be compared."""
    row = duckdb.execute(
        f"select count(*), bit_xor(hash(t)) from read_parquet('{path.as_posix()}') t"  # noqa: S608
    ).fetchone()
    return ":".join(str(x) for x in row or ())


def main() -> None:
    if not RECORD.exists():
        SQL.mkdir(parents=True, exist_ok=True)
        for i in pipeline.ORDER:
            (SQL / f"{i}.sql").write_text(reference_sql(i), "utf-8", newline="\n")
        record: dict[str, Any] = {
            "frozen": datetime.now(UTC).isoformat(timespec="seconds"),
            "approved": "2026-12-26, by the project owner",
            "duckdb": duckdb.__version__,
            "sha256": {f.as_posix(): sha256(f) for f in files()},
            "rows": {i: rows_fingerprint(TABLES / f"{i}.parquet") for i in pipeline.ORDER},
        }
        RECORD.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")
    bad = changed()
    if bad:
        sys.exit("Changed since the freeze:\n" + "\n".join(bad))
    print(f"{len(json.loads(RECORD.read_text('utf-8'))['sha256'])} files match the freeze")


if __name__ == "__main__":
    main()
