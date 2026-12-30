"""Write README.md, docs/limits.md and the chart from the results files.

The two `.template.md` files hold the words. Every measured number in them is a {name} filled in
here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fixreferee import arrivals

TEMPLATE = Path("docs/README.template.md")
LIMITS = Path("docs/limits.template.md")
AWS = Path("docs/aws.template.md")
PLATFORM = Path("docs/platform.template.md")
PAGES = {
    TEMPLATE: Path("README.md"),
    LIMITS: Path("docs/limits.md"),
    AWS: Path("docs/aws.md"),
    PLATFORM: Path("docs/adr/0003-data-platform.md"),
}
CHART = "docs/img/results-{}.svg"
NAMES = {
    "dbt tests": "dbt tests",
    "dbt tests + total test": "dbt + “accepted totals must add up”",
    "dbt tests + genuine test": "dbt + “genuine trips must be valid”",
    "FixReferee": "FixReferee",
}
PANELS = {
    "false_approvals": "Bad fixes approved",
    "false_rejections": "Good fixes rejected",
    "sent_to_a_person": "Sent to a person",
}
THEMES = {
    "light": {"bg": "#ffffff", "ink": "#191919", "soft": "#666666", "axis": "#d9d9d9",
              "other": "#9a9a9a", "ours": "#257de0"},
    "dark": {"bg": "#191919", "ink": "#efefef", "soft": "#9c9c9c", "axis": "#3a3a3a",
             "other": "#7d7d7d", "ours": "#338ced"},
}  # fmt: skip


def load(path: str) -> Any:
    return json.loads(Path(path).read_text("utf-8"))


def chart(systems: dict[str, Any], theme: dict[str, str]) -> str:
    """Three panels on one 0 to 100% scale. Gray for dbt, blue for FixReferee."""
    left, width, gap, top, step, bar = 262, 130, 78, 92, 34, 16
    total = left + 3 * width + 2 * gap + 62
    height = top + 4 * step + 6
    fixes = systems["FixReferee"]["sent_to_a_person"]["of"]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {height}" role="img" '
        'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif" '
        'font-size="13">',
        "<title>FixReferee approves none of the bad fixes, but sends most fixes to a person"
        "</title>",
        f'<rect width="{total}" height="{height}" fill="{theme["bg"]}"/>',
        f'<text x="16" y="26" font-size="16" font-weight="600" fill="{theme["ink"]}">'
        "FixReferee approves no bad fix, but sends most fixes to a person</text>",
        f'<text x="16" y="47" fill="{theme["soft"]}">{fixes} AI-written fixes for C01 to C08, '
        "the changes it was built on. Version 2 labels.</text>",
    ]
    for p, (key, title) in enumerate(PANELS.items()):
        x = left + p * (width + gap)
        out.append(
            f'<text x="{x}" y="{top - 12}" font-weight="600" fill="{theme["ink"]}">{title}</text>'
        )
        out.append(
            f'<line x1="{x}" x2="{x}" y1="{top - 2}" y2="{top + 4 * step - 6}" '
            f'stroke="{theme["axis"]}"/>'
        )
        for i, name in enumerate(NAMES):
            v = systems[name][key]
            y, long = top + i * step + 6, width * v["count"] / v["of"]
            color = theme["ours" if name == "FixReferee" else "other"]
            if long:
                out.append(
                    f'<path d="M{x} {y}h{long - 4:.1f}a4 4 0 0 1 4 4v{bar - 8}a4 4 0 0 1 -4 4'
                    f'H{x}z" fill="{color}"/>'
                )
            out.append(
                f'<text x="{x + long + 7:.1f}" y="{y + 12.5}" fill="{theme["ink"]}">'
                f"{v['count']} of {v['of']}</text>"
            )
    for i, (name, shown) in enumerate(NAMES.items()):
        weight = "600" if name == "FixReferee" else "400"
        out.append(
            f'<text x="{left - 14}" y="{top + i * step + 18.5}" text-anchor="end" '
            f'font-weight="{weight}" fill="{theme["ink"]}">{shown}</text>'
        )
    return "\n".join([*out, "</svg>"]) + "\n"


def of(v: dict[str, Any]) -> str:
    return f"{v['count']} of {v['of']}"


def aws_values() -> dict[str, str]:
    cost = load("results/cost/aws_monthly.json")
    back = load("results/monthly/backtest.json")
    run = load("results/monthly/rehearsal.json")
    verdict = next(r for r in run["records"] if r["kind"] == "verdict")
    first, live = load("results/monthly/first_run.json"), load("results/monthly/live.json")
    past, spent = load("results/monthly/history.json"), load("results/cost/aws_so_far.json")
    october, judged = first["athena"]["answer"], first["steps"]["judge"]
    if not (
        first["file_matches_mine"]
        and first["verdict_matches_rehearsal"]
        and first["athena"]["matches"]
        and live["athena"]["matches_this_computer"]
        and all(m["used"] for m in past["months"])
    ):
        raise SystemExit("The AWS results no longer match the words in docs/aws.md")
    mem, resumed = load("results/monthly/memory.json"), load("results/monthly/resume.json")["tests"]
    largest = mem["months"][0]
    if not all(m["same_verdict_as_before"] for m in mem["months"]) or not all(
        not t["verdict_saved_after_first_run"]
        and "yellow_tripdata_2026-10.parquet" not in t["asked_tlc_for_in_second_run"]
        for t in resumed
    ):
        raise SystemExit("The bug fix results no longer match the words in docs/aws.md")
    again = load("results/monthly/rerun.json")
    if not again["same_verdict_as_first_run"]:
        raise SystemExit("The rerun no longer matches the words in docs/aws.md")
    used = again["record"]["memory"]
    compared = [m["approved_answers"] for m in past["months"] if "approved_answers" in m]
    sent = [m["month"] for m in past["months"] if m["verdict"] == "NEEDS_HUMAN"]
    now = load("results/monthly/schedule.json")
    if now["state"] != "ENABLED" or now["expression"] != "cron(0 10 ? * MON *)":
        raise SystemExit("The schedule in AWS has changed. Reword docs/aws.md")
    quiet = re.search(r"QUIET = timedelta\(days=(\d+)\)", Path("infra/image/watch.py").read_text())
    if quiet is None:
        raise SystemExit("docs/aws.md needs the number of quiet days from infra/image/watch.py")
    dates = load("results/monthly/arrivals.json")
    old, new = dates["monthly_on_the_15th"], dates["every_monday"]
    caught = load("results/monthly/catch_up.json")["tests"]
    why = (verdict["reject"] + verdict["human"])[0]
    if any(h["why"] != why["why"] for m in past["months"] for h in m["human"]):
        raise SystemExit("A month needs a person for another reason than docs/aws.md gives")
    names = {
        "s3": "S3",
        "athena": "Athena",
        "ecr": "ECR",
        "lambda": "Lambda",
        "steps": "Step Functions",
        "logs": "CloudWatch Logs",
        "dynamodb": "DynamoDB",
        "glue": "Glue",
    }

    def usd(x: float) -> str:
        return f"${x:.2f}" if x >= 0.005 else "under $0.01"

    parts = {f"aws_{k}": usd(cost["usual_usd"][v]) for k, v in names.items()}
    parts |= {f"aws_{k}_worst": usd(cost["worst_usd"][v]) for k, v in names.items()}
    titles = {c["id"]: c["title"] for c in load("results/phase0/real_changes.json")}
    missed = [titles[c["id"]] for c in back["changes"] if not c["found"]]
    return parts | {
        "aws_total": usd(cost["usual_total_usd"]),
        "aws_total_worst": usd(cost["worst_total_usd"]),
        "aws_runs": str(cost["assumes"]["runs"]),
        "aws_short_runs": str(cost["assumes"]["short_runs"]),
        "aws_queries": str(cost["assumes"]["athena_queries"]),
        "aws_months": str(cost["assumes"]["months_kept"]),
        "aws_history": str(cost["assumes"]["history_gb"]),
        "aws_runs_worst": str(cost["worst_assumes"]["runs"]),
        "aws_queries_worst": str(cost["worst_assumes"]["athena_queries"]),
        "bt_months": str(back["months"]),
        "bt_found": str(back["known_changes_found"]),
        "bt_known": str(back["known_changes"]),
        "bt_quiet": str(back["months_with_nothing_listed"]),
        "bt_missed": " and ".join(f"\u201c{m}\u201d" for m in missed),
        "live_site": live["site"],
        "live_schedule": "It runs by itself every Monday",
        "late_files": str(len(dates["days_from_month_end_to_tlc_date"])),
        "late_until": dates["until"],
        "late_new_never": str(len(new["never_loaded"])),
        "late_too_soon": str(arrivals.TOO_SOON_DAYS),
        "late_after": str(arrivals.LATE_AFTER_DAYS),
        "late_never": str(len(old["never_loaded"])),
        "late_old_median": f"{old['median_days_waiting']:.0f}",
        "late_new_median": f"{new['median_days_waiting']:.0f}",
        "late_new_most": str(new["most_days_waiting"]),
        "late_new_requests": str(new["requests_for_files"]),
        "late_old_requests": str(old["requests_for_files"]),
        "late_tests": str(len(caught)),
        "quiet_days": quiet[1],
        "late_extra_cost": usd(cost["of_which_weekly_and_watching_usd"]),
        "live_trend": "\n".join(
            f"| {m} | {n:,} | {bad:,} | ${usd:,.2f} |"
            for m, (n, bad, usd) in live["athena"]["months"].items()
        ),
        "run_date": first["started"][:10],
        "run_seconds": str(round(sum(s["billed_seconds"] for s in first["steps"].values()))),
        "run_trips": f"{first['records']['verdict']['trips']:,}",
        "run_total": f"${october['total_usd']:,.2f}",
        "run_memory": f"{judged['most_memory_used_mb']:,}",
        "run_memory_limit": f"{judged['memory_mb']:,}",
        "again_date": again["record"]["recorded_at"][:10],
        "again_used": f"{used['most_used_mb']:,}",
        "again_left": f"{used['least_available_mb']:,}",
        "again_reported": f"{again['lambda_reports']['most_memory_used_mb']:,}",
        "mem_old": f"{int(mem['old_limit'][:-2]):,} MB",
        "mem_new": f"{int(mem['new_limit'][:-2]):,} MB",
        "mem_month": largest["month"],
        "mem_trips": f"{largest['trips']:,}",
        "mem_before": f"{largest['most_memory_used_before_mb']:,}",
        "mem_after": f"{largest['most_memory_used_mb']:,}",
        "mem_months": str(len(mem["months"])),
        "mem_free": f"{min(m['free_share'] for m in mem['months']):.0%}",
        "resume_tests": {2: "two"}[len(resumed)],
        "past_months": str(len(past["months"])),
        "past_approved": str(sum(m["verdict"] == "APPROVE" for m in past["months"])),
        "past_human": " and ".join(sent) if len(sent) < 3 else ", ".join(sent),
        "past_compared": f"{sum(c['trips_compared'] for c in compared):,}",
        "past_different": str(sum(c["different"] for c in compared)),
        "launch_cost": f"${spent['launch_total_usd']:.2f}",
        "rh_file": run["file"],
        "rh_seconds": str(round(sum(s["seconds"] for s in run["steps"].values()))),
        "rh_memory": f"{run['peak_memory_mb']:,}",
        "rh_limit": f"{run['limits']['memory_mb']:,}",
        "rh_changes": str(run["steps"]["detect"]["answer"]["count"]),
        "rh_verdict": verdict["verdict"].replace("_", " "),
        "rh_why": why["why"][0].lower() + why["why"][1:],
        "rh_trips": f"{why['trips']:,}",
    }


def values() -> dict[str, str]:
    story, summary = load("results/story/c01.json"), load("results/referee/summary.json")
    later = load("results/referee/summary_after_scoring.json")
    wrong, dbt = story["wrongly_rejected"], story["dbt"]
    if (dbt["ordinary"], dbt["with_total_test"], dbt["with_genuine_test"]) != (
        "APPROVE",
        "REJECT",
        "APPROVE",
    ) or story["fixreferee"]["verdict"] != "REJECT":
        raise SystemExit("The verdicts no longer match the README's words")
    tuning = summary["version_2"]["tuning"]["systems"]["FixReferee"]
    v1 = summary["version_1"]["tuning"]["systems"]["FixReferee"]
    held = summary["version_2"]["held_out"]["systems"]
    after = later["version_2"]["held_out"]["systems"]["FixReferee"]
    good = [
        g["good"]["FixReferee"]
        for g in summary["version_2"]["tuning"]["by_group"].values()
        if "good" in g
    ]
    good_approved, good_asked = (sum(g.get(v, 0) for g in good) for v in ("APPROVE", "NEEDS_HUMAN"))
    all_good, bad = tuning["false_rejections"]["of"], tuning["false_approvals"]
    dbt_missed = summary["version_2"]["tuning"]["systems"]["dbt tests"]["false_approvals"]
    if (
        good_approved + good_asked != all_good
        or bad["count"]
        or dbt_missed["count"] != dbt_missed["of"]
        or len(later["moved_to_unknown"]) != held["FixReferee"]["false_approvals"]["of"]
    ):
        raise SystemExit("The results no longer match the words at the top of the README")
    late = {x["check"]: x["trips"] for x in story["fixreferee"]["reject"]}
    still = sum(x["trips"] for x in story["fixreferee"]["reject"] if "still fail" in x["why"])
    return {
        "said": story["said"],
        "query_line": story["query_line"],
        "trips": f"{wrong['trips']:,}",
        "millions_of_trips": f"{wrong['trips'] / 1e6:.1f} million",
        "money": f"${wrong['net_total_usd'] / 1e6:.1f} million",
        "exact_money": f"${wrong['net_total_usd']:,.2f}",
        "dbt_tests": str(dbt["tests_run"] - 2),
        "still_failing": f"{still:,}",
        "wrong_totals": f"{late['accepts_wrong_total']:,}",
        "built_on": str(tuning["sent_to_a_person"]["of"]),
        "bad_fixes": str(bad["of"]),
        "good_fixes": str(all_good),
        "unsettled_fixes": str(sum(tuning["unknown_fixes"].values())),
        "good_approved": str(good_approved),
        "good_asked": str(good_asked),
        "built_on_human": of(tuning["sent_to_a_person"]),
        "built_on_human_share": f"{tuning['sent_to_a_person']['rate']:.0%}",
        "total_test_misses": of(
            summary["version_2"]["tuning"]["systems"]["dbt tests + total test"]["false_approvals"]
        ),
        "groups_upper": f"{tuning['groups_with_a_false_approval']['ci95'][1]:.0%}",
        "bad_groups": str(tuning["groups_with_a_false_approval"]["of"]),
        "v1_false_approvals": of(v1["false_approvals"]),
        "v1_false_rejections": of(v1["false_rejections"]),
        "held_fixes": str(held["FixReferee"]["sent_to_a_person"]["of"]),
        "held_false_approvals": of(held["FixReferee"]["false_approvals"]),
        "held_dbt": of(held["dbt tests"]["false_approvals"]),
        "held_false_rejections": of(held["FixReferee"]["false_rejections"]),
        "held_human": of(held["FixReferee"]["sent_to_a_person"]),
        "after_bad": str(after["false_approvals"]["of"]),
        "challenged": str(len(later["moved_to_unknown"])),
        "comment": Path("results/action/c01/comment.md").read_text("utf-8").split("\n", 1)[1],
    }


def bypass_values() -> dict[str, str]:
    """The known tricks, the damage tests, and the scored fixes judged again with the new checks."""
    trick = load("results/referee/bypass.json")
    alone = {k: v["referee_alone"]["verdict"] for k, v in trick.items() if isinstance(v, dict)}
    now = {k: v["with_new_checks"]["verdict"] for k, v in trick.items() if isinstance(v, dict)}
    fixes = load("results/referee/row_check.json")["fixes"]
    changed = {k: v for k, v in fixes.items() if not v["same_verdict"]}
    damage = load("results/referee/damage.json")["changes"].values()
    verdicts = [d["verdicts"] for d in damage]
    if (
        alone.pop("wrong_tax") != "REJECT"
        or set(alone.values()) != {"APPROVE"}
        or now.pop("right_total_wrong_charge") != "APPROVE"
        or set(now.values()) != {"REJECT"}
        or any(not f["trips_seen"] or f["trips_seen"] != f["trips_in_files"]
               or any(x["check"] == "rows_match" for x in f["found"]) for f in fixes.values())
        or any((v["frozen_verdict"], v["verdict"]) != ("NEEDS_HUMAN", "REJECT")
               or v["found"][0]["check"] != "wrong_or_blank"
               or not v["found"][0]["why"].startswith("trip_minutes_clean")
               for v in changed.values())
        or any(d["errors"] for d in damage)
    ):  # fmt: skip
        raise SystemExit("The new checks no longer match the words in docs/limits.md")
    rows = [
        f"| {k[:3]}, {k[4:].split('_')[1]} | NEEDS HUMAN | REJECT | {v['found'][0]['trips']:,} |"
        for k, v in changed.items()
    ]
    return {
        "bypass_change": trick["change"],
        "bypass_tax": f"${trick['tax_usd']}",
        "bypass_scored": str(len(fixes)),
        "damage_columns": str(load("results/referee/damage.json")["changes"]["C02"]["columns"]),
        "damage_cases": str(sum(d["cases"] for d in damage)),
        "damage_reject": str(sum(v.get("REJECT", 0) for v in verdicts)),
        "damage_human": str(sum(v.get("NEEDS_HUMAN", 0) for v in verdicts)),
        "damage_approved": str(sum(v.get("APPROVE", 0) for v in verdicts)),
        "changed_rows": "\n".join(rows),
        "unchanged": str(len(fixes) - len(changed)),
    }


def platform_values() -> dict[str, str]:
    months = load("results/platform/yellow.json")["months"]
    beside = load("results/platform/beside.json")["months"]
    repeat = load("results/platform/repeat.json")["months"]
    form = load("results/platform/formats.json")
    ways, ice = form["layouts"], form["iceberg"]
    plain = ways["one file a month"]
    one_day = "one day's invalid trips"
    if any(m["different_answer"] for m in beside) or not all(m["same_rows"] for m in repeat):
        raise SystemExit("The platform's results no longer match docs/platform.template.md")
    day_gap = plain["milliseconds"][one_day] - ways["one file a day"]["milliseconds"][one_day]
    if day_gap <= 0:
        raise SystemExit("A file a day is no longer faster for one day")
    return {
        "pl_months": str(len(months)),
        "pl_trips": f"{sum(m['in'] for m in months):,}",
        "pl_aside": f"{sum(m['set_aside'] for m in months):,}",
        "pl_beside": str(len(beside)),
        "pl_repeat": str(len(repeat)),
        "pl_slowest": f"{max(m['seconds'] for m in months):.0f}",
        "fm_months": str(len(form["months"])),
        "fm_formats": "\n".join(
            f"| {q[0].upper()}{q[1:]} | {ms} | {ice['milliseconds'][q]} |"
            for q, ms in plain["milliseconds"].items()
        ),
        "fm_pq_mb": f"{plain['mb']:.0f}",
        "fm_ice_mb": f"{ice['mb']:.0f}",
        "fm_ice_after": f"{ice['after_replacing']['mb']:.0f}",
        "fm_ice_other": str(ice["bookkeeping_files"]),
        "fm_questions": " | ".join(q[0].upper() + q[1:] for q in plain["milliseconds"]),
        "fm_layouts": "\n".join(
            f"| {name[0].upper()}{name[1:]} | {w['files']} | {w['mb']:.0f} | "
            + " | ".join(str(ms) for ms in w["milliseconds"].values()) + " |"
            for name, w in ways.items()
        ),
        "fm_day_change": f"{day_gap} milliseconds faster",
        "pl_same": f"{sum(m['look_the_same'] for m in months):,}",
    }  # fmt: skip


def build() -> dict[Path, str]:
    pages = {out: source.read_text("utf-8") for source, out in PAGES.items()}
    for name, value in (values() | aws_values() | bypass_values() | platform_values()).items():
        if not any("{" + name + "}" in text for text in pages.values()):
            raise SystemExit(f"{{{name}}} is not used")
        pages = {out: text.replace("{" + name + "}", value) for out, text in pages.items()}
    systems = load("results/referee/summary.json")["version_2"]["tuning"]["systems"]
    return pages | {
        Path(CHART.format(mode)): chart(systems, theme) for mode, theme in THEMES.items()
    }


def main() -> None:
    for path, text in build().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8", newline="\n")
        print(path)


if __name__ == "__main__":
    main()
