"""Build the analytics tables from the checked reporting layer. Writes `results/analytics/*.csv`.

The SQL is in `analytics/sql/` and runs unchanged in DuckDB and Athena. It works one month at a time
here, because this computer has little memory. Every total is then counted a second way, from the
files TLC published, by SQL that shares nothing with the tables. If any total differs, nothing is
written.
"""

from __future__ import annotations

import csv
import json
import re
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.version2 import TABLES2

SQL = Path("analytics/sql")
OUT = Path("results/analytics")
LAYER = Path("data/platform/yellow")
RAW = Path("data/raw")
DICTIONARY = Path("analytics/dictionary.toml")
PAGE = Path("docs/analytics.md")
ATHENA = OUT / "athena_check.json"
LATE_SURCHARGES = OUT / "left_out_2023-01.json"
TODAY = Path("results/reference/sql/C12.sql")
# Views, in the order they build on each other.
VIEWS = ("1_all_trips", "2_dim_rule", "3_newest_rule", "4_trip_answers", "5_trip_reports")
MONTHLY = (
    "dim_month",
    "fact_month_vendor",
    "fact_exposure",
    "fact_reported_vs_correct",
    "fact_bridge",
    "fact_what_if",
)
ONCE = {"dim_rule": "2_dim_rule", "dim_vendor": "dim_vendor"}
# What each change's own frozen answer file says the query before it did, and our name for it.
GIVEN = {
    "C01": ("v0", "no_surcharge_100"),
    "C05": ("v1", "no_airport_175"),
    "C06": ("v2",),
    "C07": ("v3", "no_congestion_075"),
    "C09": ("v4", "no_airport_200"),
    "C10": ("v5",),
    "C12": ("v6", "no_source_hv0005"),
}
Row = dict[str, Any]


def sql(name: str) -> str:
    return (SQL / f"{name}.sql").read_text("utf-8")


def connect() -> Any:
    con = duckdb.connect()
    con.execute("set memory_limit = '900MB'; set threads = 3")
    con.execute("set temp_directory = '.tmp'; set preserve_insertion_order = false")
    return con


def answers() -> dict[str, list[str]]:
    """Each month with an approved answer, and the changes whose answer files hold it."""
    con = connect()
    out: dict[str, list[str]] = {}
    for path in sorted(TABLES2.glob("C*.parquet")):
        for (name,) in con.execute(
            f"select distinct source_file from '{path.as_posix()}'"
        ).fetchall():
            if found := re.search(r"yellow_tripdata_(\d{4}-\d{2})", name):
                out.setdefault(found[1], []).append(path.stem)
    return dict(sorted(out.items()))


def one_month(con: Any, month: str, changes: list[str]) -> dict[str, list[Row]]:
    for name, folder in (("yellow_clean", "clean"), ("yellow_set_aside", "quarantine")):
        path = (LAYER / folder / f"month={month}" / "*.parquet").as_posix()
        con.execute(f"create or replace view {name} as select * from read_parquet('{path}')")

    def answer(change: str) -> str:
        path = (TABLES2 / f"{change}.parquet").as_posix()
        return f"""select '{month}' as month, source_row, is_valid, left_out, given_is_valid
          from '{path}' where source_file = 'yellow_tripdata_{month}.parquet'"""

    first = answer(changes[0]) if changes else f"{answer('C01')} and false"
    con.execute(f"create or replace temp table approved_answers as {first}")
    for file in VIEWS:
        name = file[2:]
        # Stored for the month. Without this, DuckDB plans the joins badly.
        kind = "temp table" if name in ("newest_rule", "trip_answers") else "view"
        con.execute(f"create or replace {kind} {name} as {sql(file)}")
    for change in changes:
        check_month(con, month, change, answer(change))
    out = {}
    for name in MONTHLY:
        got = con.execute(sql(name))
        columns = [c[0] for c in got.description]
        out[name] = [dict(zip(columns, row, strict=True)) for row in got.fetchall()]
    return out


