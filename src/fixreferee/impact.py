"""The Impact page's words and numbers, from the analytics tables. `fixreferee.web` writes them out.

Money is in whole cents, so nothing the page adds up can drift.
"""

from __future__ import annotations

import csv
import json
import tomllib
from collections import defaultdict
from pathlib import Path
from typing import Any

TABLES = "results/analytics"
WHAT_IF = f"{TABLES}/fact_what_if.csv"
COMPARED = f"{TABLES}/fact_reported_vs_correct.csv"
BRIDGE = f"{TABLES}/fact_bridge.csv"
EXPOSED = f"{TABLES}/fact_exposure.csv"
RULES = f"{TABLES}/dim_rule.csv"
MONTHS = f"{TABLES}/dim_month.csv"
LATE = f"{TABLES}/left_out_2023-01.json"
ATHENA = f"{TABLES}/athena_check.json"
CHANGES = "results/phase0/real_changes.json"
WORDS = "analytics/kpis.toml"
SQL = "analytics/sql/fact_what_if.sql"
OPENS_ON = "2026-09"
BRIDGES = ("2023-01", "2026-09")
SHOWN_KPIS = ("gap", "exposed_share")


def rows(path: str) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cents(dollars: str) -> int:
    whole, _, part = dollars.partition(".")
    value = int(whole.lstrip("-")) * 100 + int(part.ljust(2, "0")[:2])
    return -value if dollars.startswith("-") else value


def late_surcharges() -> str:
    """Why today's query leaves out more than the bridge's last step, in the month it does."""
    from fixreferee.web import usd

    late = json.loads(Path(LATE).read_text("utf-8"))
    [today] = [r for r in rows(WHAT_IF) if (r["month"], r["rules_off"]) == (late["month"], "none")]
    left = late["today_leaves_out"]
    if (int(today["missing_trips"]), cents(today["missing_charges"])) != (
        left["trips"],
        round(100 * left["charges"]),
    ):
        raise SystemExit("The switches and the late surcharges differ")
    [rule] = [r for r in rows(RULES) if r["rule_id"] == "surcharge_100"]
    return (
        f"Today’s query leaves out {usd(left['charges'])} that month, because it also rejects "
        f"{late['old_query_accepted']['trips']:,} trips the old query accepted: they still charged "
        f"the old ${rule['old_amount']} surcharge."
    )


def share(part: int, of: int) -> str:
    return f"{100 * part / of:.1f}%"


def full_month_gaps(rules: list[dict[str, str]]) -> list[dict[str, Any]]:
    """For each rule, the first full month after it started, with only that rule missed."""
    months = [m["month"] for m in rows(MONTHS)]
    found = []
    for rule in rules:
        month = months[months.index(rule["start_date"][:7]) + 1]
        [row] = [
            r
            for r in rows(COMPARED)
            if r["month"] == month and r["missed_rule_id"] == rule["rule_id"]
        ]
        found.append(
            {
                "rule": rule["rule_name"],
                "month": month,
                "cents": cents(row["missing_charges"]),
                "correct": cents(row["correct_charges"]),
            }
        )
    return sorted(found, key=lambda g: -g["cents"])


def bridge(month: str) -> dict[str, Any]:
    """From a query unchanged since 2022 to the approved answer. The steps must add up exactly."""
    steps: dict[int, dict[str, Any]] = {}
    for r in rows(BRIDGE):
        if r["month"] == month and r["scenario"] == "never updated":
            step = steps.setdefault(
                int(r["step_order"]), {"name": r["step_name"], "kind": r["kind"], "cents": 0}
            )
            step["cents"] += cents(r["charges"])
    ordered = [steps[k] for k in sorted(steps)]
    start, *middle, end = ordered
    if start["cents"] + sum(s["cents"] for s in middle) != end["cents"]:
        raise SystemExit(f"The bridge for {month} doesn't add up")
    return {"month": month, "steps": ordered}


