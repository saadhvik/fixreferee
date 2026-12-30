"""Try the monthly steps on real files already on this computer. Contacts neither AWS nor TLC.

`backtest` compares every yellow file with the one before it and asks which known changes the
detector lists. The thresholds were not tuned on this, but the changes were already known when the
detector was written, so it is a check, not a test. `rehearse` runs detect and judge in the real
container with Lambda's limits. `history` runs the same query over the earlier 2026 months, so
Athena can show a trend, and leaves out any month the query does not get right.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.arrivals import LATE_AFTER_DAYS, missing, month_ended
from fixreferee.monthly import MEMORY, clean, detect, run_query

RAW = Path("data/raw")
OUT = Path("results/monthly")
IMAGE = "fixreferee-monthly"
MEMORY_MB, CPUS = 3008, 1.7  # Lambda gives about 1.7 processors at this memory size.
# What must be listed, in the month the change began, to count as found.
WANTED = {
    "C01": "improvement_surcharge = 1",
    "C03": "RatecodeID: DOUBLE to BIGINT",
    "C04": "airport_fee to Airport_fee",
    "C05": "airport_fee is 1.75, among trips that pay it",
    "C06": "vendor 7",
    "C07": "cbd_congestion_fee",
    "C09": "airport_fee is 2.00, among trips that pay it",
    "C10": "request_source",
    "C11": "ratecodeid = 99",
    "C12": "request_source = HV0005",
}

QUERY = Path("results/reference/sql/C12.sql")
REFEREE = Path("referee/judge.py")
CLEAN_DIR = Path("data/clean")
# request_source began in this file. The query names that column, so an earlier month is read
# together with this file, which leaves the column empty for the earlier trips.
FIRST_WITH_SOURCE = "2026-06"
# The approved answers for each month. January 2026 was in no test case, so it has none.
APPROVED = {"2026-02": "C09", "2026-03": "C09", "2026-04": "C09", "2026-05": "C10",
            "2026-06": "C10", "2026-07": "C12", "2026-08": "C12", "2026-09": "C12"}  # fmt: skip


def save(name: str, body: dict[str, Any]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(body, indent=1) + "\n", "utf-8", newline="\n")


def backtest() -> None:
    files = sorted(RAW.glob("yellow_tripdata_*.parquet"))
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(detect, files, files[1:]))
    months = {f.stem[-7:]: r for f, r in zip(files[1:], found, strict=True)}
    known = {c["id"]: c for c in json.loads(Path("results/phase0/real_changes.json").read_text())}
    changes = []
    for id_, want in WANTED.items():
        month = known[id_]["month"]
        seen = [f"vendor {x['vendor']}" if want == "vendor 7" and "vendor" in x else x["what"]
                for x in months[month]]  # fmt: skip
        changes.append({"id": id_, "month": month, "looked_for": want, "found": want in seen})
    save("backtest.json", {
        "months": len(months),
        "months_with_nothing_listed": sum(not r for r in months.values()),
        "known_changes": len(changes),
        "known_changes_found": sum(c["found"] for c in changes),
        "changes": changes,
        "listed": {m: r for m, r in months.items() if r},
    })  # fmt: skip


def in_container(file: str, memory: str, query: str = "C12") -> dict[str, Any]:
    """Run detect and judge on one real file in the real container, with Lambda's limits."""
    here = Path.cwd().as_posix()
    volume = "fixreferee-rehearsal"
    command = ["docker", "run", "--rm", "--network", "none", "--read-only",
               "--memory", f"{MEMORY_MB}m", "--memory-swap", f"{MEMORY_MB}m", "--cpus", str(CPUS),
               "--volume", f"{volume}:/tmp",
               "--mount", f"type=bind,source={here}/data/raw,target=/bucket/raw,readonly",
               "--mount", f"type=bind,source={here}/infra/image/rehearse.py,"
                          "target=/var/task/rehearse.py,readonly",
               "--mount", f"type=bind,source={here}/results/reference/sql/{query}.sql,"
                          "target=/opt/fixreferee/query.sql,readonly",
               "--env", "BUCKET=x", "--env", "TABLE=x", "--env", "AWS_DEFAULT_REGION=us-east-1",
               "--env", f"QUERY_MEMORY={memory}", "--env", "FIRST_MONTH=2026-10",
               "--entrypoint", "python", IMAGE, "/var/task/rehearse.py", file]  # fmt: skip
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=600)  # noqa: S603
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
    return dict(json.loads(done.stdout))