def check_month(con: Any, month: str, change: str, answer: str) -> None:
    """Stop unless our versions of the query agree with the frozen answers on every trip."""
    tests = ["t.is_correct <> a.is_valid", "t.is_undecided <> a.left_out"]
    tests += ["not t.set_aside and t.v7 <> t.is_valid"]
    tests += [f"t.{v} <> a.given_is_valid" for v in GIVEN.get(change, ())]
    counts = ", ".join(f"count(*) filter (where {t})" for t in tests)
    row = con.execute(
        f"""select count(*), (select count(*) from all_trips), {counts}
        from trip_answers t join ({answer}) a on a.source_row = t.source_row"""
    ).fetchone()
    if row[0] != row[1] or any(row[2:]):
        raise SystemExit(
            f"{month} {change}: {dict(zip(['joined', 'trips', *tests], row, strict=True))}"
        )


def raw_totals(con: Any, month: str) -> dict[str, int]:
    """Counted from TLC's own file, without the reporting layer or any SQL in `analytics/`."""
    path = (RAW / f"yellow_tripdata_{month}.parquet").as_posix()
    have = {r[0].lower() for r in con.execute(f"describe select * from '{path}'").fetchall()}
    cents = "round(total_amount * 100)::bigint"
    uses = {
        "surcharge_100": ("improvement_surcharge", "round(abs({}) * 100) = 100"),
        "airport_175": ("airport_fee", "round(abs({}) * 100) = 175"),
        "airport_200": ("airport_fee", "round(abs({}) * 100) = 200"),
        "congestion_075": ("cbd_congestion_fee", "round(abs({}) * 100) = 75"),
        "source_hv0005": ("request_source", "{} = 'HV0005'"),
    }
    parts = {
        "trips": "count(*)",
        "charges": f"sum({cents})",
        "refunds": "sum((total_amount < 0)::int)",
    }
    for rule, (column, test) in uses.items():
        where = test.format(column) if column in have else "false"
        parts[rule] = f"coalesce(sum({cents}) filter ({where}), 0)"
    row = con.execute(f"select {', '.join(parts.values())} from '{path}'").fetchone()
    return {k: int(v) for k, v in zip(parts, row, strict=True)}


def raw_answer(con: Any, month: str, change: str) -> dict[str, int]:
    """Correct and missing charges, from TLC's file and the frozen answers alone."""
    path = (RAW / f"yellow_tripdata_{month}.parquet").as_posix()
    row = con.execute(
        f"""select sum(round(r.total_amount * 100)::bigint) filter (a.is_valid),
          sum(round(r.total_amount * 100)::bigint) filter (a.is_valid and not a.given_is_valid),
          sum(round(r.total_amount * 100)::bigint) filter (a.given_is_valid)
        from (select total_amount, file_row_number
              from read_parquet('{path}', file_row_number = true)) r
        join '{(TABLES2 / f"{change}.parquet").as_posix()}' a
          on a.source_row = r.file_row_number and a.source_file = 'yellow_tripdata_{month}.parquet'
        where not a.left_out"""
    ).fetchone()
    return {k: int(v or 0) for k, v in zip(("correct", "missing", "reported"), row, strict=True)}


# What today's approved query looks like without each rule. Used only for the second count.
WITHOUT = {
    "surcharge_100": (
        "case when tpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 else 0.3 end",
        "0.3",
    ),
    "airport_175": ("1.75, ", ""),
    "congestion_075": (" + coalesce(cbd_congestion_fee_clean, 0)", ""),
    "airport_200": (", 2), true)", "), true)"),
    "source_hv0005": (", 'HV0005'", ""),
}


def without(rules_off: str) -> str:
    """The approved query's own text, with the switched-off rules cut out."""
    text = TODAY.read_text("utf-8")
    for rule in () if rules_off == "none" else rules_off.split(","):
        old, new = WITHOUT[rule]
        if text.count(old) != 1:
            raise SystemExit(f"{rule}: expected its text once in the approved query")
        text = text.replace(old, new)
    return text


