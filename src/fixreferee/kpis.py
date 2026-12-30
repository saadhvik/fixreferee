"""The KPI dictionary, with each KPI's current value worked out from the analytics tables.

Writes `results/analytics/kpis.json` and `docs/kpis.md`.
"""

from __future__ import annotations

import json
import tomllib
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

from fixreferee.tables import OUT, rows

WORDS = Path("analytics/kpis.toml")
VALUES = OUT / "kpis.json"
PAGE = Path("docs/kpis.md")
ARRIVALS = Path("results/monthly/arrivals.json")
FIRST_RUN = Path("results/monthly/first_run.json")
QUESTION = (
    "Which charging rules does our revenue report depend on, and what happens if we miss a change?"
)


def share(part: Decimal, whole: Decimal) -> float:
    return round(float(part / whole), 6)


def values(as_of: date) -> dict[str, Any]:
    months = [r["month"] for r in rows("dim_month")]
    newest = months[-1]
    trips = [r for r in rows("fact_month_vendor") if r["month"] == newest]

    def total(column: str) -> Decimal:
        return sum((Decimal(r[column]) for r in trips), Decimal(0))

    missed = [r for r in rows("fact_reported_vs_correct") if r["scenario"] == "newest rule missed"]
    gap = missed[-1]
    names = {r["rule_id"]: r["rule_name"] for r in rows("dim_rule")}
    rule = max(rows("dim_rule"), key=lambda r: r["start_date"])
    y, m = (int(x) for x in newest.split("-"))
    ended = date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
    return {
        "newest_month": newest,
        "as_of": as_of.isoformat(),
        "total_charges": float(total("total_charges")),
        "valid_charges": float(total("valid_charges")),
        "share_invalid": share(
            total("total_charges") - total("valid_charges"), total("total_charges")
        ),
        "share_no_payment_code": share(total("no_payment_code_charges"), total("total_charges")),
        "gap": {
            "month": gap["month"],
            "rule": names[gap["missed_rule_id"]],
            "charges": float(gap["missing_charges"]),
            "share": share(Decimal(gap["missing_charges"]), Decimal(gap["correct_charges"])),
        },
        "exposed_share": {
            names[r["rule_id"]]: float(r["share_of_month"])
            for r in rows("fact_exposure")
            if r["month"] == newest
        },
        "months_since_change": len(months) - 1 - months.index(rule["start_date"][:7]),
        "newest_rule": rule["rule_name"],
        "freshness_days": (as_of - ended).days,
    }


def shown(v: dict[str, Any]) -> dict[str, str]:
    """Each KPI's value in words, with its unit and month."""
    at = v["newest_month"]
    gap = v["gap"]
    return {
        "total_charges": f"${v['total_charges']:,.2f}, {at}",
        "valid_charges": f"${v['valid_charges']:,.2f}, {at}. "
        f"{v['share_no_payment_code']:.1%} of total charges have no payment code",
        "share_invalid": f"{v['share_invalid']:.2%}, {at}",
        "gap": f"${gap['charges']:,.2f}, {gap['share']:.1%} of correct charges, "
        f"{gap['month']}, if the query had missed: {gap['rule']}. "
        f"{at} has no approved answer",
        "exposed_share": "; ".join(f"{k}: {x:.1%}" for k, x in v["exposed_share"].items())
        + f". All {at}",
        "months_since_change": f"{v['months_since_change']}, up to {at}. "
        f"The newest is: {v['newest_rule']}",
        "freshness": f"{at}, which ended {v['freshness_days']} days before {v['as_of']}",
    }


def page() -> str:
    words = tomllib.loads(WORDS.read_text("utf-8"))
    now = shown(json.loads(VALUES.read_text("utf-8")))
    usual = median(json.loads(ARRIVALS.read_text("utf-8"))["days_from_month_end_to_tlc_date"])
    updates = {
        "tables": f"Once a month at most. TLC's file usually comes about {usual:.0f} days after "
        "the month ends. "
        "Someone then has to rebuild the tables: the job in AWS doesn't",
        "answers": "Only when a person approves an answer for a new month",
    }
    out = [
        "# KPI dictionary",
        "",
        "Made by `python -m fixreferee.kpis`. Don't edit this page by hand.",
        "",
        f"**The question:** {QUESTION}",
        "",
        "Every KPI covers yellow taxis only, in US dollars that riders were charged. The table "
        "definitions are in "
        "[Analytics tables](analytics.md).",
        "",
        "| KPI | Level | Now |",
        "|---|---|---|",
        *(f"| {k['name']} | {k['level']} | {now[key]} |" for key, k in words.items()),
        "",
        "**Headline** numbers answer the question, and a page shows at most three. **Supporting** "
        "numbers explain a "
        "headline. **Diagnostic** numbers tell you whether to trust the page.",
    ]
    for key, k in words.items():
        out += [
            "",
            f"## {k['name']}",
            "",
            f"{k['means']}. *{k['level'].capitalize()}.*",
            "",
            f"- **Now:** {now[key]}",
            f"- **Formula:** {k['formula']}",
            f"- **Left out:** {k['excluded']}",
            f"- **Updates:** {updates[k['updates']]}",
            f"- **Decision it supports:** {k['decision']}",
            f"- **How it can mislead:** {k['misleads']}",
        ]
    return "\n".join(out) + "\n"


def main() -> None:
    # The day TLC's newest file was fetched and checked.
    as_of = date.fromisoformat(json.loads(FIRST_RUN.read_text("utf-8"))["started"][:10])
    VALUES.write_text(json.dumps(values(as_of), indent=1) + "\n", "utf-8", newline="\n")
    PAGE.write_text(page(), "utf-8", newline="\n")


if __name__ == "__main__":
    main()
