"""The data platform: its settings, its rule for changed columns, and what it recorded."""

import json
from pathlib import Path
from typing import Any

import pytest

from fixreferee.intake.columns import decide
from fixreferee.intake.settings import problems, read

SITE = Path("results/platform")


def results(name: str) -> Any:
    return json.loads((SITE / name).read_text("utf-8"))


def published(settings: Any, month: str) -> list[tuple[str, str]]:
    return [(c["name"], c["type"]) for c in settings.columns if month >= c.get("since", "")]


@pytest.mark.parametrize("name", ["yellow", "green"])
def test_settings_are_complete(name: str) -> None:
    settings = read(name)
    assert not problems(settings.body)
    assert settings.month_of(settings.file_name("2026-10")) == "2026-10"
    with pytest.raises(ValueError, match="not named like"):
        settings.month_of("something_else.parquet")


def test_a_missing_part_or_unknown_charge_is_refused() -> None:
    body = json.loads(json.dumps(read("yellow").body))
    body["total"]["adds"]["new_fee"] = "new_fee"
    assert problems(body) == ["not a column: new_fee"]
    del body["checks"]
    assert problems(body) == ["missing part: checks"]


def test_the_rule_for_changed_columns() -> None:
    settings = read("yellow")
    now = published(settings, "2026-10")
    assert decide(settings, "2026-10", now).action == "continue"
    # A new fee nobody has explained waits for a person.
    assert decide(settings, "2026-10", [*now, ("night_fee", "DOUBLE")]).action == "hold"
    # A charge that disappears, turns into text or is empty stops the month.
    without = [c for c in now if c[0] != "tip_amount"]
    assert decide(settings, "2026-10", without).reasons == ["tip_amount is missing"]
    for type_ in ("VARCHAR", '"NULL"'):
        assert decide(settings, "2026-10", [*without, ("tip_amount", type_)]).action == "stop"
    # A fee isn't missed in months before it existed.
    before = published(settings, "2024-12")
    assert "cbd_congestion_fee" not in dict(before)
    assert decide(settings, "2024-12", before).action == "continue"
    assert decide(settings, "2025-01", before).action == "stop"


def test_a_column_that_is_always_empty_can_be_allowed() -> None:
    settings = read("green")
    now = [(n, '"NULL"' if n == "ehail_fee" else t) for n, t in published(settings, "2023-01")]
    assert decide(settings, "2023-01", now).action == "continue"


def test_no_column_or_dataset_is_named_in_the_engine() -> None:
    names = {c["name"] for d in ("yellow", "green") for c in read(d).columns}
    engine = ["build", "columns", "fetch", "look", "settings", "store"]
    files = [Path(f"src/fixreferee/intake/{n}.py") for n in engine]
    for path in [*files, *Path("warehouse").rglob("*.sql")]:
        text = path.read_text("utf-8").lower()
        assert not [n for n in names if n in text], path


def test_every_row_and_cent_is_accounted_for() -> None:
    found = results("yellow.json")
    manifest = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
    known = {f["file"]: f["sha256"] for f in manifest if f["file"].startswith("yellow_")}
    assert {m["file"]: m["sha256"] for m in found["months"]} == known
    for m in found["months"]:
        assert m["in"] == m["kept"] + m["set_aside"]
        assert m["in_cents"] == m["kept_cents"] + m["set_aside_cents"]
        assert m["report"]["rows"] == m["kept"]
        assert m["report"]["total_cents"] == m["kept_cents"]
        assert sum(m["reasons"].values()) >= m["set_aside"]
    assert all(t["met"] for t in found["status"]["targets"].values())
    audit = json.loads(Path("results/web/months.json").read_text("utf-8"))["months"]
    for m in found["months"]:
        if m["month"] in audit:
            assert audit[m["month"]]["trips"] == m["in"]
            assert audit[m["month"]]["total_cents"] == m["in_cents"]


def test_it_agrees_with_todays_job_and_with_itself() -> None:
    for m in results("beside.json")["months"]:
        assert m["different_answer"] == m["only_here"] == 0
        assert m["missing_here"] == m["set_aside_here"]
    for m in results("repeat.json")["months"]:
        assert m["same_rows"] and m["same_counts_and_money"]


def test_every_failure_test_passed_and_is_labelled() -> None:
    found = results("failures.json")
    assert "Not data" in found["note"]
    assert len(found["tests"]) == 14
    assert all(t["passed"] for t in found["tests"])