def recount(con: Any, month: str, change: str, rows: list[Row]) -> None:
    """Count every combination again, with the approved query, on TLC's own file."""
    path = (RAW / f"yellow_tripdata_{month}.parquet").as_posix()
    con.execute(
        f"""create or replace temp table settled as select source_row, is_valid from
        '{(TABLES2 / f"{change}.parquet").as_posix()}'
        where source_file = 'yellow_tripdata_{month}.parquet' and not left_out"""
    )
    have = {r[0].lower() for r in con.execute(f"describe select * from '{path}'").fetchall()}
    # Older files lack the newest columns. The approved query reads those as empty.
    empty = "".join(
        f", cast(null as {kind}) as {name}"
        for name, kind in (("cbd_congestion_fee", "double"), ("request_source", "varchar"))
        if name not in have
    )
    con.execute(
        f"""create or replace temp table tlc_file as select r.*{empty}, a.is_valid as is_correct
        from read_parquet('{path}', file_row_number = true) r
        join settled a on a.source_row = r.file_row_number"""
    )
    for row in rows:
        text = re.sub(r"read_parquet\(.*\)\n", "tlc_file\n", without(row["rules_off"]))
        got = con.execute(
            f"""select count(*) filter (q.is_valid),
              sum(round(q.total_amount * 100)::bigint) filter (q.is_valid),
              sum(round(q.total_amount * 100)::bigint) filter (q.is_correct),
              sum(round(q.total_amount * 100)::bigint) filter (q.is_correct and not q.is_valid)
            from ({text}) q"""
        ).fetchone()
        ours = (
            row["reported_trips"],
            *(cents(row[f"{k}_charges"]) for k in ("reported", "correct", "missing")),
        )
        if tuple(int(v or 0) for v in got) != ours:
            raise SystemExit(f"{month} {row['rules_off']}: tables {ours}, TLC's file {got}")


def newly_rejected(con: Any, month: str, change: str) -> Row:
    """Correct trips the old query accepted and today's rejects. Run after `recount`, on its table
    of TLC's own file. Stops unless the old surcharge is the only reason."""
    con.execute(
        f"""create or replace temp table old_answer as select source_row, given_is_valid as old_ok
        from '{(TABLES2 / f"{change}.parquet").as_posix()}'
        where source_file = 'yellow_tripdata_{month}.parquet'"""
    )

    def run(rules_off: str) -> str:
        return re.sub(r"read_parquet\(.*\)\n", "tlc_file\n", without(rules_off))

    row = con.execute(
        f"""with found as (
          select q.*, o.old_ok, s.is_valid as ok_with_old_surcharge
          from ({run("none")}) q
          join old_answer o on o.source_row = q.file_row_number
          join ({run("surcharge_100")}) s on s.file_row_number = q.file_row_number
          where q.is_correct and not q.is_valid
        )
        select count(*), sum(round(total_amount * 100)::bigint),
          count(*) filter (old_ok), sum(round(total_amount * 100)::bigint) filter (old_ok),
          count(*) filter (old_ok and ok_with_old_surcharge
            and round(abs(improvement_surcharge) * 100) = 30)
        from found"""
    ).fetchone()
    trips, charges, new_trips, new_charges, old_surcharge = map(int, row)
    if new_trips != old_surcharge:
        raise SystemExit(f"{month}: {new_trips - old_surcharge} trips have another reason")
    return {
        "month": month,
        "today_leaves_out": {"trips": trips, "charges": charges / 100},
        "old_query_accepted": {"trips": new_trips, "charges": new_charges / 100},
        "of_those_charged_the_old_surcharge": old_surcharge,
    }


def cents(value: Any) -> int:
    return round(Decimal(str(value)) * 100)


