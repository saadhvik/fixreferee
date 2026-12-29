"""Run the row check, the frozen referee and the column check, in one locked-down container.

Pull requests and scoring runs both come through here. The limits are those of `judge_all.py`, which
is frozen and starts the referee without the row check, so nothing should call that one any more.
Uses only the standard library, because a GitHub runner has nothing else.
"""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

from fixreferee.sandbox import IMAGE

HOME = Path(__file__).resolve().parents[2]
JUDGE = HOME / "referee" / "judge.py"
ROWS = HOME / "referee" / "check_rows.py"
COLUMNS = HOME / "referee" / "check_columns.py"
SECONDS = 300


def judge(fix: Path, given: Path, files: list[Path], new_file: str) -> dict[str, Any]:
    mounts = {ROWS: "/check_rows.py", COLUMNS: "/check_columns.py", JUDGE: "/judge.py",
              fix: "/in/fix.parquet", given: "/in/given.parquet"}  # fmt: skip
    mounts |= {f: f"/data/{f.name}" for f in files}
    name = f"referee-{uuid.uuid4().hex[:12]}"
    command = ["docker", "run", "--rm", "--name", name, "--network", "none",
               "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--memory", "3g", "--memory-swap", "3g",
               "--cpus", "4", "--pids-limit", "64", "--env", "QUERY_MEMORY=2000MB",
               "--env", "REFEREE_DB=/work/case.duckdb", "--mount", "type=volume,target=/work",
               "--entrypoint", "python"]  # fmt: skip
    for source, target in mounts.items():
        command += ["--mount", f"type=bind,source={source.resolve()},target={target},readonly"]
    command += [IMAGE, "-I", "/check_rows.py", new_file]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=SECONDS)  # noqa: S603
        return dict(json.loads(done.stdout))
    except (subprocess.TimeoutExpired, ValueError) as e:
        subprocess.run(["docker", "kill", name], capture_output=True)  # noqa: S603, S607
        found = [{"check": "referee_error", "trips": 0,
                  "why": f"The referee stopped: {type(e).__name__}"}]  # fmt: skip
        return {"verdict": "NEEDS_HUMAN", "reject": [], "human": found}
