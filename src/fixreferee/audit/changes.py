"""Every real change found, with before/after proof and a draft reference rule.

Each change has a measure: the share of trips where something is true. It is computed on the two
months before the change, the month it happens and the month after. Each testable change also has
a rule check: the share of trips in scope for which the draft reference rule holds.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.audit.download import RAW

OUT = Path("results/phase0")
DOC = Path("docs/real-changes.md")
CODED = "coalesce(payment_type, 0) <> 0"
BASE = "fare_amount + extra + mta_tax + tip_amount + tolls_amount + improvement_surcharge"
HELD_OUT_FROM = "2026-01"
# Changes with the same cause or the same release count once.
GROUPS = {
    "Dec 2022 fare change": ["C01", "C02"],
    "Feb 2023 file format": ["C03", "C04"],
    "Apr 2023 airport fee": ["C05"],
    "Vendor 7 joins": ["C06"],
    "Congestion-zone fee": ["C07", "C08"],
    "Mar 2026 airport fee": ["C09"],
    "Request source column": ["C10", "C12"],
    "Vendor 1 rate code 99": ["C11"],
}


@dataclass(frozen=True)
class Change:
    id: str
    date: str
    month: str
    taxi: str
    title: str
    label: str
    measure: str
    share: str
    scope: str = "true"
    source: str = "TLC files"
    testable: bool = True
    why_not: str = ""
    rule: str = ""
    rule_check: str = ""
    rule_scope: str = ""


CHANGES = [
    Change("C01", "2022-12-19", "2022-12", "yellow",
           "Improvement surcharge rose to $1.00 and rush-hour surcharge to $2.50",
           "real-world change", "trips charged a $1.00 improvement surcharge",
           "abs(improvement_surcharge) = 1", source="TLC taxi fare page (current amounts)",
           rule="Keep the amounts as published. Accept $0.30 before the date and $1.00 from it.",
           rule_check="abs(improvement_surcharge) in (0, case when tpep_pickup_datetime "
                      ">= timestamp '2022-12-19' then 1.0 else 0.3 end)"),
    Change("C02", "2022-12-19", "2022-12", "green",
           "Vendor 1 began including the $1.00 surcharge inside `mta_tax` too",
           "reporting problem", "vendor 1 coded trips with `mta_tax` of $1.50",
           "mta_tax = 1.5", scope=f"vendorid = 1 and {CODED}",
           source="TLC taxi fare page (tax is $0.50)",
           rule="Where vendor 1 reports `mta_tax` of $1.50, use $0.50 for the tax, if the total "
                "counts the $1.00 once. Otherwise mark the trip unknown. Do not touch the total.",
           rule_check=f"abs(total_amount - ({BASE} - (mta_tax = 1.5)::int)) < 0.005",
           rule_scope=f"vendorid = 1 and {CODED}"),
    Change("C03", "2023-02", "2023-02", "yellow",
           "Code columns changed from decimal to whole number (also green)",
           "format change", "schema", "", source="File schemas",
           rule="Cast codes to integers. Every code before the change is a whole number, so "
                "nothing is lost.",
           rule_check="coalesce(ratecodeid = floor(ratecodeid), true) "
                      "and coalesce(passenger_count = floor(passenger_count), true)"),
    Change("C04", "2023-02", "2023-02", "yellow",
           "`airport_fee` was renamed `Airport_fee`", "format change", "schema", "",
           source="File schemas; TLC yellow dictionary",
           rule="Read either spelling into one `airport_fee` column.",
           rule_check="(airport_fee is null) = (coalesce(payment_type, 0) = 0)"),
    Change("C05", "2023-04-05", "2023-04", "yellow", "Airport fee rose from $1.25 to $1.75",
           "real-world change", "fee-paying airport trips charged $1.75",
           "abs(airport_fee) = 1.75", scope="airport_fee <> 0",
           source="Port Authority access fee resolutions: the fee began on 2021-04-05 and rises "
                  "two years later. TLC files show the first $1.75 trips on 2023-04-05",
           rule="Keep the amounts as published. Accept both amounts around the switch.",
           rule_check="abs(airport_fee) in (1.25, 1.75)", rule_scope="airport_fee <> 0"),
    Change("C06", "2024-12", "2024-12", "yellow",
           "Vendor 7 began reporting, but never fills in `extra` or a real drop-off time",
           "reporting problem", "trips from vendor 7", "vendorid = 7",
           source="TLC yellow dictionary (7 = Helix); TLC taxi fare page (surcharge hours)",
           rule="For vendor 7, treat `extra` and trip duration as not reported, not as zero. Keep "
                "the total, which already includes the surcharge.",
           rule_check="extra = 0 and tpep_dropoff_datetime = tpep_pickup_datetime",
           rule_scope="vendorid = 7"),
    Change("C07", "2025-01-05", "2025-01", "yellow",
           "New `cbd_congestion_fee` of $0.75 (also green)", "real-world change",
           "trips charged the $0.75 fee", "abs(cbd_congestion_fee) = 0.75",
           source="TLC data page and dictionaries (starts Jan 5, 2025)",
           rule="Add the column, empty for files before 2025. For yellow vendor 1 do not add it "
                "to the parts, because `extra` already includes it. Leave out vendor 2's 27,080 "
                "January refunds (see U07).",
           rule_check=f"abs(total_amount - ({BASE} + (vendorid <> 1)::int * (congestion_surcharge "
                      "+ airport_fee + cbd_congestion_fee))) < 0.005",
           rule_scope=f"vendorid in (1, 2) and {CODED}"),
    Change("C08", "2025-02-24", "2025-02", "green",
           "Congestion-zone fee left empty for trips with no payment code, then filled in",
           "reporting problem", "no-code trips with the fee missing",
           "cbd_congestion_fee is null", scope=f"not ({CODED})",
           rule="Leave the missing values empty. Never turn them into zero, because the gap shows "
                "that some of those trips did pay $0.75.",
           rule_check=f"round(total_amount - ({BASE}), 2) in (0, 0.75, 2.75, 3.5)",
           rule_scope=f"not ({CODED}) and cbd_congestion_fee is null and vendorid = 2"),
    Change("C09", "2026-03-15", "2026-03", "yellow",
           "Airport fee rose from $1.75 to $2.00; vendor 1 switched about four days late",
           "real-world change", "fee-paying airport trips charged $2.00",
           "abs(airport_fee) = 2", scope="airport_fee <> 0",
           source="Port Authority approved fee schedule (from 2026-03-15)",
           rule="Keep the amounts as published. Accept both amounts around the switch. Do not "
                "correct vendor 1's late trips to $2.00. Vendor 7 is left out of this check, "
                "because it puts other charges in this column.",
           rule_check="abs(airport_fee) in (1.75, 2)",
           rule_scope="airport_fee <> 0 and vendorid in (1, 2)"),
    Change("C10", "2026-06", "2026-06", "yellow", "New `request_source` column (also green)",
           "format change", "trips with a request source", "request_source is not null",
           source="TLC yellow dictionary, 2026-11-05",
           rule="Add the column, empty for files before June 2026.",
           rule_check="request_source is null or coalesce(payment_type, 0) = 0"),
    Change("C11", "2026-07-13", "2026-07", "yellow",
           "Vendor 1 began sending ordinary metered trips with rate code 99",
           "reporting problem", "vendor 1 coded trips with rate code 99 and a surcharge",
           "ratecodeid = 99 and extra > 0", scope=f"vendorid = 1 and {CODED}",
           source="TLC yellow dictionary (99 = null/unknown)",
           rule="Keep 99 as unknown. Do not map it to standard rate, and do not drop the trips.",
           rule_check="ratecodeid in (1, 2, 3, 4, 5, 6, 99)",
           rule_scope=f"vendorid = 1 and {CODED}"),
    Change("C12", "2026-08", "2026-08", "yellow",
           "New request source `HV0005` (also green)", "real-world change",
           "trips from HV0005", "coalesce(request_source, '') = 'HV0005'",
           source="TLC yellow dictionary (HVXXXX = high volume); TLC user guide (HV0005 = Lyft)",
           rule="Accept the new code and keep its trips.",
           rule_check="request_source in ('CC', 'A') or request_source like 'HV____' "
                      "or request_source like 'EH____'",
           rule_scope="request_source is not null"),
    Change("U01", "2024-03", "2024-03", "yellow", "Trips with no payment code nearly doubled",
           "unknown", "trips with no payment code", f"not ({CODED})", testable=False,
           why_not="The dictionary says what the trips are, but not why they jumped."),
    Change("U02", "2024-09", "2024-09", "yellow", "Vendor 6 fare parts stopped adding up",
           "unknown", "vendor 6 trips that add up", f"abs(total_amount - ({BASE})) < 0.005",
           scope="vendorid = 6", testable=False,
           why_not="The fare is about $3 while the total is about $30. The rest is unexplained. "
                   "Before this, vendor 6 added up on over 97% of trips in 2022 and 2023."),
    Change("U03", "2025-07", "2025-07", "yellow", "Vendor 6 stopped ending trips before they began",
           "unknown", "vendor 6 trips that end before they start",
           "tpep_dropoff_datetime < tpep_pickup_datetime", scope="vendorid = 6", testable=False,
           why_not="It is a reporting problem, but the true times cannot be recovered."),
    Change("U04", "2025-12", "2025-12", "yellow",
           "Vendor 2 negative records with no payment code stopped", "unknown",
           "vendor 2 no-code trips with a negative total", "total_amount < 0",
           scope=f"vendorid = 2 and not ({CODED})", testable=False,
           why_not="Refunds may have stopped, or may no longer be published."),
    Change("U05", "2025-12", "2025-12", "yellow",
           "Vendor 1 trips with no payment code stopped adding up", "unknown",
           "vendor 1 no-code trips that add up or miss exactly $2.50",
           f"round(total_amount - ({BASE}), 2) in (0, 2.5)",
           scope=f"vendorid = 1 and not ({CODED})", testable=False,
           why_not="The remaining gaps follow no published charge."),
    Change("U06", "2026-06-01", "2026-06", "yellow",
           "About 140,000 vendor 1 trips a month disappeared", "unknown",
           "vendor 1 coded trips with code 99 and no surcharge",
           "ratecodeid = 99 and extra = 0 and improvement_surcharge = 0",
           scope=f"vendorid = 1 and {CODED}", testable=False,
           why_not="They stop exactly on 1 June. No official document found says why."),
    Change("U07", "2025-01-05", "2025-01", "yellow",
           "Vendor 2 refunds gave back the $0.75 fee but showed $0 in the fee column",
           "reporting problem", "vendor 2 coded refunds that are $0.75 larger than their parts",
           f"round(total_amount - ({BASE} + congestion_surcharge + airport_fee "
           "+ cbd_congestion_fee), 2) = -0.75",
           scope=f"vendorid = 2 and {CODED} and total_amount < 0", testable=False,
           why_not="Left out by the owner's decision when approving C07. It stopped on "
                   "27 January 2025."),
]  # fmt: skip


def shift(month: str, by: int) -> str:
    n = int(month[:4]) * 12 + int(month[5:]) - 1 + by
    return f"{n // 12}-{n % 12 + 1:02d}"


def measure(c: Change) -> dict[str, Any]:
    out: dict[str, Any] = {**asdict(c), "months": []}
    con = duckdb.connect(config={"threads": 3, "memory_limit": "2GB"})
    for month in (shift(c.month, d) for d in (-2, -1, 0, 1)):
        path = f"{RAW.as_posix()}/{c.taxi}_tripdata_{month}.parquet"
        cols = {
            r[0].lower()
            for r in con.execute("describe select * from read_parquet(?)", [path]).fetchall()
        }
        # A column that is not in the file is reported as missing, never as zero.
        absent = [x for x in ("cbd_congestion_fee", "request_source") if x not in cols]
        row: dict[str, Any] = {"month": month}
        if c.share and not any(a in c.share for a in absent):
            n, k = con.execute(
                f"select count(*), count(*) filter ({c.share}) "  # noqa: S608
                f"from read_parquet('{path}') where {c.scope}"
            ).fetchone()  # type: ignore[misc]
            row |= {"in_scope": n, "matching": k}
        if c.rule_check and not any(a in c.rule_check + c.rule_scope for a in absent):
            n, k = con.execute(
                f"select count(*), count(*) filter ({c.rule_check}) "  # noqa: S608
                f"from read_parquet('{path}') where {c.rule_scope or 'true'}"
            ).fetchone()  # type: ignore[misc]
            row |= {"rule_scope": n, "rule_holds": k}
        out["months"].append(row)
    return out


def upper(n: int) -> float:
    """Exact 95% upper limit (two-sided) on an error rate when 0 of n independent cases fail."""
    return float(1 - 0.025 ** (1 / n))


def cell(r: dict[str, Any]) -> str:
    if "in_scope" not in r:
        return "no column"
    if not r["in_scope"]:
        return "no trips"
    share = 100 * r["matching"] / r["in_scope"]
    return f"{r['matching']:,} of {r['in_scope']:,} ({share:.1f}%)"


def group_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    month = {r["id"]: r["month"] for r in rows}
    held = [g for g, ids in GROUPS.items() if month[ids[0]] >= HELD_OUT_FROM]
    return {
        "groups": GROUPS,
        "tuning": [g for g in GROUPS if g not in held],
        "held_out": held,
        "upper_limit_if_no_errors": {
            "all_groups": upper(len(GROUPS)),
            "held_out": upper(len(held)),
        },
    }


def write(rows: list[dict[str, Any]], groups: dict[str, Any]) -> None:
    test = [r for r in rows if r["testable"]]
    held, limit = groups["held_out"], groups["upper_limit_if_no_errors"]
    text = [
        f"""# Real changes in the taxi files