def check_totals(t: dict[str, list[Row]], raw: dict[str, dict[str, int]], con: Any) -> list[Row]:
    """Ten totals. A dashboard that shows all ten was loaded and joined correctly."""

    def add(table: str, column: str, **where: Any) -> int:
        rows = [r for r in t[table] if all(r[k] == v for k, v in where.items())]
        if not rows:
            raise SystemExit(f"no rows in {table} for {where}")
        money = column.endswith("charges")
        return sum(cents(r[column]) if money else int(r[column]) for r in rows)

    every = {k: sum(m[k] for m in raw.values()) for k in ("trips", "charges", "refunds")}
    jan, feb = raw_answer(con, "2023-01", "C01"), raw_answer(con, "2025-02", "C07")
    mv, ex, rc = "fact_month_vendor", "fact_exposure", "fact_reported_vs_correct"
    newest = {"scenario": "newest rule missed"}
    oct_, jan_ = {"month": "2026-10"}, {"month": "2023-01"}
    everything = "total_charges"
    found = [
        ("Months", "months", "all", len(t["dim_month"]), len(raw)),
        ("Trips", "trips", "all", add(mv, "trips"), every["trips"]),
        ("Total charges", "US dollars", "all", add(mv, "total_charges"), every["charges"]),
        ("Refunds", "trips", "all", add(mv, "refund_trips"), every["refunds"]),
        ("Total charges", "US dollars", "2023-01",
         add(mv, everything, **jan_), raw["2023-01"]["charges"]),
        ("Exposed to the $1.00 improvement surcharge", "US dollars", "2023-01",
         add(ex, "exposed_charges", rule_id="surcharge_100", **jan_),
         raw["2023-01"]["surcharge_100"]),
        ("Total charges", "US dollars", "2026-10",
         add(mv, everything, **oct_), raw["2026-10"]["charges"]),
        ("Exposed to the $0.75 congestion-zone fee", "US dollars", "2026-10",
         add(ex, "exposed_charges", rule_id="congestion_075", **oct_),
         raw["2026-10"]["congestion_075"]),
        ("Correct charges, settled trips", "US dollars", "2023-01",
         add(rc, "correct_charges", **jan_, **newest), jan["correct"]),
        ("Missing charges, newest rule missed", "US dollars", "2025-02",
         add(rc, "missing_charges", month="2025-02", **newest), feb["missing"]),
    ]  # fmt: skip
    rows = []
    for n, (what, unit, month, ours, theirs) in enumerate(found, 1):
        if ours != theirs:
            raise SystemExit(f"{what}, {month}: tables {ours}, TLC's files {theirs}")
        rows.append(
            {
                "check_no": n,
                "total": what,
                "month": month,
                "unit": unit,
                "from_the_tables": ours / 100 if unit == "US dollars" else ours,
                "from_the_tlc_files": theirs / 100 if unit == "US dollars" else theirs,
                "difference": 0,
            }
        )
    return rows


