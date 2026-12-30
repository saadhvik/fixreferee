"""The web app's words must match the results, and the app must not hold facts of its own."""

import json
import re
from pathlib import Path

import pytest

from fixreferee.web import MODELS, OUT, build, month_after, month_state, next_check, written

SOURCES = sorted(Path("web/src").rglob("*.ts*"))
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
# These describe the app itself, not the results.
ALLOWED = {"200%", "under 0.1%", "over 99.9%"}


def test_the_words_are_up_to_date() -> None:
    for name, value in build().items():
        assert (OUT / name).read_text("utf-8") == written(value), name


def test_every_fact_names_a_file_that_exists() -> None:
    seen = 0

    def walk(x: object) -> None:
        nonlocal seen
        if isinstance(x, dict):
            if "from" in x and "text" in x:
                seen += 1
                assert x["from"] and all(Path(p).exists() for p in x["from"]), x["text"]
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(build())
    assert seen > 100


def without_sources(x: object) -> object:
    if isinstance(x, dict):
        return {k: without_sources(v) for k, v in x.items() if k != "from"}
    return [without_sources(v) for v in x] if isinstance(x, list) else x


def test_a_round_does_not_give_its_answer_away() -> None:
    asked = json.loads((OUT / "rounds.json").read_text("utf-8"))
    for item in [*asked, *json.loads((OUT / "replies.json").read_text("utf-8"))]:
        # The page gets the words, not the list of files behind them.
        text = json.dumps(without_sources(item)).lower()
        for model in MODELS.values():
            assert model.split()[0].split("-")[0].lower() not in text, (item["id"], model)
        assert not {"label", "referee", "validAfter", "model", "reasons"} & set(item)


def test_no_number_or_date_is_typed_into_the_app() -> None:
    assert SOURCES
    for path in SOURCES:
        code = re.sub(r"//.*|/\*.*?\*/", "", path.read_text("utf-8"))
        # The words a visitor reads: text between tags, and quoted text that has a space in it.
        # Styling, addresses and imports are not words.
        code = re.sub(r'(className|href|from|import)[=\s]+[{"`][^"`}]*["`}]', "", code)
        # Nor are the ends of a drawn line.
        code = re.sub(r"\b[xy][12]=(\"[^\"]*\"|\{[^}]*\})", "", code)
        # Nor are the shapes of the icons.
        code = re.sub(r"const MARKS = \{.*?\};|viewBox=\"[^\"]*\"", "", code, flags=re.S)
        words = re.findall(r">([^<>{}=;()]+)<", code)
        words += re.findall(r'"([^"\n]* [^"\n]*)"', code)
        for text in words:
            assert not re.search(rf"\d|\b({MONTHS})\b", text) or text in ALLOWED, (path, text)


# These write pages and documents. None of them decides a verdict.
PAGES = ("impact", "kpi", "kpis", "web")


def test_the_kpis_agree_with_the_published_labels_and_never_reach_a_verdict() -> None:
    kpis = json.loads((OUT / "kpi.json").read_text("utf-8"))
    labels = json.loads(Path("results/fixes/labels_v2.json").read_text("utf-8"))
    judged = [x for x in labels if x["label"] in ("good", "bad", "unknown")]
    assert sum(len(c["fixes"]) for c in kpis.values()) == len(judged)
    for x in judged:
        change = kpis[x["change"]]
        fix = change["fixes"][f"{x['change']}_{x['model'].replace('/', '_')}_{x['try']}"]
        right = change["reference"]
        missing, extra = (
            fix[k] for k in ("reference_valid_but_not_here", "valid_here_but_not_in_reference")
        )
        assert fix["valid"] == right["valid"] - missing + extra
        if "scored_trips" in x:
            assert fix["trips"] == x["scored_trips"]
            assert fix["genuine_not_valid_here"] == x["genuine_trips_still_rejected"]
    # Only the page builder may read them. kpis.py is the dictionary for the analytics tables.
    assert "kpi.json" not in Path("src/fixreferee/kpis.py").read_text("utf-8")
    code = [*Path("referee").glob("*"), *Path("sandbox").glob("*"), Path("action.yml")]
    code += [p for p in Path("src/fixreferee").glob("*.py") if p.stem not in PAGES]
    for path in code:
        if path.is_file():
            assert "kpi" not in path.read_text("utf-8").lower(), path


def test_rows_are_numbered_the_same_way_everywhere() -> None:
    receipt = json.loads(Path("results/story/receipt.json").read_text("utf-8"))
    first = json.loads((OUT / "rounds.json").read_text("utf-8"))[0]["trip"]
    assert (first["file"], first["row"]) == (receipt["file"], receipt["row"])
    page = Path("site/index.html").read_text("utf-8")
    assert f"Row {receipt['row']:,} of {receipt['file']}, counting from zero" in page
    assert "{trip.file}, counting from zero" in Path("web/src/parts.tsx").read_text("utf-8")


