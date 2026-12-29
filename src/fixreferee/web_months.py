"""Measure each checked month for the Monitor page. Writes `results/web/months.json`.

Reads the cleaned trips in `data/clean/`, which hold the answers of the query in use. Every count is
compared with the one recorded when the month was judged, and with Athena's. No verdict uses this.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

OUT = Path("results/web/months.json")
MONTHLY = Path("results/monthly")


def load(name: str) -> Any:
    return json.loads((MONTHLY / name).read_text("utf-8"))


def figures(con: Any, month: str) -> dict[str, int]:
    trips, valid, cents = con.execute(
        "select count(*), count(*) filter (is_valid), "
        f"sum(round(total_amount * 100)::bigint)::bigint from 'data/clean/{month}.parquet'"
    ).fetchone()
    return {"trips": trips, "valid": valid, "total_cents": cents}


def flagged(con: Any, month: str, before: list[str], vendor: int) -> dict[str, Any]:
    """The vendor's trips without a payment code, in the new month and in the two before it."""
    group = f"vendorid = {vendor} and coalesce(payment_type, 0) = 0"
    old = ", ".join(f"'data/clean/{m}.parquet'" for m in before)

    def count(files: str) -> dict[str, int]:
        trips, invalid = con.execute(
            f"""select count(*), count(*) filter (not is_valid)
                from read_parquet([{files}]) where {group}"""
        ).fetchone()
        return {"trips": trips, "invalid": invalid}

    every, amounts = con.execute(
        f"""select (select count(*) from 'data/clean/{month}.parquet' where vendorid = {vendor}),
              list(distinct r.improvement_surcharge)
            from 'data/clean/{month}.parquet' c
            join read_parquet('data/raw/yellow_tripdata_{month}.parquet', file_row_number = true) r
              using (file_row_number)
            where c.vendorid = {vendor} and coalesce(c.payment_type, 0) = 0 and not c.is_valid"""
    ).fetchone()
    return {
        "vendor": vendor,
        "all_trips_of_the_vendor": every,
        "this_month": count(f"'data/clean/{month}.parquet'"),
        "two_months_before": count(old),
        "surcharges_on_the_invalid_trips": sorted(amounts),
    }


def main() -> None:
    con = duckdb.connect()
    con.execute("set memory_limit = '600MB'; set threads = 2")
    first = load("first_run.json")
    newest, verdict = first["month"], first["records"]["verdict"]
    recorded = {
        m["month"]: (m["trips"], m["marked_invalid"]) for m in load("history.json")["months"]
    }
    recorded[newest] = (verdict["trips"], first["athena"]["answer"]["marked_invalid"])
    athena = load("live.json")["athena"]["months"]
    months = {}
    for month, (trips, invalid) in sorted(recorded.items()):
        got = figures(con, month)
        mine = (got["trips"], got["trips"] - got["valid"])
        if not mine == (trips, invalid) == tuple(athena[month][:2]):
            raise SystemExit(f"{month}: {mine} here, {(trips, invalid)} recorded, {athena[month]}")
        months[month] = got
    if months[newest]["total_cents"] != round(first["athena"]["answer"]["total_usd"] * 100):
        raise SystemExit(f"{newest}: total charges differ from Athena's")
    before = sorted(m for m in months if m < newest)[-2:]
    group = flagged(con, newest, before, 6)
    if group["this_month"]["invalid"] != verdict["human"][0]["trips"]:
        raise SystemExit(f"{newest}: the flagged trips differ from the verdict's")
    out = {"months": months, "flagged": {newest: group}}
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out["flagged"], indent=1))


if __name__ == "__main__":
    main()
