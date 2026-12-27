"""Check the airport fee's type before 2022, reading only file footers over HTTPS."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

from fixreferee.audit.download import HOST


def fee_type(month: str) -> dict[str, str | None]:
    con = duckdb.connect()
    con.execute("load httpfs")
    url = f"{HOST}trip-data/yellow_tripdata_{month}.parquet"
    rows = con.execute("select name, type from parquet_schema(?)", [url]).fetchall()
    hit = [(n, t) for n, t in rows if re.fullmatch("airport_fee", n, re.I)]
    return {
        "month": month,
        "column": hit[0][0] if hit else None,
        "type": hit[0][1] if hit else None,
    }


def main() -> None:
    months = [f"{y}-{m:02d}" for y in (2019, 2020, 2021) for m in range(1, 13)]
    duckdb.connect().execute("install httpfs")  # once, before the threads start
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(fee_type, months))
    Path("results/phase0/airport_fee_before_2022.json").write_text(
        json.dumps(found, indent=1) + "\n"
    )
    for f in found:
        print(f["month"], f["column"], f["type"])


if __name__ == "__main__":
    main()
