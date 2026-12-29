# ruff: noqa: E501  (long page text)
"""Run the live page's real queries through the existing sandbox and checks, on this computer.

Writes design/numbers/unfixed.json and design/numbers/timing.json. These are not AWS times.
"""

import json
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from fixreferee import checked, judge_all, pipeline
from fixreferee.sandbox import extract, run

DATA = Path(__file__).parent / "numbers"
C = pipeline.BY_ID["C02"]
FILES = pipeline.files(C)
PATHS = [Path(f) for f in FILES]
GIVEN = judge_all.WORK / "given/C02.parquet"
NEW = Path(pipeline.change_file(C)).name


def save(name, value):
    (DATA / name).write_text(json.dumps(value, indent=1) + "\n", "utf-8", newline="\n")


with tempfile.TemporaryDirectory() as d:
    # Same file for both sides would clash inside the container, so judge a copy.
    copy = Path(shutil.copy(GIVEN, Path(d) / "fix.parquet"))
    save("unfixed.json", checked.judge(copy, GIVEN, PATHS, NEW))

# The obvious one-line fix, and the same fix that also accepts the old surcharge.
TODAY = pipeline.render(C.taxi, pipeline.before("C02"))
TAX = (
    "mta_tax as mta_tax_clean",
    "case when vendorid = 1 and mta_tax = 1.5 then 0.5 else mta_tax end as mta_tax_clean",
)
FEE = ("case when lpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 else 0.3 end", "0.3, 1.0")
tries = {}
for name, edits in {"tax_only": [TAX], "tax_and_old_surcharge": [TAX, FEE]}.items():
    sql = TODAY
    for old, new in edits:
        if sql.count(old) != 1:
            raise SystemExit(f"expected this line once: {old}")
        sql = sql.replace(old, new)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "fix.parquet"
        run(sql, FILES, out)
        tries[name] = checked.judge(out, GIVEN, PATHS, NEW)
save("tries.json", tries)

runs = []
for saved in sorted(Path("results/fixes/attempts/C02").glob("*_1.json")):
    reply = json.loads(saved.read_text("utf-8"))
    if not (judge_all.WORK / f"fixes/C02_{saved.stem}.parquet").exists():
        continue  # Incomplete reply: there was never a query to run.
    with tempfile.TemporaryDirectory() as d:
        out, start = Path(d) / "fix.parquet", time.perf_counter()
        run(extract(reply["text"]), FILES, out)
        middle = time.perf_counter()
        verdict = checked.judge(out, GIVEN, PATHS, NEW)["verdict"]
        runs.append(
            {
                "fix": saved.stem,
                "query": round(middle - start, 2),
                "checks": round(time.perf_counter() - middle, 2),
                "verdict": verdict,
            }
        )
save(
    "timing.json",
    {
        "where": "this computer, not AWS",
        "runs": runs,
        **{k: round(statistics.median(r[k] for r in runs), 1) for k in ("query", "checks")},
    },
)