def cross_check(t: dict[str, list[Row]], raw: dict[str, dict[str, int]]) -> None:
    """Every month and rule against TLC's files, and every sum that has to add up exactly."""
    wrong = []
    for month, want in raw.items():
        rows = [r for r in t["fact_month_vendor"] if r["month"] == month]
        if sum(r["trips"] for r in rows) != want["trips"]:
            wrong.append(f"{month} trips")
        if sum(cents(r["total_charges"]) for r in rows) != want["charges"]:
            wrong.append(f"{month} charges")
        for r in t["fact_exposure"]:
            if r["month"] == month and cents(r["exposed_charges"] or 0) != want[r["rule_id"]]:
                wrong.append(f"{month} {r['rule_id']}")
    for r in t["fact_month_vendor"]:
        if r["trips"] != r["valid_trips"] + r["invalid_trips"] + r["set_aside_trips"]:
            wrong.append(f"{r['month']} vendor {r['vendor_id']} trips")
    ends: dict[tuple[str, str], dict[str, int]] = {}
    for r in t["fact_bridge"]:
        end = ends.setdefault((r["month"], r["scenario"]), {"start": 0, "step": 0, "end": 0})
        end[r["kind"]] += cents(r["charges"])
    for r in t["fact_reported_vs_correct"]:
        c = {k: cents(v) for k, v in r.items() if k.endswith("charges")}
        name = f"{r['month']} {r['scenario']}"
        if (
            c["reported_charges"] + c["missing_charges"] - c["wrongly_counted_charges"]
            != c["correct_charges"]
        ):
            wrong.append(f"{name} gap")
        if (
            c["correct_charges"] + c["not_valid_charges"] + c["undecided_charges"]
            != raw[r["month"]]["charges"]
        ):
            wrong.append(f"{name} file")
        if r["scenario"] != "up to date":
            e = ends[r["month"], r["scenario"]]
            if (e["start"], e["end"]) != (c["reported_charges"], c["correct_charges"]) or e[
                "start"
            ] + e["step"] != e["end"]:
                wrong.append(f"{name} bridge")
    # The what-if table has to repeat the two scenarios it shares with fact_reported_vs_correct.
    what_if = {(r["month"], r["rules_off"]): r for r in t["fact_what_if"]}
    for r in t["fact_reported_vs_correct"]:
        if r["scenario"] != "never updated":
            same = what_if[r["month"], r["missed_rule_id"] or "none"]
            for k in ("correct", "reported", "missing", "wrongly_counted"):
                if cents(r[f"{k}_charges"]) != cents(same[f"{k}_charges"]):
                    wrong.append(f"{r['month']} {r['scenario']} what-if {k}")
    for r in t["fact_what_if"]:
        c = {k: cents(v) for k, v in r.items() if k.endswith("charges")}
        if (
            c["reported_charges"] + c["missing_charges"] - c["wrongly_counted_charges"]
            != c["correct_charges"]
        ):
            wrong.append(f"{r['month']} {r['rules_off']} what-if gap")
    if wrong:
        raise SystemExit(f"{len(wrong)} do not match: {wrong[:12]}")


