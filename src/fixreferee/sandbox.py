"""Take the query out of a saved reply and run it in a locked-down container.

The container has no network, no credentials, a read-only copy of the data, and limits on time,
memory, processes and disk. The query's rows are written to one Parquet file of limited size.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

IMAGE = "fixreferee-sandbox"
SECONDS = 300
MAX_BYTES = 2_000_000_000


def extract(text: str) -> str | None:
    """The query in a JSON reply, with or without a code fence around it."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    for candidate in (text, fenced[1] if fenced else "", text[start : end + 1]):
        try:
            sql = json.loads(candidate, strict=False)["sql"]
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(sql, str) and sql.strip():
            return sql
    return None


def run(
    sql: str,
    files: list[str],
    result: Path | None = None,
    max_bytes: int = MAX_BYTES,
    memory_gb: int = 3,
) -> dict[str, Any]:
    """Run the query. Its rows end up in `result` when that is given."""
    name = f"fixreferee-{uuid.uuid4().hex[:12]}"
    with tempfile.TemporaryDirectory() as d:
        fix = Path(d) / "fix.sql"
        fix.write_text(sql, "utf-8", newline="\n")
        out = Path(d) / "out"
        out.mkdir()
        mounts = [(fix, "/fix.sql")] + [(Path(f).resolve(), f"/data/{Path(f).name}") for f in files]
        command = ["docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
                   "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                   "--memory", f"{memory_gb}g", "--memory-swap", f"{memory_gb}g",
                   "--cpus", "3", "--pids-limit", "64",
                   "--ulimit", f"fsize={max_bytes}:{max_bytes}",
                   "--mount", f"type=bind,source={out},target=/out"]  # fmt: skip
        for source, target in mounts:
            command += ["--mount", f"type=bind,source={source},target={target},readonly"]
        if memory_gb != 3:
            command += ["--env", f"QUERY_MEMORY={memory_gb * 750}MB"]
        try:
            done = subprocess.run(  # noqa: S603
                [*command, IMAGE], capture_output=True, text=True, encoding="utf-8", timeout=SECONDS
            )
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", name], capture_output=True)  # noqa: S603, S607
            return {"ran": False, "error": f"stopped after {SECONDS} seconds"}
        try:
            report = dict(json.loads(done.stdout))
        except ValueError:
            return {
                "ran": False,
                "error": f"container exit {done.returncode}: {done.stderr[-500:]}",
            }
        made = out / "result.parquet"
        if report["ran"]:
            report["bytes"] = made.stat().st_size
            if result:
                result.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(made, result)
        return report
