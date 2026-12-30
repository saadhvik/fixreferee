"""Did vendor 1's trips with no surcharge stop on 1 June 2026, or move under another label?

Writes `results/analytics/vendor1_no_surcharge.json` and `docs/vendor-1-june-2026.md`. It compares
the four weeks before 1 June with the four weeks after, so both have the same days of the week. It
reports what the files show and never says why.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fixreferee.tables import LAYER, connect

OUT = Path("results/analytics/vendor1_no_surcharge.json")
PAGE = Path("docs/vendor-1-june-2026.md")
STOPPED = "vendorid = 1 and improvement_surcharge = 0"
MONTHLY = """select month, count(*) as trips, count(*) filter (where ratecodeid = 99) as code_99,
  sum(round(total_amount * 100)::bigint)::bigint / 100 as charges
  from {trips} where vendorid = 1 and improvement_surcharge = 0 group by month order by month"""
WEEKS = "tpep_pickup_datetime >= '2026-05-04' and tpep_pickup_datetime < '2026-06-29'"
# Where the trips could have gone, if they were only relabelled.
GROUPS = {
    "vendor 1, no surcharge": STOPPED,
    "vendor 1, no payment code": "vendorid = 1 and coalesce(payment_type, 0) = 0",
    "vendor 1, everything else": "vendorid = 1 and coalesce(payment_type, 0) <> 0"
    " and improvement_surcharge <> 0",
    "vendor 2, no payment code": "vendorid = 2 and coalesce(payment_type, 0) = 0",
    "vendor 2, no payment code, 5 miles or more": "vendorid = 2 and coalesce(payment_type, 0) = 0"
    " and trip_distance >= 5",
    "vendor 2, everything else": "vendorid = 2 and coalesce(payment_type, 0) <> 0",
    "vendor 6": "vendorid = 6",
    "vendor 7": "vendorid = 7",
    "any other vendor, no surcharge": "vendorid <> 1 and improvement_surcharge = 0",
}


def main() -> None:
    con = connect()
    every = f"read_parquet('{LAYER.as_posix()}/clean/*/*.parquet', union_by_name = true)"
    two = (
        f"read_parquet('{LAYER.as_posix()}/clean/month=2026-0[56]/*.parquet', union_by_name = true)"
    )
    got = con.execute(MONTHLY.format(trips=every))
    names = [c[0] for c in got.description]
    months = [dict(zip(names, r, strict=True)) for r in got.fetchall()]
    groups = {}
    for name, where in GROUPS.items():
        row = con.execute(
            f"""select count(*) filter (where tpep_pickup_datetime < '2026-06-01'),
              count(*) filter (where tpep_pickup_datetime >= '2026-06-01'),
              median(trip_distance) filter (where tpep_pickup_datetime < '2026-06-01'),
              median(trip_distance) filter (where tpep_pickup_datetime >= '2026-06-01'),
              avg((tip_amount > 0)::int) filter (where tpep_pickup_datetime < '2026-06-01'),
              avg((tip_amount > 0)::int) filter (where tpep_pickup_datetime >= '2026-06-01')
            from {two} where {WEEKS} and {where}"""
        ).fetchone()
        groups[name] = {
            "before": row[0],
            "after": row[1],
            "miles_before": round(row[2], 2),
            "miles_after": round(row[3], 2),
            "tipped_before": round(row[4], 4),
            "tipped_after": round(row[5], 4),
        }
    days = con.execute(
        f"""select tpep_pickup_datetime::date::varchar, count(*) from {two}
        where {STOPPED} and tpep_pickup_datetime between '2026-05-30' and '2026-06-03'
        group by all order by all"""
    ).fetchall()
    later = con.execute(
        f"""select count(*), median(trip_distance), avg((improvement_surcharge <> 0)::int)
        from read_parquet('{LAYER.as_posix()}/clean/month=2026-07/*.parquet')
        where vendorid = 1 and ratecodeid = 99"""
    ).fetchone()
    out = {
        "compared": "4 to 31 May 2026 with 1 to 28 June 2026, 28 days each",
        "months": months,
        "groups": groups,
        "days": dict(days),
        "code_99_in_july": {
            "trips": later[0],
            "miles": later[1],
            "with_surcharge": round(later[2], 4),
        },
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    PAGE.write_text(page(), "utf-8", newline="\n")


def page() -> str:
    d: dict[str, Any] = json.loads(OUT.read_text("utf-8"))
    month = {m["month"]: m for m in d["months"]}
    may, june, july = month["2026-05"], month["2026-06"], d["code_99_in_july"]
    first = next(m for m in d["months"] if m["trips"] > 10_000)
    g = d["groups"]
    gone = g["vendor 1, no surcharge"]
    long = g["vendor 2, no payment code, 5 miles or more"]
    fell = gone["before"] - gone["after"]
    rows = [
        f"| {name} | {x['before'] / 28:,.0f} | {x['after'] / 28:,.0f} | {x['miles_before']} "
        f"| {x['miles_after']} | {x['tipped_before']:.0%} | {x['tipped_after']:.0%} |"
        for name, x in g.items()
    ]
    days = ", ".join(
        f"{int(k[-2:])} {'May' if k[5:7] == '05' else 'June'}: {n:,}" for k, n in d["days"].items()
    )
    return "\n".join(
        [
            "# Vendor 1's trips with no surcharge, June 2026",
            "",
            "Made by `python -m fixreferee.stopped`. Don't edit this page by hand.",
            "",
            f"Vendor 1 sent {may['trips']:,} trips with no improvement surcharge in May 2026 and "
            f"{june['trips']:,} in June. In May, {may['code_99'] / may['trips']:.1%} of them had "
            f"rate code 99, "
            "which means unknown.",
            "",
            "**The files show that these trips stopped on 1 June. I found no other group they "
            "moved into.** "
            "The files can't show why, or whether the rides still happen and are no longer sent "
            "to TLC.",
            "",
            f"- **They built up over about two years.** The first month with more than 10,000 was "
            f"{first['month']}, "
            f"with {first['trips']:,}.",
            f"- **The stop is sudden.** {days}.",
            f"- **They were unlike vendor 1's other trips.** The middle trip was "
            f"{gone['miles_before']} miles, and "
            "almost none show a tip.",
            "- **No other vendor 1 group grew.** Neither its trips with no payment code nor its "
            "ordinary trips rose.",
            f"- **Vendor 2's trips with no payment code did grow,** but they are mostly short. "
            f"Those of 5 miles or "
            f"more rose by {(long['after'] - long['before']) / 28:,.0f} a day, against "
            f"{fell / 28:,.0f} a day that "
            "stopped. So a small part could have moved there, but not most of them.",
            f"- **Rate code 99 came back in July on different trips:** {july['trips']:,} of them, "
            f"{july['with_surcharge']:.1%} with the surcharge, and the middle trip was "
            f"{july['miles']} miles.",
            "- **TLC added the request source column in the same June file.** The files don't say "
            "whether the two are "
            "connected.",
            "",
            f"Trips a day, {d['compared']}:",
            "",
            "| Group | Before | After | Middle miles before | After | Tipped before | After |",
            "|---|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


if __name__ == "__main__":
    main()