def write(name: str, table: list[Row]) -> None:
    with (OUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(table[0])
        for row in table:
            out.writerow(show(k, v) for k, v in row.items())


def show(column: str, value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (float, Decimal)):
        return f"{value:.6f}" if column.startswith("share") else f"{value:.2f}"
    return value


def rows(name: str) -> list[dict[str, str]]:
    with (OUT / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def page() -> str:
    """The data dictionary, from `analytics/dictionary.toml` and the tables themselves."""
    months = [r["month"] for r in rows("dim_month")]
    without = [r["month"] for r in rows("dim_month") if r["has_approved_answer"] == "false"]
    settled = len(months) - len(without)
    athena = json.loads(ATHENA.read_text("utf-8"))
    values = sum(t["values_compared"] for t in athena["tables"].values())
    out = [
        "# Analytics tables",
        "",
        "Made by `python -m fixreferee.tables`. Don't edit this page by hand.",
        "",
        f"Yellow taxis only, {months[0]} to {months[-1]}, {len(months)} months. "
        "Green taxis aren't in any table. "
        "Money is US dollars that riders were charged. No real report lost any of it.",
        "",
        "The CSV files are in [results/analytics](../results/analytics), and the SQL is in "
        "[analytics/sql](../analytics/sql). The SQL runs in DuckDB. On 29 December 2026 I also "
        f"ran it in Athena on all {athena['months']} months. All {values:,} values in "
        f"the {len(athena['tables'])} tables made by SQL matched these files. It cost about "
        f"${athena['usd_total']:.2f}, failed attempts included. `fact_bridge` ran in three spans "
        "of months, because one run would pass Athena's 5 GB limit. The copied data has been "
        "removed. [Result](../results/analytics/athena_check.json). **That check ran before one "
        "label changed:** step 8 of `fact_bridge` was called “Today's query still leaves these "
        "out” and is now “Left out by both queries”. No amount changed. `fact_what_if` was added "
        "later and **hasn't been run in Athena**. Every row of it was counted a second time, by "
        "running the approved query with those rules cut out on TLC's own files.",
        "",
        "## Check your dashboard",
        "",
        "Rebuild these ten totals in your dashboard. If they all match, it was loaded and joined "
        "correctly.",
        "",
        "| | Total | Month | Must equal |",
        "|---|---|---|---|",
    ]
    for r in rows("check_totals"):
        money = r["unit"] == "US dollars"
        value = (
            f"${Decimal(r['from_the_tables']):,.2f}"
            if money
            else f"{int(r['from_the_tables']):,} {r['unit']}"
        )
        out.append(f"| {r['check_no']} | {r['total']} | {r['month']} | {value} |")
    out += [
        "",
        f"## The {len(without)} months without an approved answer",
        "",
        f"Only {settled} months have one. A chart of reported and correct charges must mark "
        "these as missing:",
        "",
        ", ".join(without) + ".",
    ]
    for name, d in tomllib.loads(DICTIONARY.read_text("utf-8")).items():
        file = ONCE.get(name, name)
        link = f" · [SQL](../analytics/sql/{file}.sql)" if name != "check_totals" else ""
        covers = (
            sorted({r["month"] for r in rows(name)} - {"all"}) if "month" in d["columns"] else []
        )
        out += [
            "",
            f"## {name}",
            "",
            f"{d['grain']}. {len(rows(name)):,} rows. [CSV](../results/analytics/{name}.csv){link}",
            "",
        ]
        out += [f"- **Key:** {', '.join(d['key'])}"]
        if covers and name != "check_totals":
            out += [f"- **Months:** {len(covers)}, from {covers[0]} to {covers[-1]}"]
        out += [f"- **Left out:** {d['excluded']}", "", "| Column | Meaning |", "|---|---|"]
        out += [f"| `{c}` | {means} |" for c, means in d["columns"].items()]
    return "\n".join(out) + "\n"


def main() -> None:
    con = connect()
    have = answers()
    months = sorted(p.name.removeprefix("month=") for p in (LAYER / "clean").glob("month=*"))
    t: dict[str, list[Row]] = {name: [] for name in MONTHLY}
    raw = {}
    for month in months:
        for name, more in one_month(con, month, have.get(month, [])).items():
            t[name] += more
        if month in have:
            recount(
                con, month, have[month][0], [r for r in t["fact_what_if"] if r["month"] == month]
            )
        if month == LATE_SURCHARGES.stem[-7:]:
            late = newly_rejected(con, month, have[month][0])
        raw[month] = raw_totals(con, month)
        print(month, *have.get(month, []), flush=True)
    for name, file in ONCE.items():
        got = con.execute(sql(file))
        columns = [c[0] for c in got.description]
        t[name] = [dict(zip(columns, row, strict=True)) for row in got.fetchall()]
    order = {r["rule_id"]: r["rule_order"] for r in t["dim_rule"]}
    t["dim_vendor"].sort(key=lambda r: r["vendor_id"])
    t["dim_rule"].sort(key=lambda r: r["rule_order"])
    t["fact_month_vendor"].sort(key=lambda r: (r["month"], r["vendor_id"]))
    t["fact_exposure"].sort(key=lambda r: (r["month"], order[r["rule_id"]]))
    t["fact_reported_vs_correct"].sort(key=lambda r: (r["month"], r["scenario"]))
    t["fact_bridge"].sort(
        key=lambda r: (r["month"], r["scenario"], r["step_order"], r["vendor_id"])
    )
    t["fact_what_if"].sort(
        key=lambda r: (
            r["month"],
            [] if r["rules_off"] == "none" else [order[x] for x in r["rules_off"].split(",")],
        )
    )
    cross_check(t, raw)
    t["check_totals"] = check_totals(t, raw, con)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, table in t.items():
        write(name, table)
    LATE_SURCHARGES.write_text(json.dumps(late, indent=1) + "\n", "utf-8", newline="\n")
    PAGE.write_text(page(), "utf-8", newline="\n")
    print(json.dumps({k: len(v) for k, v in t.items()}))


if __name__ == "__main__":
    main()
