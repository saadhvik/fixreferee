"""One real trip that GPT's C01 fix marks invalid, for the site. It is the first one in file order.

First means: the December 2022 file, picked up on or after 19 December, paid by card, from vendor 2,
whose fee columns are each a separate charge.
"""

from __future__ import annotations

import json
from pathlib import Path

from fixreferee.score import WORK, connect
from fixreferee.story import FIX

OUT = Path("results/story/receipt.json")
CHARGES = {
    "fare_amount": "Metered fare",
    "extra": "Extras",
    "mta_tax": "MTA tax",
    "improvement_surcharge": "Improvement surcharge",
    "congestion_surcharge": "Congestion surcharge",
    "airport_fee": "Airport fee",
    "tolls_amount": "Tolls",
    "tip_amount": "Tip",
}


def main() -> None:
    con = connect()
    names = ", ".join(f"f.{c}" for c in CHARGES)
    row = con.execute(
        f"""select r.source_file, r.source_row, f.tpep_pickup_datetime::varchar as pickup,
          f.trip_distance, f.total_amount, {names}, g.is_valid as old_query, f.is_valid as gpt
        from read_parquet('{(WORK / "fixes" / FIX).as_posix()}.parquet') f
        join read_parquet('data/reference_v2/C01.parquet') r
          on parse_filename(f.filename) = r.source_file and f.file_row_number = r.source_row
        join read_parquet('{(WORK / "given" / "C01.parquet").as_posix()}') g
          on g.filename = f.filename and g.file_row_number = f.file_row_number
        where r.source_file = 'yellow_tripdata_2022-12.parquet' and r.adds_up and not r.left_out
          and not f.is_valid and f.vendorid = 2 and f.payment_type = 1
          and f.improvement_surcharge = 1.0
          and f.tpep_pickup_datetime >= timestamp '2022-12-19'
        order by r.source_row limit 1"""
    )
    keys = [d[0] for d in row.description]
    values = row.fetchone()
    assert values  # noqa: S101
    trip = dict(zip(keys, values, strict=True))
    charges = [{"name": n, "amount": trip[c]} for c, n in CHARGES.items()]
    if abs(sum(c["amount"] for c in charges) - trip["total_amount"]) >= 0.005:
        raise SystemExit("The charges do not add up to the total")
    out = {
        "file": trip["source_file"],
        "row": trip["source_row"],
        "pickup": trip["pickup"],
        "miles": trip["trip_distance"],
        "charges": charges,
        "total": trip["total_amount"],
        "old_query_says_valid": trip["old_query"],
        "gpt_fix_says_valid": trip["gpt"],
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
