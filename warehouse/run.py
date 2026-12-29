"""Build months with dbt. Runs in dbt's own environment. Reads one job per line, answers each one.

A job is the settings for one month. dbt runs every model and test. A failed test is a failed month.
"""

import json
import sys
from pathlib import Path

from dbt.cli.main import dbtRunner

HERE = Path(__file__).parent.as_posix()
runner = dbtRunner()
for line in sys.stdin:
    job = json.loads(line)
    logs = f"{job['work']}/dbt"
    done = runner.invoke(
        ["--quiet", "--log-path", logs, "build", "--project-dir", HERE, "--profiles-dir", HERE,
         "--target-path", logs, "--vars", json.dumps(job)]
    )  # fmt: skip
    failed = [
        f"{r.node.name}: {r.message}"[:300]
        for r in getattr(done.result, "results", None) or []
        if r.status not in ("pass", "success")
    ]
    if not done.success and not failed:
        failed = [str(done.exception)[:300]]
    ran = len(getattr(done.result, "results", None) or [])
    print("ANSWER " + json.dumps({"month": job["month"], "ran": ran, "failed": failed}), flush=True)