def test_the_next_check_follows_the_schedule_aws_is_running() -> None:
    assert next_check("2026-12-29")["at"] == "2027-01-04T10:00:00-05:00"
    # On the day itself the run may have started, so the page looks to the next one.
    assert next_check("2027-01-04")["day"] == "2027-01-11"
    assert next_check("2027-03-09")["at"] == "2027-03-15T10:00:00-04:00"
    assert next_check("2027-11-02")["at"] == "2027-11-08T10:00:00-05:00"
    with pytest.raises(SystemExit):
        next_check("2027-01-04", {"state": "ENABLED", "expression": "cron(0 10 15 * ? *)",
                                  "timezone": "America/New_York"})  # fmt: skip
    assert (month_after("2026-12"), month_after("2026-01")) == ("2027-01", "2026-02")


def test_a_month_without_a_verdict_is_never_shown_as_checked() -> None:
    # The words the monthly job writes, read from its own code.
    job = Path("infra/image/handler.py").read_text("utf-8")
    assert '"result": "not available"' in job and '"result": "fetched"' in job
    assert month_state({"fetch": {"result": "not available"}}) == "late"
    assert month_state({"fetch": {"result": "fetched"}, "changes": {}}) == "failed"
    assert month_state({}) == "failed"
    assert month_state({"fetch": {"result": "fetched"}, "verdict": {}}) == "checked"


def test_only_october_is_said_to_have_run_on_aws() -> None:
    page = json.loads((OUT / "monitor.json").read_text("utf-8"))
    first = json.loads(Path("results/monthly/first_run.json").read_text("utf-8"))
    assert [m["month"] for m in page["months"] if m["aws"]] == ["October 2026"]
    assert first["month"] == "2026-10"


def test_the_live_site_was_checked_and_had_no_problems() -> None:
    """web/live.mjs writes this after a release."""
    live = json.loads(Path("results/web/live.json").read_text("utf-8"))
    fixes = json.loads(Path("results/web/fixes.json").read_text("utf-8"))
    assert live["problems"] == []
    assert live["page_views"] == 2 * live["pages"] and live["pages"] > len(fixes)
    assert live["rounds_played"] == 10


def test_the_impact_page_matches_the_analytics_tables() -> None:
    page = json.loads((OUT / "impact.json").read_text("utf-8"))
    found = {(m["month"], tuple(r["off"])): r for m in page["whatIf"] for r in m["rows"]}
    assert len(found) == 197
    assert found["2026-09", ()]["reported"] == 124_262_883_43
    assert found["2026-09", ("source_hv0005",)]["reported"] == 107_104_993_77
    assert found["2025-02", ("congestion_075",)]["reported"] == 47_569_275_00
    assert found["2023-01", ("surcharge_100",)]["reported"] == 127_399_75
    for r in found.values():
        assert r["reported"] + r["missing"] == r["correct"], r["off"]
    # The bridge ends at the same correct total as the switches, and its steps add up to it.
    for month, name in zip(page["bridge"]["months"], ("2023-01", "2026-09"), strict=True):
        start, *steps, end = month["steps"]
        assert start["cents"] + sum(s["cents"] for s in steps) == end["cents"]
        assert end["cents"] == found[name, ()]["correct"]
    kpis = json.loads(Path("results/analytics/kpis.json").read_text("utf-8"))
    assert page["ranking"]["rows"][-1]["cents"] == round(100 * kpis["gap"]["charges"])
    assert len(page["kpis"]) <= 3


def test_the_impact_page_gives_one_amount_for_what_todays_query_leaves_out() -> None:
    page = json.loads((OUT / "impact.json").read_text("utf-8"))
    names = {m["name"]: m["id"] for m in page["months"]}
    left = {m["month"]: r["missing"] for m in page["whatIf"] for r in m["rows"] if r["off"] == []}
    said = 0
    for month in page["bridge"]["months"]:
        right = left[names[month["name"]]]
        for step in month["steps"]:
            if re.search("today.s query", step["name"], re.IGNORECASE):
                assert step["cents"] == right, (month["name"], step["name"])
        if month["note"]:
            [amount] = re.findall(r"Today’s query leaves out \$([\d,.]*\d)", month["note"]["text"])
            assert round(100 * float(amount.replace(",", ""))) == right, month["name"]
            said += 1
        # Wherever the two amounts differ, the page has to explain it.
        [both] = [s["cents"] for s in month["steps"] if s["name"] == "Left out by both queries"]
        assert (both != right) == (month["note"] is not None), month["name"]
    assert said == 1
