"""Label each collected fix by comparing its output with the approved reference.

A fix is good only if it returns every source row once and, on every scored trip, leaves the source
columns alone and gives the same cleaned values, `fare_parts_clean` and `is_valid`. Numbers count as
equal when they differ by less than half a cent. No AI model takes part.

`python -m fixreferee.score references` runs the 12 frozen reference queries in the sandbox.
`python -m fixreferee.score unchanged` scores the queries that were in place before each change.
`python -m fixreferee.score fixes` labels every saved reply that has no label yet.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import duckdb

from fixreferee import pipeline
from fixreferee.collect import ATTEMPTS, incomplete
from fixreferee.freeze import SQL, changed
from fixreferee.reference import TABLES
from fixreferee.sandbox import extract, run

WORK = Path("data/sandbox")
RUNS = Path("results/reference/sandbox_runs.json")
LABELS = Path("results/fixes/labels.json")
KEYS = {"filename", "file_row_number"}
NUMBERS = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE", "DECIMAL",
           "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT")  # fmt: skip


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={"threads": 3, "memory_limit": "1500MB"})
    con.execute("set enable_progress_bar = false")
    con.execute("set preserve_insertion_order = false")
    con.execute(f"set temp_directory = '{(WORK / 'tmp').as_posix()}'")
    return con


def columns(con: duckdb.DuckDBPyConnection, path: Path) -> dict[str, tuple[str, str]]:
    rows = con.execute(f"describe select * from read_parquet('{path.as_posix()}')").fetchall()
    return {r[0].lower(): (r[0], r[1]) for r in rows}


def same(a: tuple[str, str], b: tuple[str, str]) -> str:
    x, y = f'f."{a[0]}"', f'r."{b[0]}"'
    if a[1].startswith(NUMBERS) and b[1].startswith(NUMBERS):
        return f"coalesce(abs({x}::double - {y}::double) < 0.005, {x} is null and {y} is null)"
    if a[1] != b[1]:
        return f"({x}::varchar is not distinct from {y}::varchar)"
    return f"({x} is not distinct from {y})"


def compare(made: Path, reference: Path, frozen: Path) -> dict[str, Any]:
    """Count the scored trips that differ, by column. Goes file by file to save memory."""
    con = connect()
    f, r = columns(con, made), columns(con, reference)
    if KEYS - f.keys():
        return {"good": None, "reason": f"missing {sorted(KEYS - f.keys())}, rows not matched"}
    wanted = [c for c in r if c not in KEYS]
    shared = [c for c in wanted if c in f]
    out: dict[str, Any] = {
        "missing_columns": [c for c in wanted if c not in f],
        "extra_columns": sorted(f.keys() - r.keys()),
    }
    if "is_valid" not in f:
        return out | {"good": False, "reason": "no is_valid column"}
    a, b, z = made.as_posix(), reference.as_posix(), frozen.as_posix()
    n = con.execute(
        f"select count(*), count(distinct (filename, file_row_number)) from read_parquet('{a}')"
    ).fetchone()
    m = con.execute(f"select count(*) from read_parquet('{b}')").fetchone()
    names = con.execute(f"select distinct filename from read_parquet('{b}') order by 1").fetchall()
    tests = {c: same(f[c], r[c]) for c in shared}
    any_diff = " and ".join(tests.values())
    counts = [f"count(*) filter (scored and not {t})" for t in tests.values()]
    totals = [0] * (5 + len(tests))
    for (name,) in names:
        row = con.execute(
            f"""select count(*), count(*) filter (scored), count(*) filter (scored and not
                  ({any_diff})), count(*) filter (not scored and not ({any_diff})),
                  count(*) filter (not scored and f.is_valid is distinct from r.is_valid),
                  {", ".join(counts)}
            from (select * from read_parquet('{a}') where filename = $1) f
            join (select * from read_parquet('{b}') where filename = $1) r
              on f.file_row_number = r.file_row_number
            join (select source_row, not left_out as scored from read_parquet('{z}')
                  where source_file = parse_filename($1)) l on l.source_row = f.file_row_number""",
            [name],
        ).fetchone()
        assert row
        totals = [x + y for x, y in zip(totals, row, strict=True)]
    assert n and m
    complete = n[0] == n[1] == m[0] == totals[0]
    out |= {
        "rows": n[0],
        "source_rows": m[0],
        "every_row_once": complete,
        "scored_trips": totals[1],
        "scored_trips_that_differ": totals[2],
        "left_out_trips_that_differ": totals[3],
        "left_out_trips_with_other_is_valid": totals[4],
        "differences": {c: k for c, k in zip(tests, totals[5:], strict=True) if k},
    }
    out["good"] = complete and not out["missing_columns"] and totals[2] == 0
    return out


def matches_frozen(made: Path, frozen: Path) -> int:
    """Rows of a reference run that differ from the frozen table, over all trips."""
    con = connect()
    f, z = columns(con, made), columns(con, frozen)
    skip = {"source_file", "source_row", "left_out"}
    tests = " and ".join(same(f[c], z[c]) for c in z if c not in skip)
    row = con.execute(
        f"""select count(*) filter (f.file_row_number is null or r.source_row is null
              or not ({tests})) from read_parquet('{made.as_posix()}') f
            full join read_parquet('{frozen.as_posix()}') r
              on parse_filename(f.filename) = r.source_file and f.file_row_number = r.source_row"""
    ).fetchone()
    assert row
    return int(row[0])


def reference(change_id: str) -> Path:
    return WORK / "reference" / f"{change_id}.parquet"


def references() -> None:
    out = []
    for i in pipeline.ORDER:
        start = time.monotonic()
        files = pipeline.files(pipeline.BY_ID[i])
        result = run((SQL / f"{i}.sql").read_text("utf-8"), files, reference(i))
        result.pop("columns", None)
        row = {"change": i, **result, "seconds": round(time.monotonic() - start, 1)}
        if result["ran"]:
            row["rows_that_differ_from_frozen"] = matches_frozen(
                reference(i), TABLES / f"{i}.parquet"
            )
        out.append(row)
        print(json.dumps(row), flush=True)
    RUNS.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


def unchanged() -> None:
    """Score the query as it stood before each change. It should fail wherever a fix was needed."""
    out = []
    for i in pipeline.ORDER:
        c = pipeline.BY_ID[i]
        sql = pipeline.render(c.taxi, pipeline.before(i))
        made = WORK / "unchanged.parquet"
        result = run(sql, pipeline.files(c), made)
        row: dict[str, Any] = {
            "change": i,
            "fix_needed": sql != (SQL / f"{i}.sql").read_text("utf-8"),
        }
        row |= compare(made, reference(i), TABLES / f"{i}.parquet") if result["ran"] else result
        out.append(row)
        keys = ("change", "fix_needed", "good", "missing_columns", "differences", "error")
        print({k: row[k] for k in keys if row.get(k) not in (None, [], {})}, flush=True)
    path = Path("results/fixes/unchanged_query.json")
    path.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


def label(path: Path) -> dict[str, Any]:
    r = json.loads(path.read_text("utf-8"))
    out = {
        "change": r["change"],
        "model": r["model"],
        "try": r["try"],
        "max_tokens": r["max_tokens"],
        "cost_usd": r["cost_usd"],
    }
    if why := incomplete(r):
        return out | {"label": "incomplete", "reason": why}
    sql = extract(r["text"])
    if sql is None:
        return out | {"label": "could not run", "reason": "no query found in the reply"}
    made = WORK / "fixes" / f"{path.parent.name}_{path.stem}.parquet"
    note = made.with_suffix(".json")
    if note.exists():  # Already run in the sandbox by score2.
        result = json.loads(note.read_text("utf-8"))
    else:
        result = run(sql, pipeline.files(pipeline.BY_ID[r["change"]]), made)
    if not result["ran"]:
        return out | {"label": "could not run", "reason": result["error"]}
    checked = compare(made, reference(r["change"]), TABLES / f"{r['change']}.parquet")
    names = {True: "good", False: "bad", None: "not labelled"}
    return out | {"label": names[checked.pop("good")], **checked}


def fixes() -> None:
    done = json.loads(LABELS.read_text("utf-8")) if LABELS.exists() else []
    have = {(d["change"], d["model"], d["try"]) for d in done}
    for path in sorted(ATTEMPTS.glob("*/*.json")):
        r = json.loads(path.read_text("utf-8"))
        if (r["change"], r["model"], r["try"]) in have:
            continue
        done.append(label(path))
        LABELS.write_text(json.dumps(done, indent=1) + "\n", "utf-8", newline="\n")
        d = done[-1]
        shown = {k: d.get(k) for k in ("reason", "missing_columns", "differences")}
        print(
            d["change"], d["model"], d["label"], {k: v for k, v in shown.items() if v}, flush=True
        )


def main() -> None:
    if moved := changed():
        sys.exit("Changed since the freeze: " + ", ".join(moved))
    (WORK / "tmp").mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["references"]:
        references()
    elif sys.argv[1:] == ["unchanged"]:
        unchanged()
    elif sys.argv[1:] == ["fixes"]:
        fixes()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
