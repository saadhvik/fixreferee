"""Tests use the real published files and results only. No made-up trip records."""

import json
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from fixreferee.audit.changes import upper
from fixreferee.audit.download import RAW, published_files, sha256
from fixreferee.audit.schemas import diff

RESULTS = Path("results/phase0")


def load(name: str):
    return json.loads((RESULTS / name).read_text())


def columns(taxi: str, month: str):
    return [tuple(c) for c in load("schemas.json")[taxi][month]["columns"]]


def test_months_are_complete():
    for taxi, months in load("schemas.json").items():
        first, last = min(months), max(months)
        n = (int(last[:4]) - int(first[:4])) * 12 + int(last[5:]) - int(first[5:]) + 1
        assert first == "2022-01" and len(months) == n, taxi


def test_links_are_filtered_by_month_and_deduplicated():
    urls = [f["url"] for f in load("source_manifest.json")["files"]]
    page = " ".join(f'href="{u} "' for u in urls * 2)
    got = published_files(page, "2026-01")
    assert len(got) == 20 and all("2026-" in u for u in got)


def test_same_schema_has_no_changes():
    assert diff(columns("yellow", "2022-01"), columns("yellow", "2022-02")) == []


def test_recased_column_is_not_reported_as_lost():
    changes = diff(columns("yellow", "2023-01"), columns("yellow", "2023-02"))
    kinds = {c["kind"] for c in changes}
    assert "recased" in kinds and not kinds & {"added", "removed"}


def test_dropped_column_is_found():
    changes = diff(columns("yellow", "2025-01"), columns("yellow", "2024-12"))
    assert [c for c in changes if c["kind"] == "removed"] == [
        {"kind": "removed", "column": "cbd_congestion_fee", "from": "double"}
    ]


def test_profile_counts_match_file_footers():
    schemas = load("schemas.json")
    for r in load("value_profile.json"):
        assert r["totals"]["trips"] == schemas[r["taxi"]][r["month"]]["rows"]


def test_vendor_groups_cover_every_trip():
    seen: dict[tuple[str, str], int] = {}
    for r in load("vendor_meaning.json"):
        seen[r["taxi"], r["month"]] = seen.get((r["taxi"], r["month"]), 0) + r["trips"]
    for r in load("value_profile.json"):
        assert seen[r["taxi"], r["month"]] == r["totals"]["trips"]


needs_data = pytest.mark.skipif(not any(RAW.glob("*.parquet")), reason="raw files not downloaded")


@needs_data
def test_raw_files_match_manifest():
    for f in load("source_manifest.json")["files"]:
        assert sha256(RAW / f["file"]) == f["sha256"], f["file"]


@needs_data
@pytest.mark.parametrize("month", ["2022-01", "2024-08", "2026-10"])
def test_pyarrow_agrees_on_totals_and_vendor_rule(month):
    """Recount with a second engine, so a DuckDB mistake cannot check itself."""
    t = pq.read_table(RAW / f"yellow_tripdata_{month}.parquet")
    prof = next(
        r for r in load("value_profile.json") if (r["taxi"], r["month"]) == ("yellow", month)
    )
    assert pc.sum(t["total_amount"]).as_py() == pytest.approx(prof["totals"]["total_amount"])
    v1 = t.filter(pc.and_(pc.equal(t["VendorID"], 1), pc.not_equal(t["payment_type"], 0)))
    parts = v1["fare_amount"]
    for c in ("extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge"):
        parts = pc.add(parts, v1[c])
    ok = pc.less(pc.abs(pc.subtract(v1["total_amount"], parts)), 0.005)
    row = next(
        r
        for r in load("vendor_meaning.json")
        if (r["taxi"], r["month"], r["vendor"], r["no_payment_code"]) == ("yellow", month, 1, False)
    )
    assert v1.num_rows == row["trips"]
    assert pc.mean(ok).as_py() == pytest.approx(row["adds_up_if_extra_includes"], abs=1e-6)


def test_unknown_changes_are_never_testable():
    for c in load("real_changes.json"):
        assert not (c["testable"] and c["label"] == "unknown"), c["id"]
        assert c["testable"] == bool(c["rule"]), c["id"]
        assert c["testable"] or c["why_not"], c["id"]


def test_every_draft_rule_holds_on_the_real_trips():
    for c in load("real_changes.json"):
        for m in c["months"]:
            if m.get("rule_scope"):
                assert m["rule_holds"] / m["rule_scope"] > 0.98, (c["id"], m)


def test_upper_limit_for_zero_errors():
    assert upper(36) < 0.10 < upper(35)
    assert upper(72) < 0.05 < upper(71)


@needs_data
def test_pyarrow_agrees_on_the_vendor_1_disappearance():
    row = next(c for c in load("real_changes.json") if c["id"] == "U06")
    for m in row["months"]:
        t = pq.read_table(RAW / f"yellow_tripdata_{m['month']}.parquet")
        t = t.filter(pc.and_(pc.equal(t["VendorID"], 1), pc.not_equal(t["payment_type"], 0)))
        assert t.num_rows == m["in_scope"]
        hit = pc.and_(pc.equal(t["RatecodeID"], 99), pc.equal(t["extra"], 0))
        hit = pc.and_(hit, pc.equal(t["improvement_surcharge"], 0))
        assert pc.sum(hit).as_py() == m["matching"]


def test_groups_hold_every_testable_change_once():
    testable = sorted(c["id"] for c in load("real_changes.json") if c["testable"])
    groups = load("groups.json")
    assert sorted(i for ids in groups["groups"].values() for i in ids) == testable
    assert sorted(groups["tuning"] + groups["held_out"]) == sorted(groups["groups"])


def test_reference_tables_have_one_row_per_source_row():
    s = json.loads(Path("results/reference/summary.json").read_text())
    for r in s["changes"]:
        assert r["source_rows"] == r["reference_rows"] == r["distinct_rows"], r["change"]
    listed = pq.read_table("results/reference/exceptions.parquet")
    assert listed.num_rows == sum(r["left_out"] for r in s["changes"])
    assert s["c02"]["trips"] == s["c02"]["counted_once"]
    assert s["c07"]["trips"] == s["c07"]["refunds"] == s["c07"]["fee_column_is_zero"]


def test_requests_do_not_ask_for_a_wrong_fix_or_name_the_answer():
    prompts = list(Path("results/fixes/prompts").glob("*.txt"))
    assert len(prompts) == 12
    for f in prompts:
        asked = f.read_text(encoding="utf-8").split("<current_query>")[0].lower()
        for word in ("wrong", "mistake", "bug", "break", "reference", "referee"):
            assert word not in asked, (f.name, word)