Generated by `python -m fixreferee.audit.changes`. Do not edit by hand.
Files covered: yellow and green, 2022-01 to 2026-10.

**{len(rows)} changes found. {len(test)} have an approved reference fix and can be tested. The other
{len(rows) - len(test)} are not scored and stay out of the baseline.**

## Are there enough? No.

Changes with the same cause or release count once, so the {len(test)} changes make
{len(GROUPS)} independent groups: {len(groups["tuning"])} for tuning and {len(held)} held out.

| If the referee makes no mistakes on | The true error rate could still be |
|---|---|
| the {len(held)} held-out groups | up to {100 * limit["held_out"]:.0f}% |
| all {len(GROUPS)} groups | up to {100 * limit["all_groups"]:.0f}% |

These are 95% limits and best cases. False approvals count only groups with at least one bad fix,
and false rejections only groups with at least one good fix, so the real limits may be wider.
Showing a rate below 10% takes about 36 groups.

The 2026 changes are **held out, not blind**, because they were seen while the project was built.
The blind test is TLC months published after the referee is frozen.

| Group | Changes | Use |
|---|---|---|"""
    ]
    for g, ids in GROUPS.items():
        text.append(f"| {g} | {', '.join(ids)} | {'held out' if g in held else 'tuning'} |")
    for title, group in (
        ("Testable changes", test),
        ("Not scored", [r for r in rows if not r["testable"]]),
    ):
        text.append(f"\n## {title}\n")
        for r in group:
            text.append(
                f"\n### {r['id']}. {r['title']}\n\n- **When:** {r['date']}"
                f" ({r['taxi']})\n- **Label:** {r['label']}\n- **Source:** {r['source']}"
            )
            if r["why_not"]:
                text.append(f"- **Why not scored:** {r['why_not']}")
            if r["share"]:
                text.append(f"\nNumber of {r['measure']}:\n")
                text.append("| " + " | ".join(m["month"] for m in r["months"]) + " |")
                text.append("|" + "---|" * 4)
                text.append("| " + " | ".join(cell(m) for m in r["months"]) + " |")
            else:
                text.append("- **Proof:** see the schema table in `drift-catalogue.md`")
            if r["rule"]:
                last = next(m for m in reversed(r["months"]) if m.get("rule_scope"))
                months = [m for m in r["months"] if m.get("rule_scope")]
                held = sum(m["rule_holds"] for m in months)
                total = sum(m["rule_scope"] for m in months)
                text.append(
                    f"\n**Reference fix (approved 2026-12-26):** {r['rule']}\n\n"
                    f"Rule check: holds for {held:,} of {total:,} trips in scope "
                    f"({100 * held / total:.2f}%), {months[0]['month']} to "
                    f"{last['month']}."
                )
    DOC.write_text("\n".join(text) + "\n", encoding="utf-8")


def main() -> None:
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(measure, CHANGES))
    (OUT / "real_changes.json").write_text(json.dumps(rows, indent=1) + "\n")
    groups = group_summary(rows)
    (OUT / "groups.json").write_text(json.dumps(groups, indent=1) + "\n")
    write(rows, groups)
    for r in rows:
        held = [
            f"{m['rule_holds'] / m['rule_scope']:.4f}" for m in r["months"] if m.get("rule_scope")
        ]
        print(r["id"], r["label"], "|", [cell(m) for m in r["months"]], "| rule", held)


if __name__ == "__main__":
    main()