def impact() -> dict[str, Any]:
    from fixreferee.web import REPO, day, fact, millions, usd

    rules = rows(RULES)
    months = rows(MONTHS)
    exposed = {(r["month"], r["rule_id"]): r for r in rows(EXPOSED)}
    what_if: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows(WHAT_IF):
        off = [] if r["rules_off"] == "none" else r["rules_off"].split(",")
        what_if[r["month"]].append(
            {
                "off": off,
                "correct": cents(r["correct_charges"]),
                "reported": cents(r["reported_charges"]),
                "missing": cents(r["missing_charges"]),
                "trips": int(r["missing_trips"]),
            }
        )
    answered = [m["month"] for m in months if m["has_approved_answer"] == "true"]
    if answered != list(what_if):
        raise SystemExit("The switches and the approved months differ")
    gaps = full_month_gaps(rules)
    shares = [g["cents"] / g["correct"] for g in gaps]
    changes = json.loads(Path(CHANGES).read_text("utf-8"))
    [new_code] = [c for c in changes if c["id"] == "C12"]
    [seen] = [m for m in new_code["months"] if m["month"] == new_code["month"]]
    first, last = months[0]["month"], months[-1]["month"]
    [opening] = [r for r in rows(COMPARED) if r["month"] == OPENS_ON and r["missed_rule_id"]]
    athena = json.loads(Path(ATHENA).read_text("utf-8"))
    values = sum(t["values_compared"] for t in athena["tables"].values())
    words = tomllib.loads(Path(WORDS).read_text("utf-8"))
    code = "source_hv0005"

    def rule(r: dict[str, str]) -> dict[str, Any]:
        official = r["start_date_is"] == "official date"
        began = day(r["start_date"])
        named = r["rule_id"] == code
        return {
            "id": r["rule_id"],
            "name": r["rule_name"],
            "said": "request source HV0005" if named else f"the {r['rule_name']}",
            "from": r["start_date"][:7],
            "began": f"From {began}" if official else f"First seen {began}",
            "cannot": f"Can’t be switched off: {'it started on' if official else 'first seen on'} "
            f"{began}",
            "about": fact(
                "TLC’s code for where a trip was requested: here, Lyft. New in "
                f"{day(new_code['month'])}, on {seen['matching']:,} trips.",
                CHANGES,
                RULES,
            )
            if named
            else None,
            # Empty where TLC didn't record it, which isn't the same as zero.
            "cents": [
                cents(x) if (x := exposed[m["month"], r["rule_id"]]["exposed_charges"]) else None
                for m in months
            ],
        }

    return {
        "title": fact(
            "Miss one rule change, and the next full month’s report would leave out "
            f"{100 * min(shares):.0f}% to {100 * max(shares):.1f}% of charges",
            COMPARED,
        ),
        "intro": fact(
            "New York yellow taxi charges, five rule changes since 2022. This is a what-if: no "
            "real report left these charges out.",
            RULES,
        ),
        "first": fact(
            f"This is {day(OPENS_ON)} with every rule on. Switch off Request source HV0005 first, "
            "and watch the report shrink.",
            WHAT_IF,
        ),
        "opensOn": OPENS_ON,
        "tryFirst": code,
        "months": [
            {
                "id": m["month"],
                "name": day(m["month"]),
                "short": day(m["month"])[:3] + " " + m["year"],
                "year": m["year"] if m["month_number"] == "1" else None,
                "answered": m["month"] in what_if,
                "cents": cents(exposed[m["month"], rules[0]["rule_id"]]["month_charges"]),
            }
            for m in months
        ],
        "rules": [rule(r) for r in rules],
        "whatIf": [{"month": m, "rows": found} for m, found in what_if.items()],
        "allOff": fact(
            "This is today’s query with all five rules off. It isn’t the 2022 query, which also "
            "lacks other changes.",
            WHAT_IF,
        ),
        "overview": fact(
            "Each chart shows the same total charges a month. The coloured part is on trips that "
            f"used that rule. {day(first)} to {day(last)}, US dollars, same scale throughout.",
            EXPOSED,
        ),
        "scale": {"cents": 100_000_000_00, "name": "$100M"},
        "overviewNotes": [
            fact(
                "One trip can use several rules, so the shares don’t add up to 100%. They’re "
                "shares of every charge in TLC’s file, so the totals here are slightly different "
                "from the correct charges above.",
                EXPOSED,
            ),
            fact(
                "Using a rule doesn’t always mean being left out without it: today’s query can’t "
                "check that trips with no payment code add up, so it keeps them. TLC recorded the "
                "request source only from June 2026.",
                EXPOSED,
                SQL,
            ),
            fact(
                "Sources: TLC yellow taxi files, TLC’s fare page and the Port Authority’s fee "
                "documents.",
                RULES,
            ),
        ],
        "bridge": {
            "title": fact(
                f"A query unchanged since 2022 would report {usd(cents_of(BRIDGES[0]) / 100)} of "
                f"{day(BRIDGES[0])}’s {millions(cents_of(BRIDGES[0], -1))}",
                BRIDGE,
            ),
            "intro": fact(
                "Each step adds the trips the old query would leave out, until the total is the "
                "correct one. A trip counts once, at the last rule it needed. So the size of a "
                "step here can differ from switching that rule off above.",
                BRIDGE,
            ),
            "months": [
                {
                    **bridge(m),
                    "name": day(m),
                    "note": fact(late_surcharges(), LATE, WHAT_IF, RULES)
                    if m == BRIDGES[0]
                    else None,
                }
                for m in BRIDGES
            ],
        },
        "ranking": {
            "title": fact(
                f"Missing the {gaps[0]['rule']} would leave out the most: "
                f"{millions(gaps[0]['cents'])} in one month",
                COMPARED,
            ),
            "intro": fact(
                "Charges left out if today’s query missed only that rule, in the first full month "
                "after it started. Don’t add these together: they’re different months, and one "
                "trip can need several rules.",
                COMPARED,
            ),
            "rows": [
                {
                    "rule": g["rule"],
                    "month": day(g["month"]),
                    "cents": g["cents"],
                    "share": share(g["cents"], g["correct"]),
                }
                for g in gaps
            ],
        },
        "kpis": [
            {
                "name": words[k]["name"],
                "means": fact(words[k]["means"] + ".", WORDS),
                "misleads": fact(words[k]["misleads"] + ".", WORDS),
            }
            for k in SHOWN_KPIS
        ],
        "checked": [
            fact(
                f"I counted all {sum(map(len, what_if.values()))} combinations of month and rules "
                "from real trips. Then I counted them again by cutting those rules out of the "
                "approved query and running it on TLC’s own files. Every row matched.",
                WHAT_IF,
                "src/fixreferee/tables.py",
            ),
            fact(
                f"I also ran the SQL for the other tables in Amazon Athena. All {values:,} values "
                "matched. The table behind the switches was added later and hasn’t been run there.",
                ATHENA,
            ),
            fact("No AI model decided any number on this page.", "docs/reference-v2.md"),
        ],
        "fails": [
            fact(
                "It assumes a query that rejects any amount or code it doesn’t know. A query with "
                "no such checks wouldn’t leave these trips out, but it wouldn’t catch bad ones "
                "either.",
                SQL,
            ),
            fact(
                f"Only {len(answered)} of {len(months)} months have an approved answer. You can’t "
                f"pick the others above, and {day(last)}, the newest month, is one of them.",
                MONTHS,
            ),
            fact(
                "“Correct” means the answer I approved, not one TLC published. In "
                f"{day(OPENS_ON)} it leaves out {usd(float(opening['undecided_charges']))} on "
                f"trips I couldn’t settle and {usd(float(opening['not_valid_charges']))} on trips "
                "marked invalid.",
                COMPARED,
            ),
            fact(
                "It covers yellow taxis only, and cash tips aren’t in TLC’s files. There may be "
                "rule changes I haven’t found.",
                MONTHS,
                CHANGES,
            ),
        ],
        "sql": {"name": "fact_what_if.sql", "text": Path(SQL).read_text("utf-8").rstrip()},
        "links": [
            {"name": "All the SQL", "to": f"{REPO}/tree/main/analytics/sql"},
            {"name": "The tables as CSV files", "to": f"{REPO}/tree/main/results/analytics"},
            {"name": "Every KPI definition", "to": f"{REPO}/blob/main/docs/kpis.md"},
            {"name": "What each column means", "to": f"{REPO}/blob/main/docs/analytics.md"},
        ],
    }


def cents_of(month: str, step: int = 0) -> int:
    return int(bridge(month)["steps"][step]["cents"])