def verdict_of(ran: dict[str, Any]) -> dict[str, Any]:
    found = next(r for r in ran["records"] if r["kind"] == "verdict")
    return {k: found[k] for k in ("verdict", "reject", "human", "trips")}


def rehearse() -> None:
    newest = max(RAW.glob("yellow_tripdata_*.parquet")).name
    ran = in_container(newest, MEMORY)
    size = subprocess.run(  # noqa: S603
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"],  # noqa: S607
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    limits = {"memory_mb": MEMORY_MB, "cpus": CPUS, "image_bytes": int(size.stdout)}
    save("rehearsal.json", {"limits": limits, **ran})


OLD_MEMORY = "2000MB"
# The month with the most trips, and the month whose three files together have the most.
HEAVIEST = {"2025-05": "most trips", "2025-12": "most trips in the three files read together"}


def memory() -> None:
    """Does a lower memory limit leave room to spare, and does every verdict stay the same?

    Files from before June 2026 have no request_source column, so those months use the query
    approved for them, C09. It differs only in not naming that column.
    """

    months = [*HEAVIEST, *(f"2026-{m:02d}" for m in range(1, 11))]
    out = []
    for month in months:
        file = f"yellow_tripdata_{month}.parquet"
        query = "C09" if month < FIRST_WITH_SOURCE else "C12"
        old = in_container(file, OLD_MEMORY, query)
        now = in_container(file, MEMORY, query)
        used = now["peak_memory_mb"]
        out.append({
            "month": month,
            "why": HEAVIEST.get(month, "2026"),
            "query": query,
            **verdict_of(now),
            "same_verdict_as_before": verdict_of(now) == verdict_of(old),
            "most_memory_used_mb": used,
            "free_share": round(1 - used / MEMORY_MB, 3),
            "most_memory_used_before_mb": old["peak_memory_mb"],
            "most_disk_used_mb": now["peak_disk_mb"],
            "seconds": now["steps"]["judge"]["seconds"],
        })  # fmt: skip
        print(out[-1], flush=True)
    save("memory.json", {
        "memory_mb": MEMORY_MB, "old_limit": OLD_MEMORY, "new_limit": MEMORY, "months": out,
    })  # fmt: skip


def one_month(month: str) -> dict[str, Any]:
    """One month: the query's answer, the referee's verdict and the match with approved answers."""
    names = sorted(p.name for p in RAW.glob("yellow_tripdata_*.parquet"))
    new = f"yellow_tripdata_{month}.parquet"
    at = names.index(new)
    window = set(names[at - 2 : at + 1])
    if month < FIRST_WITH_SOURCE:
        window.add(f"yellow_tripdata_{FIRST_WITH_SOURCE}.parquet")
    out = CLEAN_DIR / f"{month}.parquet"
    if not out.exists():  # Kept once made, so its checksum stays that of the uploaded file.
        work = Path(tempfile.mkdtemp(dir=CLEAN_DIR))
        try:
            (work / "data").mkdir()
            for n in window:
                os.link(RAW / n, work / "data" / n)
            run_query(QUERY.read_text("utf-8"), work / "data", work)
            clean(work / "fix.parquet", new, out)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    # The referee runs in the container: its file names do not match on Windows.
    # `memory` has already done that for every month here.
    checked = json.loads((OUT / "memory.json").read_text("utf-8"))["months"]
    result = next(m for m in checked if m["month"] == month and m["why"] == "2026")
    con = duckdb.connect()

    def one(sql: str) -> list[Any]:
        row = con.execute(sql).fetchone()
        assert row is not None  # noqa: S101
        return list(row)

    mine = f"read_parquet('{out.as_posix()}')"
    invalid, money, genuine = one(
        "select count(*) filter (not is_valid), "  # noqa: S608
        "round(coalesce(sum(total_amount) filter (not is_valid), 0), 2), count(*) filter (not "
        f"is_valid and abs(total_amount - fare_parts_clean) < 0.005) from {mine}"
    )
    trips = one(f"select count(*) from {mine}")[0]  # noqa: S608
    source = one(f"select count(*) from read_parquet('{(RAW / new).as_posix()}')")[0]  # noqa: S608
    body = {"trips": trips, "trips_in_tlc_file": source, "marked_invalid": invalid,
            "net_total_marked_invalid": money, "marked_invalid_but_total_adds_up": genuine,
            **{k: result[k] for k in ("verdict", "reject", "human")},
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}  # fmt: skip
    if case := APPROVED.get(month):
        theirs = f"read_parquet('data/reference/{case}.parquet')"
        paired, differ = one(
            "select count(*), count(*) filter (not left_out and (m.is_valid is distinct from "  # noqa: S608
            "r.is_valid or coalesce(abs(m.fare_parts_clean - r.fare_parts_clean) >= 0.005, "
            "(m.fare_parts_clean is null) <> (r.fare_parts_clean is null)))) "
            f"from {mine} m join {theirs} r on m.file_row_number = r.source_row "
            f"where r.source_file like '%{new}'"
        )
        body["approved_answers"] = {"case": case, "trips_compared": paired, "different": differ}
    why = []
    if trips != source:
        why.append("it does not return every trip in TLC's file")
    if result["reject"]:
        why.append("the referee rejects it: " + "; ".join(r["why"] for r in result["reject"]))
    if any(r["check"] == "referee_error" for r in result["human"]):
        why.append("the referee could not finish")
    if case and (body["approved_answers"]["different"] or paired != trips):
        why.append(f"it differs from the approved {case} answers")
    return {"month": month, "used": not why, "why_left_out": why, **body}


def history() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    months = [f"2026-{m:02d}" for m in range(1, 10)]
    # One at a time, each in a fresh process, because a month can need 2 GB of memory.
    with ProcessPoolExecutor(1, max_tasks_per_child=1) as pool:
        found = list(pool.map(one_month, months))
    save("history.json", {
        "query": QUERY.as_posix(),
        "query_sha256": hashlib.sha256(QUERY.read_bytes()).hexdigest(),
        "referee_sha256": hashlib.sha256(REFEREE.read_bytes()).hexdigest(),
        "months": found,
    })  # fmt: skip


# Two real ways for the judge step to fail. Neither touches the data.
FAILURES = {
    "DuckDB runs out of memory": {"query_memory": "1200MB", "memory_mb": MEMORY_MB},
    "The step is killed for using too much memory": {"query_memory": MEMORY, "memory_mb": 900},
}


def one_step(
    volume: str, step: str, event: dict[str, Any], limits: dict[str, Any], scene: dict[str, Any]
) -> Any:
    here, memory = Path.cwd().as_posix(), f"{limits['memory_mb']}m"
    done = subprocess.run(  # noqa: S603
        ["docker", "run", "--rm", "--network", "none",  # noqa: S607
         "--memory", memory, "--memory-swap", memory, "--cpus", str(CPUS),
         "--volume", f"{volume}:/saved",
         "--mount", f"type=bind,source={here}/data/raw,target=/raw,readonly",
         "--mount", f"type=bind,source={here}/infra/image/one_step.py,"
                    "target=/var/task/one_step.py,readonly",
         "--env", "BUCKET=x", "--env", "TABLE=x", "--env", "AWS_DEFAULT_REGION=us-east-1",
         "--env", f"QUERY_MEMORY={limits['query_memory']}",
         "--env", f"FIRST_MONTH={scene.get('first_month', '2026-10')}",
         "--env", f"SCENE={json.dumps(scene)}",
         "--entrypoint", "python", IMAGE, "/var/task/one_step.py", step, json.dumps(event)],
        capture_output=True, text=True, timeout=600,
    )  # fmt: skip
    if done.returncode:
        last = done.stderr.strip().splitlines() or ["killed, with no message"]
        said = next((x for x in last if x.startswith("RuntimeError")), last[-1])
        raise RuntimeError(f"exit {done.returncode}: {said[:200]}")
    return json.loads(done.stdout)


def walk(
    states: dict[str, Any],
    volume: str,
    judge_limits: dict[str, Any],
    scene: dict[str, Any] | None = None,
) -> list[str]:
    """Follow the real Step Functions definition. Only the kinds of state it uses are handled."""
    name, path = states["StartAt"], list[str]()
    data: dict[str, Any] = {}
    normal = {"query_memory": MEMORY, "memory_mb": MEMORY_MB}
    while True:
        state = states["States"][name]
        path.append(name)
        if state["Type"] in ("Succeed", "Fail"):
            return path
        if state["Type"] == "Choice":
            hit = [c["Next"] for c in state["Choices"]
                   if data.get(c["Variable"].removeprefix("$.")) == c["StringEquals"]]  # fmt: skip
            name = hit[0] if hit else state["Default"]
            continue
        if state["Type"] == "Wait":  # No need to wait: nothing real is asked.
            name = state["Next"]
            continue
        if "lambda" in state["Resource"]:
            step = state["Resource"].split("fixreferee-")[-1]
            try:
                limits = judge_limits if step == "judge" else normal
                answer = one_step(volume, step, data, limits, scene or {})
            except RuntimeError as e:
                path[-1] += f" failed ({e})"
                data, name = {**data, "error": str(e)}, state["Catch"][0]["Next"]
                continue
        else:
            answer = {"sent": True}  # The email.
        where = state.get("ResultPath", "$").removeprefix("$").removeprefix(".")
        data = {**data, where: answer} if where else answer
        if state.get("End"):
            return path
        name = state["Next"]


def resume(definition: str) -> None:
    """Make the judge step fail, then run the job again: it must finish that month first."""
    states = steps_of(Path(definition))
    normal = {"query_memory": MEMORY, "memory_mb": MEMORY_MB}
    out = []
    for why, limits in FAILURES.items():
        volume = "fixreferee-resume"
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
        first = walk(states, volume, limits)
        shown = saved_files(volume)
        second = walk(states, volume, normal)
        after = saved_files(volume)
        third = walk(states, volume, normal)
        out.append({
            "failure": why,
            "first_run": first,
            "verdict_saved_after_first_run": "2026-10-verdict" in shown["records"],
            "asked_tlc_for_in_first_run": shown["asked"],
            "second_run": second,
            "asked_tlc_for_in_second_run": after["asked"][len(shown["asked"]) :],
            "verdict": after["verdict"],
            "third_run": third,
        })  # fmt: skip
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
    save("resume.json", {"month": "2026-10", "tests": out})


def steps_of(path: Path) -> dict[str, Any]:
    """The Step Functions definition out of a Terraform plan saved as JSON."""
    planned = json.loads(path.read_text("utf-8"))["planned_values"]["root_module"]["resources"]
    text = next(r["values"]["definition"] for r in planned if "sfn_state_machine" in r["type"])
    return dict(json.loads(text))


# What the stand-in for TLC does in each run. "have" is what the job holds at the start.
BEHIND = {"have": ["2026-06", "2026-07"], "first_month": "2026-08"}
NEW = {"have": ["2026-09"], "not_listed": ["2026-10"]}
SCENES: dict[str, list[dict[str, Any]]] = {
    "Killed after saving the file, before its record, with an old refusal on record": [
        {**NEW, "today": "2026-11-16", "refuse": ["2026-10"]},
        {**NEW, "today": "2026-11-23", "die_before": "fetched"},
        {**NEW, "today": "2026-11-30"},
        {**NEW, "today": "2026-12-07"},
    ],
    "Three months missing, and TLC refuses the second": [
        {**BEHIND, "today": "2026-12-28", "refuse": ["2026-09"]},
        {**BEHIND, "today": "2027-01-04"},
        {**BEHIND, "today": "2027-01-11"},
    ],
    "TLC has replaced a file the job holds": [
        {"have": ["2026-09"], "today": "2026-10-12", "replaced": ["2026-09"]},
    ],
    "TLC refuses the question about an old file": [
        {"have": ["2026-09"], "today": "2026-12-07", "refuse": ["2026-09"]},
    ],
    "The next file is more than 60 days late": [
        {"have": ["2026-09"], "today": "2027-01-04", "refuse": ["2026-10"]},
    ],
}


def catch_up(plan: str) -> None:
    """Is a late month loaded in order, one file at a time, and does the first refusal stop it?"""
    states, normal = steps_of(Path(plan)), {"query_memory": MEMORY, "memory_mb": MEMORY_MB}
    out = []
    for name, scenes in SCENES.items():
        volume = "fixreferee-catch-up"
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
        asked, runs = 0, []
        for scene in scenes:
            path = walk(states, volume, normal, scene)
            now = saved_files(volume)
            runs.append({"today": scene["today"], "refused": scene.get("refuse", []),
                         "asked_tlc": now["asked"][asked:], "steps": path,
                         "verdicts": now["verdicts"]})  # fmt: skip
            asked = len(now["asked"])
        out.append({"test": name, "runs": runs})
        subprocess.run(["docker", "volume", "rm", "-f", volume], capture_output=True)  # noqa: S603, S607
    note = "Failure tests on real files. A stand-in answers for TLC, which is never contacted."
    save("catch_up.json", {"note": note, "tests": out})


def replay() -> None:
    """The old and new schedules, run over the dates TLC put on its real files since 2024."""
    files = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
    dated = {
        f["file"][-15:-8]: parsedate_to_datetime(f["last_modified"]).date()
        for f in files
        if f["file"].startswith("yellow_tripdata")
    }
    first, last = "2024-01", max(dated)
    end = max(datetime.fromisoformat(f["fetched_at"]).date() for f in files)

    def run(monthly: bool) -> dict[str, Any]:
        held, loaded, asked = {"2023-12"}, dict[str, date](), 0
        day = month_ended(first)
        while day <= end:
            if day.day == 15 if monthly else day.weekday() == 0:
                for month in missing(held, day):
                    asked += 1
                    if month not in dated or dated[month] >= day:
                        break  # The first refusal ends the run.
                    held.add(month)
                    loaded[month] = day
                    if monthly:
                        break
            day += timedelta(1)
        wait = sorted((loaded[m] - dated[m]).days for m in loaded)
        return {
            "months_loaded": len(loaded),
            "never_loaded": sorted(m for m in dated if m >= first and m not in loaded),
            "median_days_waiting": statistics.median(wait),
            "most_days_waiting": wait[-1],
            "loaded_over_30_days_after_tlc": sum(w > 30 for w in wait),
            "requests_for_files": asked,
        }

    save("arrivals.json", {
        "note": "TLC's own dates on its files. A file replaced later shows the later date, so the "
        "real first dates may be earlier.",
        "files": [first, last],
        "until": end.isoformat(),
        "monthly_on_the_15th": run(True),
        "every_monday": run(False),
        "days_from_month_end_to_tlc_date": sorted(
            (d - month_ended(m)).days for m, d in dated.items() if m >= first
        ),
        "called_late_after_days": LATE_AFTER_DAYS,
    })  # fmt: skip


def saved_files(volume: str) -> dict[str, Any]:
    code = (
        "import json,os;v='/s/records/2026-10-verdict';"
        "print(json.dumps({'records':sorted(os.listdir('/s/records')),"
        "'asked':open('/s/asked_tlc_for').read().splitlines(),"
        "'verdicts':{f[:7]:json.load(open('/s/records/'+f))['verdict']"
        " for f in sorted(os.listdir('/s/records')) if f.endswith('verdict')},"
        "'verdict':json.load(open(v)) if os.path.exists(v) else None}))"
    )
    done = subprocess.run(  # noqa: S603
        ["docker", "run", "--rm", "--network", "none", "--volume", f"{volume}:/s:ro",  # noqa: S607
         "--entrypoint", "python", IMAGE, "-c", code],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    found = json.loads(done.stdout)
    if found["verdict"]:
        found["verdict"] = {k: found["verdict"][k] for k in ("verdict", "reject", "human", "trips")}
    return dict(found)


TOTALS = (
    "count(*) as trips, count(*) filter (where not is_valid) as marked_invalid, "
    "round(sum(total_amount), 2) as total_usd, round(sum(total_amount) filter "
    "(where not is_valid), 2) as marked_invalid_usd, "
    "count(*) filter (where vendorid = 6 and not is_valid) as vendor_6_marked_invalid"
)


def aws(*args: str) -> Any:
    """Read from AWS with the command line tool, signed in through the environment."""
    done = subprocess.run(  # noqa: S603
        [os.environ["AWS_CLI"], *args, "--output", "json", "--region", "us-east-1"],
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    return json.loads(done.stdout)


def first_run(execution: str, query_id: str) -> None:
    """Compare the first run in AWS with this computer: the file, the verdict and the totals."""
    month = "2026-10"
    run = aws("stepfunctions", "describe-execution", "--execution-arn", execution)
    key = {"month": {"S": month}}
    records = {}
    for kind in ("fetch", "changes", "verdict"):
        item = aws("dynamodb", "get-item", "--table-name", "fixreferee-records",
                   "--key", json.dumps({**key, "kind": {"S": kind}}))["Item"]  # fmt: skip
        records[kind] = plain(item)
    rehearsal = json.loads((OUT / "rehearsal.json").read_text("utf-8"))
    was = {r["kind"]: r for r in rehearsal["records"]}
    same = ("verdict", "reject", "human", "trips", "query_sha256", "referee_sha256")
    raw = RAW / f"yellow_tripdata_{month}.parquet"
    query = aws("athena", "get-query-execution", "--query-execution-id", query_id)
    rows = aws("athena", "get-query-results", "--query-execution-id", query_id)
    head, values = [[c["VarCharValue"] for c in r["Data"]] for r in rows["ResultSet"]["Rows"]]
    athena = dict(zip(head, (float(v) for v in values), strict=True))
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    one_month(month)
    con = duckdb.connect()
    row = con.execute(f"select {TOTALS} from '{(CLEAN_DIR / month).as_posix()}.parquet'").fetchone()  # noqa: S608
    assert row is not None  # noqa: S101
    local = dict(zip(head, (float(v) for v in row), strict=True))
    memory = {}
    for step in ("fetch", "detect", "judge"):
        group = f"/aws/lambda/fixreferee-{step}"
        events = aws("logs", "filter-log-events", "--log-group-name", group,
                     "--filter-pattern", "REPORT")["events"]  # fmt: skip
        words = events[0]["message"].split()
        memory[step] = {
            "billed_seconds": int(words[words.index("Billed") + 2]) / 1000,
            "memory_mb": int(words[words.index("Size:") + 1]),
            "most_memory_used_mb": int(words[words.index("Used:") + 1]),
        }
    save("first_run.json", {
        "month": month,
        "status": run["status"],
        "started": run["startDate"],
        "finished": run["stopDate"],
        "records": records,
        "steps": memory,
        "file_matches_mine": records["fetch"]["sha256"]
        == hashlib.sha256(raw.read_bytes()).hexdigest(),
        "verdict_matches_rehearsal": all(records["verdict"][k] == was["verdict"][k] for k in same)
        and records["changes"]["changes"] == was["changes"]["changes"],
        "athena": {
            "query": query["QueryExecution"]["Query"],
            "bytes_read": query["QueryExecution"]["Statistics"]["DataScannedInBytes"],
            "answer": athena,
            "this_computer": local,
            "matches": athena == local,
        },
    })  # fmt: skip


TREND = (
    "select month, count(*) as trips, count(*) filter (where not is_valid) as marked_invalid, "
    "round(sum(total_amount) filter (where not is_valid), 2) as marked_invalid_usd "
    "from clean_trips where month between '2026-01' and '2026-10' group by month order by month"
)


def live(site: str) -> None:
    """What is running in AWS now, and whether every month in Athena matches this computer."""
    query = aws("athena", "start-query-execution", "--work-group", "fixreferee",
                "--query-execution-context", "Database=fixreferee",
                "--query-string", TREND)["QueryExecutionId"]  # fmt: skip
    for _ in range(30):
        ran = aws("athena", "get-query-execution", "--query-execution-id", query)["QueryExecution"]
        if ran["Status"]["State"] not in ("QUEUED", "RUNNING"):
            break
        time.sleep(1)
    rows = aws("athena", "get-query-results", "--query-execution-id", query)["ResultSet"]["Rows"]
    trend = [[c["VarCharValue"] for c in r["Data"]] for r in rows[1:]]
    found = {m: [int(n), int(bad), float(usd)] for m, n, bad, usd in trend}
    past = json.loads((OUT / "history.json").read_text("utf-8"))["months"]
    october = json.loads((OUT / "first_run.json").read_text("utf-8"))["athena"]["this_computer"]
    mine = {m["month"]: [m["trips"], m["marked_invalid"], m["net_total_marked_invalid"]]
            for m in past if m["used"]}  # fmt: skip
    mine["2026-10"] = [october[k] for k in ("trips", "marked_invalid", "marked_invalid_usd")]
    account = aws("sts", "get-caller-identity")["Account"]
    budget = aws("budgets", "describe-budget", "--account-id", account,
                 "--budget-name", "fixreferee-monthly")["Budget"]  # fmt: skip
    save("live.json", {
        "checked": datetime.now(UTC).isoformat(timespec="seconds"),
        "site": site,
        "schedule": aws("scheduler", "get-schedule", "--name", "fixreferee-monthly")["State"],
        "athena": {
            "query": TREND,
            "bytes_read": ran["Statistics"]["DataScannedInBytes"],
            "columns": ["trips", "marked_invalid", "net_total_marked_invalid"],
            "months": found,
            "matches_this_computer": found == mine,
        },
        "aws_reports": {
            "spent_usd": float(budget["CalculatedSpend"]["ActualSpend"]["Amount"]),
            "updated": budget["LastUpdatedTime"],
        },
    })  # fmt: skip


def schedule() -> None:
    """The schedule AWS is running now, which can differ from the one waiting in Terraform."""
    now = aws("scheduler", "get-schedule", "--name", "fixreferee-monthly")
    save("schedule.json", {
        "checked": datetime.now(UTC).isoformat(timespec="seconds"),
        "state": now["State"],
        "expression": now["ScheduleExpression"],
        "timezone": now["ScheduleExpressionTimezone"],
    })  # fmt: skip


def rerun() -> None:
    """October's judge step, run again in AWS on the saved file: same verdict, how much memory?"""
    key = {"month": {"S": "2026-10"}, "kind": {"S": "verdict"}}
    record = plain(aws("dynamodb", "get-item", "--table-name", "fixreferee-records",
                       "--key", json.dumps(key), "--consistent-read")["Item"])  # fmt: skip
    first = json.loads((OUT / "first_run.json").read_text("utf-8"))
    was = first["records"]["verdict"]
    if record["recorded_at"] == was["recorded_at"]:
        raise SystemExit("The judge step has not run again")
    events = aws("logs", "filter-log-events", "--log-group-name", "/aws/lambda/fixreferee-judge",
                 "--filter-pattern", "REPORT")["events"]  # fmt: skip
    words = max(events, key=lambda e: e["timestamp"])["message"].split()
    same = ("verdict", "reject", "human", "trips", "query_sha256", "referee_sha256")
    save("rerun.json", {
        "record": record,
        "same_verdict_as_first_run": all(record[k] == was[k] for k in same),
        "lambda_reports": {
            "billed_seconds": int(words[words.index("Billed") + 2]) / 1000,
            "memory_mb": int(words[words.index("Size:") + 1]),
            "most_memory_used_mb": int(words[words.index("Used:") + 1]),
        },
    })  # fmt: skip


def plain(value: Any) -> Any:
    """DynamoDB wraps each value in its type. Take the wrapping off."""
    if isinstance(value, dict) and len(value) == 1:
        kind, inner = next(iter(value.items()))
        if kind in ("S", "BOOL"):
            return inner
        if kind == "N":
            return float(inner) if "." in inner else int(inner)
        if kind == "L":
            return [plain(v) for v in inner]
        if kind == "M":
            return {k: plain(v) for k, v in inner.items()}
    return {k: plain(v) for k, v in value.items()}


def earlier_rises() -> None:
    """What the frozen referee says of the last two airport fee rises, given the query before each.

    These months were already known. This is the evidence for a prediction, not a test of one.
    """
    out = []
    for month, query, fee in (("2023-04", "C04", 1.75), ("2026-03", "C07", 2.00)):
        got = in_container(f"yellow_tripdata_{month}.parquet", MEMORY, query)["records"]
        changes, verdict = got
        listed = f"airport_fee is {fee:.2f}, among trips that pay it"
        out.append({
            "month": month, "new_fee": fee, "query": f"{query}.sql, which had never seen this fee",
            "verdict": verdict["verdict"], "reject": verdict["reject"], "human": verdict["human"],
            "listed_as_new_for_vendors": [
                c["vendor"] for c in changes["changes"] if c["what"] == listed],
            "query_sha256": verdict["query_sha256"], "referee_sha256": verdict["referee_sha256"],
        })  # fmt: skip
        print(month, verdict["verdict"], flush=True)
    path = Path("results/predictions/earlier_rises.json")
    path.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    steps: dict[str, Callable[..., None]] = {
        "backtest": backtest,
        "rehearse": rehearse,
        "memory": memory,
        "history": history,
        "resume": resume,
        "catch_up": catch_up,
        "replay": replay,
        "first_run": first_run,
        "rerun": rerun,
        "live": live,
        "schedule": schedule,
        "earlier_rises": earlier_rises,
    }
    steps[sys.argv[1]](*sys.argv[2:])
