"""The analytics tables add up, match the separately counted figures, and are documented."""

import copy
import json
import re
import tomllib
from datetime import date
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest

from fixreferee import kpis, stopped, tables
from fixreferee.tables import cents, rows

WORDS = tomllib.loads(tables.DICTIONARY.read_text("utf-8"))


@pytest.mark.parametrize("name", list(WORDS))
def test_every_column_is_explained_and_every_key_is_unique(name: str) -> None:
    table = rows(name)
    assert list(table[0]) == list(WORDS[name]["columns"])
    keys = [tuple(r[k] for k in WORDS[name]["key"]) for r in table]
    assert len(set(keys)) == len(keys)


def test_every_row_joins_to_its_lookup_tables() -> None:
    for column, table in (
        ("month", "dim_month"),
        ("rule_id", "dim_rule"),
        ("vendor_id", "dim_vendor"),
    ):
        known = {r[column] for r in rows(table)}
        for name in WORDS:
            if name != "check_totals" and column in WORDS[name]["columns"]:
                assert {r[column] for r in rows(name)} <= known | {""}, name


def test_the_figures_counted_separately_by_hand() -> None:
    """From the owner's own count of the raw files, not from this code."""
    months = rows("fact_month_vendor")
    exposed = {
        (r["month"], r["rule_id"]): Decimal(r["exposed_charges"] or 0)
        for r in rows("fact_exposure")
    }
    total = {r["month"]: Decimal(r["month_charges"]) for r in rows("fact_exposure")}
    assert sum(int(r["trips"]) for r in months) == 205_804_139
    assert len(rows("dim_month")) == 58
    assert total["2023-01"] == Decimal("82865192.22")
    assert exposed["2023-01", "surcharge_100"] == Decimal("82710201.87")
    october = [total["2026-10"]] + [
        exposed["2026-10", r]
        for r in ("surcharge_100", "congestion_075", "airport_200", "source_hv0005")
    ]
    millions = [round(x / 1_000_000, 2) for x in october]
    assert millions == [Decimal(x) for x in ("139.53", "139.34", "106.75", "20.50", "19.69")]


def test_every_bridge_adds_up_to_the_cent() -> None:
    ends = {(r["month"], r["scenario"]): r for r in rows("fact_reported_vs_correct")}
    sums: dict[Any, dict[str, int]] = {}
    for r in rows("fact_bridge"):
        s = sums.setdefault((r["month"], r["scenario"]), {"start": 0, "step": 0, "end": 0})
        s[r["kind"]] += cents(r["charges"])
    assert len(sums) == sum(1 for key in ends if key[1] != "up to date")
    for key, s in sums.items():
        assert s["start"] + s["step"] == s["end"] == cents(ends[key]["correct_charges"])
        assert s["start"] == cents(ends[key]["reported_charges"])


def test_months_without_an_answer_are_listed_not_zero() -> None:
    answered = {r["month"] for r in rows("dim_month") if r["has_approved_answer"] == "true"}
    assert {r["month"] for r in rows("fact_reported_vs_correct")} == answered
    assert "2026-10" not in answered


def test_a_source_that_was_not_recorded_is_empty_not_zero() -> None:
    for r in rows("fact_exposure"):
        assert (r["rule_status"] == "not recorded") == (r["exposed_charges"] == "")


def test_a_single_wrong_cent_stops_the_build() -> None:
    def typed(name: str) -> list[dict[str, Any]]:
        text = {"month", "rule_id", "scenario", "kind", "rules_off"}
        table: list[dict[str, Any]] = []
        for r in rows(name):
            table.append(
                {
                    k: int(v) if k.endswith("trips") and v else v or (None if k not in text else "")
                    for k, v in r.items()
                }
            )
        return table

    t = {
        n: typed(n)
        for n in (
            "fact_month_vendor",
            "fact_exposure",
            "fact_reported_vs_correct",
            "fact_bridge",
            "fact_what_if",
        )
    }
    raw: dict[str, dict[str, int]] = {}
    for r in t["fact_exposure"]:
        m = raw.setdefault(
            r["month"], {"trips": r["month_trips"], "charges": cents(r["month_charges"])}
        )
        m[r["rule_id"]] = cents(r["exposed_charges"] or 0)
    tables.cross_check(t, raw)
    for name, column in (
        ("fact_month_vendor", "total_charges"),
        ("fact_exposure", "exposed_charges"),
        ("fact_reported_vs_correct", "missing_charges"),
        ("fact_bridge", "charges"),
        ("fact_what_if", "reported_charges"),
    ):
        wrong = copy.deepcopy(t)
        wrong[name][0][column] = Decimal(wrong[name][0][column]) + Decimal("0.01")
        with pytest.raises(SystemExit):
            tables.cross_check(wrong, raw)


