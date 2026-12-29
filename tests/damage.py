"""Runs in the sandbox container: damage one output column at a time and judge each result.

Only the fix's output is damaged. The original files are mounted read-only and never change.
Usage: damage.py NEW_FILE PART PARTS [COLUMN ...]
"""

import json
import os
import sys

import duckdb

sys.path.insert(0, "/")
import check_rows

FIX, GIVEN, BAD = "/in/fix.parquet", "/in/given.parquet", "/work/bad.parquet"
DAMAGE = {
    "DOUBLE": {"blank": "null", "zero": "0", "invalid": "'nan'", "wrong constant": "12345"},
    "BIGINT": {"blank": "null", "zero": "0", "invalid": "-1", "wrong constant": "12345"},
    "INTEGER": {"blank": "null", "zero": "0", "invalid": "-1", "wrong constant": "12345"},
    "VARCHAR": {"blank": "null", "zero": "'0'", "invalid": "'nan'", "wrong constant": "'wrong'"},
    "TIMESTAMP": {
        "blank": "null",
        "zero": "'1970-01-01'",
        "invalid": "'infinity'",
        "wrong constant": "'2000-01-01'",
    },
    '"NULL"': {"wrong constant": "12345"},  # TLC never fills this column, so it has no type.
    "BOOLEAN": {"blank": "null", "zero": "false", "wrong constant": "true"},
}


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={"threads": 2, "memory_limit": "500MB"})
    con.execute("set temp_directory = '/work/damage'")
    con.execute("set preserve_insertion_order = false")
    return con


def main(new_file: str, part: int, parts: int, only: list[str]) -> None:
    con = connect()
    where = {
        "all trips": "true",
        "one month": f"parse_filename(filename) = '{new_file}'",
        "uncoded trips": "coalesce(payment_type, 0) = 0",
        "coded trips": "coalesce(payment_type, 0) <> 0",
        "vendor 1": "vendorid = 1",
    }
    columns = con.execute(f"describe select * from '{FIX}'").fetchall()
    cases = [
        (name, kind, how, value, place)
        for name, kind, *_ in columns
        if not only or name in only
        for how, value in DAMAGE[kind.split(" ")[0]].items()
        for place in where
    ]
    for name, kind, how, value, place in cases[part::parts]:
        typed = value if "NULL" in kind else f"{value}::{kind}"
        bad = f"case when {where[place]} then {typed} else {name} end"
        row = con.execute(
            f"select count(*) filter ({name} is distinct from ({bad})) from '{FIX}'"
        ).fetchone()
        out = {"column": name, "damage": how, "where": place, "trips": row[0] if row else 0}
        if out["trips"]:
            con.execute(
                f"copy (select * replace ({bad} as {name}) from '{FIX}') "
                f"to '{BAD}' (format parquet)"
            )
            con.close()  # Leaves the memory to the referee, as in the real check.
            os.environ["REFEREE_DB"] = "/work/case.duckdb"
            for old in ("/work/case.duckdb", "/work/case.duckdb.wal"):
                if os.path.exists(old):
                    os.remove(old)
            v = check_rows.judge("/data", BAD, GIVEN, new_file, "/judge.py")
            out["verdict"] = v["verdict"]
            out["why"] = [x["why"] for x in v["human"] if x["check"] == "referee_error"]
            out["checks"] = sorted({x["check"] for x in v["reject"] + v["human"]})
            con = connect()
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
