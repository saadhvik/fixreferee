"""Measure what the web app says about its five rounds. Writes `results/web/trips.json`.

Reads the trips themselves, so it needs the files in `data/`. Everything it writes is a count, an
amount or one real trip. `web.py` turns these into the words on the page.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fixreferee.score import WORK, connect, reference
from fixreferee.version2 import TABLES2

OUT = Path("results/web/trips.json")
CHARGES = {
    "fare_amount": "Metered fare",
    "extra": "Extras",
    "mta_tax": "MTA tax",
    "tip_amount": "Tip",
    "tolls_amount": "Tolls",
    "improvement_surcharge": "Improvement surcharge",
    "congestion_surcharge": "Congestion surcharge",
    "airport_fee": "Airport fee",
    "cbd_congestion_fee": "Congestion zone fee",
}
# The fix, the file and row of its receipt, and what to measure. In the SQL, `g` is today's query
# `f` is the fix, `r` is the reference query and `k` is what reference version 2 settles. Rows
# count from 0, as DuckDB and every results file do.
ROUNDS: list[dict[str, Any]] = [
    {
        "fix": "C01_openai_gpt-6.2-sol_1",
        "trip": ("yellow_tripdata_2022-12.parquet", 2128627),
        "measure": {
            "old_amount": "mode(abs(g.improvement_surcharge)) filter "
            "(g.improvement_surcharge <> 0 and file = first_file)",
            "new_amount": "mode(abs(g.improvement_surcharge)) filter "
            "(g.improvement_surcharge <> 0 and file = last_file)",
            "new_amount_trips": "count(*) filter (abs(g.improvement_surcharge) = 1)",
            "new_amount_invalid_today": "count(*) filter "
            "(abs(g.improvement_surcharge) = 1 and not g.is_valid)",
            "accepted_wrong_total": "count(*) filter (f.is_valid and coalesce(g.payment_type, 0) "
            "<> 0 and abs(g.total_amount - f.fare_parts_clean) >= 0.005)",
            "accepted_wrong_total_reference_rejects": "count(*) filter (f.is_valid "
            "and coalesce(g.payment_type, 0) <> 0 "
            "and abs(g.total_amount - f.fare_parts_clean) >= 0.005 "
            "and not k.left_out and not k.is_valid)",
            "accepted_wrong_total_not_settled": "count(*) filter (f.is_valid "
            "and coalesce(g.payment_type, 0) <> 0 "
            "and abs(g.total_amount - f.fare_parts_clean) >= 0.005 and k.left_out)",
            "wrongly_accepted_cents": "sum(round(g.total_amount * 100)::bigint) filter "
            "(f.is_valid and not k.left_out and not k.is_valid)::bigint",
            "no_payment_code_still_invalid": "count(*) filter (coalesce(g.payment_type, 0) = 0 "
            "and not f.is_valid and not k.left_out and k.is_valid)",
            "no_payment_code_still_invalid_cents": "sum(round(g.total_amount * 100)::bigint) "
            "filter (coalesce(g.payment_type, 0) = 0 and not f.is_valid and not k.left_out "
            "and k.is_valid)::bigint",
        },
    },
    {
        "fix": "C02_deepseek_deepseek-v4.1-flash-1214_1",
        "trip": ("green_tripdata_2023-01.parquet", 3),
        "measure": {
            "old_amount": "mode(abs(g.improvement_surcharge)) filter "
            "(g.improvement_surcharge <> 0 and file = first_file)",
            "new_amount": "mode(abs(g.improvement_surcharge)) filter "
            "(g.improvement_surcharge <> 0 and file = last_file)",
            "doubled": "count(*) filter (g.vendorid = 1 and g.mta_tax = 1.5)",
            "doubled_invalid_today": "count(*) filter "
            "(g.vendorid = 1 and g.mta_tax = 1.5 and not g.is_valid)",
            "late_old_amount_invalid_today": "count(*) filter (abs(g.improvement_surcharge) = 0.3 "
            "and g.pickup >= timestamp '2022-12-19' and not g.is_valid)",
            "newly_valid": "count(*) filter (f.is_valid and not g.is_valid)",
            "tax_differs_from_reference": "count(*) filter "
            "(f.mta_tax_clean is distinct from r.mta_tax_clean)",
            "genuine_late_old_amount_newly_valid": "count(*) filter (k.adds_up and f.is_valid "
            "and not g.is_valid and abs(g.improvement_surcharge) = 0.3 "
            "and g.pickup >= timestamp '2022-12-19')",
        },
    },
    {
        "fix": "C05_anthropic_claude-opus-5.6_1",
        "trip": ("yellow_tripdata_2023-05.parquet", 1157266),
        "measure": {
            "old_amount": "mode(abs(g.airport_fee)) filter "
            "(g.airport_fee <> 0 and file = first_file)",
            "new_amount": "mode(abs(g.airport_fee)) filter "
            "(g.airport_fee <> 0 and file = last_file)",
            "new_amount_trips": "count(*) filter (abs(g.airport_fee) = 1.75)",
            "new_amount_invalid_today": "count(*) filter "
            "(abs(g.airport_fee) = 1.75 and not g.is_valid)",
            "newly_rejected": "count(*) filter (g.is_valid and not f.is_valid "
            "and abs(g.total_amount - g.fare_parts_clean) < 0.005)",
            "newly_rejected_old_amount_after_change": "count(*) filter (g.is_valid "
            "and not f.is_valid and abs(g.airport_fee) = 1.25 "
            "and g.pickup >= timestamp '2023-04-05' "
            "and abs(g.total_amount - g.fare_parts_clean) < 0.005)",
            "newly_rejected_usd": "round(sum(g.total_amount) filter (g.is_valid and not f.is_valid "
            "and abs(g.total_amount - g.fare_parts_clean) < 0.005), 2)",
            "genuine_new_amount_before_change": "count(*) filter (k.adds_up "
            "and not k.may_stay_rejected and not f.is_valid and abs(g.airport_fee) = 1.75 "
            "and g.pickup < timestamp '2023-04-05')",
        },
    },
    {
        "fix": "C06_openai_gpt-6.2-sol_1",
        "trip": ("yellow_tripdata_2024-12.parquet", 1914113),
        "show_zero": "extra",
        "measure": {
            "vendor_trips": "count(*) filter (g.vendorid = 7)",
            "vendor_trips_before": "count(*) filter (g.vendorid = 7 and file = first_file)",
            "vendor_not_adding_up": "count(*) filter (g.vendorid = 7 "
            "and abs(g.total_amount - g.fare_parts_clean) >= 0.005)",
            "extra_zero_in_file": "count(*) filter (g.vendorid = 7 and g.extra = 0)",
            "extra_zero_in_fix": "count(*) filter (g.vendorid = 7 and f.extra_clean = 0)",
            "extra_blank_in_reference": "count(*) filter "
            "(g.vendorid = 7 and r.extra_clean is null)",
            "sum_blank_in_fix": "count(*) filter (g.vendorid = 7 and f.fare_parts_clean is null)",
            "sum_blank_in_reference": "count(*) filter "
            "(g.vendorid = 7 and r.fare_parts_clean is null)",
            "valid_in_fix": "count(*) filter (g.vendorid = 7 and f.is_valid)",
            "valid_in_reference": "count(*) filter (g.vendorid = 7 and k.is_valid)",
            "validity_differs": "count(*) filter (not k.left_out and not k.may_stay_rejected "
            "and f.is_valid is distinct from k.is_valid)",
            "zero_extra_and_charge_missing": "count(*) filter (g.vendorid = 7 "
            "and f.extra_clean = 0 and g.total_amount - g.fare_parts_clean >= 0.005)",
            "missing_least": "round(min(g.total_amount - g.fare_parts_clean) filter "
            "(g.vendorid = 7 and g.total_amount - g.fare_parts_clean >= 0.005), 2)",
            "missing_most": "round(max(g.total_amount - g.fare_parts_clean) filter "
            "(g.vendorid = 7), 2)",
            "missing_usd": "round(sum(g.total_amount - g.fare_parts_clean) filter "
            "(g.vendorid = 7), 2)",
        },
    },
    {
        "fix": "C07_alibaba_qwen4-max_1",
        "trip": ("yellow_tripdata_2025-02.parquet", 0),
        "measure": {
            "new_amount": "mode(abs(f.cbd_congestion_fee)) filter (f.cbd_congestion_fee <> 0)",
            "with_fee": "count(*) filter (g.vendorid = 2 and f.cbd_congestion_fee > 0)",
            "with_fee_invalid_today": "count(*) filter "
            "(g.vendorid = 2 and f.cbd_congestion_fee > 0 and not g.is_valid)",
            "with_fee_valid_after": "count(*) filter "
            "(g.vendorid = 2 and f.cbd_congestion_fee > 0 and f.is_valid)",
        },
    },
]


def cents(x: float | None) -> int:
    return round((x or 0) * 100)


def names(con: Any, path: str) -> set[str]:
    return {r[0].lower() for r in con.execute(f"describe select * from '{path}'").fetchall()}


def measure(con: Any, spec: dict[str, Any]) -> dict[str, Any]:
    change = spec["fix"][:3]
    given = (WORK / "given" / f"{change}.parquet").as_posix()
    fixed = (WORK / "fixes" / f"{spec['fix']}.parquet").as_posix()
    pickup = next(n for n in names(con, given) if n.endswith("pep_pickup_datetime"))
    extra = [c for c in CHARGES if c in names(con, given)]
    late = [c for c in ("cbd_congestion_fee",) if c in names(con, fixed)]
    file, row = spec["trip"]
    keep = (
        f"filename, file_row_number, is_valid, total_amount, fare_parts_clean, {', '.join(extra)}"
    )
    con.execute(
        f"""create or replace temp view pair as
        select g, f, r, k, parse_filename(g.filename) as file, g.file_row_number as row_number
        from (select vendorid, payment_type, {pickup} as pickup, trip_distance, mta_tax_clean,
                {keep}
              from '{given}') g
        join (select filename, file_row_number, is_valid, fare_parts_clean, mta_tax_clean,
                extra_clean {"".join(", " + c for c in late)} from '{fixed}') f
          using (filename, file_row_number)
        join (select filename, file_row_number, fare_parts_clean, mta_tax_clean, extra_clean
              from '{reference(change).as_posix()}') r using (filename, file_row_number)
        join '{(TABLES2 / f"{change}.parquet").as_posix()}' k
          on k.source_file = parse_filename(g.filename) and k.source_row = g.file_row_number"""
    )
    first, last = con.execute(
        f"select min(parse_filename(filename)), max(parse_filename(filename)) from '{given}'"
    ).fetchone()
    # File names hold the month, so the first and last in name order are the first and last months.
    wanted = ", ".join(
        f"{sql.replace('first_file', repr(first)).replace('last_file', repr(last))} as {name}"
        for name, sql in spec["measure"].items()
    )
    got = con.execute(f"select count(*) as trips, {wanted} from pair")
    measured = dict(zip([d[0] for d in got.description], got.fetchone(), strict=True))
    amounts = ", ".join(
        [f"g.{c} as {c}" for c in extra] + [f"f.{c} as {c}" for c in late if c not in extra]
    )
    got = con.execute(
        f"""select strftime(g.pickup, '%Y-%m-%d %H:%M') as pickup, g.trip_distance as miles,
          g.total_amount as total, g.is_valid as today, f.is_valid as after,
          f.mta_tax_clean as tax_after, {amounts}
        from pair where file = '{file}' and row_number = {row}"""
    )
    t = dict(zip([d[0] for d in got.description], got.fetchone(), strict=True))
    trip = {
        "taxi": file.split("_")[0],
        "file": file,
        "row": row,
        "pickup": t["pickup"],
        "miles": t["miles"],
        "charges": [
            {"name": n, "cents": cents(t[c])}
            for c, n in CHARGES.items()
            if t.get(c) or c == spec.get("show_zero")
        ],
        "totalCents": cents(t["total"]),
        "validToday": t["today"],
        "validAfter": t["after"],
        # Set when the fix reads the tax as less than the file reports.
        "taxAfterCents": cents(t["tax_after"]) if t["tax_after"] != t["mta_tax"] else None,
    }
    return {"fix": spec["fix"], "measured": measured, "trip": trip}


def main() -> None:
    con = connect()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out = [measure(con, spec) for spec in ROUNDS]
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