def test_the_page_is_up_to_date_and_never_says_money_was_lost() -> None:
    assert tables.PAGE.read_text("utf-8") == tables.page()
    text = " ".join(p.read_text("utf-8") for p in Path("analytics").rglob("*.*")).lower()
    assert not re.search(r"revenue lost|lost revenue|at risk", text)


def test_the_kpi_page_is_up_to_date_and_has_three_headlines_at_most() -> None:
    assert kpis.PAGE.read_text("utf-8") == kpis.page()
    saved = json.loads(kpis.VALUES.read_text("utf-8"))
    assert kpis.values(date.fromisoformat(saved["as_of"])) == saved
    words = tomllib.loads(kpis.WORDS.read_text("utf-8"))
    assert sum(k["level"] == "headline" for k in words.values()) <= 3
    assert set(words) == set(kpis.shown(saved))


def test_the_vendor_1_page_matches_its_results() -> None:
    assert stopped.PAGE.read_text("utf-8") == stopped.page()
    months = {m["month"]: m["trips"] for m in json.loads(stopped.OUT.read_text("utf-8"))["months"]}
    assert (months["2026-05"], months["2026-06"]) == (141_294, 1_448)


def test_athena_gave_the_same_tables_and_nothing_was_left_there() -> None:
    record = json.loads(tables.ATHENA.read_text("utf-8"))
    assert record["all_match"] and record["removed"] and record["usd_total"] < 1
    # fact_what_if came later. The page says it hasn't been run there.
    assert set(record["tables"]) == {*tables.MONTHLY, *tables.ONCE} - {"fact_what_if"}
    for name, t in record["tables"].items():
        assert t["rows"] == len(tables.rows(name))
        assert t["values_that_differ"] == t["rows_missing_or_extra"] == 0


def test_the_runbook_gives_the_measured_switch_times() -> None:
    text = Path("docs/runbook.md").read_text("utf-8")
    switch = json.loads(Path("results/web/switch.json").read_text("utf-8"))
    for way in ("to_old_page", "back_to_app"):
        assert str(switch[way]["whole_switch"]) in text


@pytest.mark.parametrize(
    ("month", "rules_off", "reported"),
    [
        ("2026-09", "none", "124262883.43"),
        ("2026-09", "source_hv0005", "107104993.77"),
        ("2025-02", "congestion_075", "47569275.00"),
        ("2023-01", "surcharge_100", "127399.75"),
    ],
)
def test_the_what_if_gives_the_owners_four_figures(
    month: str, rules_off: str, reported: str
) -> None:
    (row,) = [r for r in rows("fact_what_if") if (r["month"], r["rules_off"]) == (month, rules_off)]
    assert row["reported_charges"] == reported


def test_the_what_if_has_every_combination_of_the_rules_that_had_started() -> None:
    starts = {r["rule_id"]: r["start_date"][:7] for r in rows("dim_rule")}
    want = set()
    for m in rows("dim_month"):
        if m["has_approved_answer"] == "true":
            on = [r for r, start in starts.items() if start <= m["month"]]
            for n in range(len(on) + 1):
                want |= {(m["month"], ",".join(c) or "none") for c in combinations(on, n)}
    table = rows("fact_what_if")
    assert {(r["month"], r["rules_off"]) for r in table} == want
    for r in table:
        off = {k.removesuffix("_off") for k, v in r.items() if v == "true"}
        assert (",".join(x for x in starts if x in off) or "none") == r["rules_off"]


def test_a_combination_is_counted_not_added_up() -> None:
    table = {(r["month"], r["rules_off"]): r for r in rows("fact_what_if")}
    for (month, off), r in table.items():
        parts = off.split(",")
        if len(parts) > 1:
            apart = sum(cents(table[month, p]["missing_charges"]) for p in parts)
            assert (
                max(cents(table[month, p]["missing_charges"]) for p in parts)
                <= cents(r["missing_charges"])
                or "surcharge_100" in parts
            )
            assert cents(r["missing_charges"]) < apart, (month, off)
    pair = table["2026-09", "congestion_075,airport_200"]
    assert pair["missing_charges"] == "57061057.39"


def test_the_second_count_cuts_out_exactly_the_rules_named() -> None:
    today = tables.without("none")
    assert today == tables.TODAY.read_text("utf-8")
    every = tables.without(",".join(tables.WITHOUT))
    for gone in ("1.75", "HV0005", "timestamp '2022-12-19'", "coalesce(cbd_congestion_fee_clean"):
        assert gone in today and gone not in every


def test_all_rules_off_is_not_the_2022_query() -> None:
    never = {
        r["month"]: r for r in rows("fact_reported_vs_correct") if r["scenario"] == "never updated"
    }
    all_off: dict[str, dict[str, str]] = {}
    for r in rows("fact_what_if"):
        all_off[r["month"]] = r  # The last row of each month has the most rules off.
    assert all_off["2026-09"]["reported_charges"] != never["2026-09"]["reported_charges"]
