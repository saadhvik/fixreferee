"""Run the referee on every completed fix, each in its own container.

The container gets the original files, today's output and the fix's output, all read-only, with no
network. References and labels are never mounted, and this file does not import or open them.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.sandbox import IMAGE

JUDGE = Path("referee/judge.py")
WORK = Path("data/sandbox")
OUT = Path("results/referee/verdicts.json")
FROZEN = Path("results/referee/frozen.json")
SECONDS = 300
OUT_OF_ROOM = ("OutOfMemory", "stopped after", "container exit", "exceeds the limit")


def version() -> str:
    return hashlib.sha256(JUDGE.read_bytes()).hexdigest()


def judge(change: str, fix: Path) -> dict[str, Any]:
    """The verdict on one fix's output. The container sees no name but the data files' own."""
    c = pipeline.BY_ID[change]
    mounts = {
        JUDGE: "/judge.py",
        fix: "/in/fix.parquet",
        WORK / "given" / f"{change}.parquet": "/in/given.parquet",
    } | {Path(f): f"/data/{Path(f).name}" for f in pipeline.files(c)}
    name = f"referee-{uuid.uuid4().hex[:12]}"
    command = ["docker", "run", "--rm", "--name", name, "--network", "none",
               "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--memory", "3g", "--memory-swap", "3g",
               "--cpus", "4", "--pids-limit", "64", "--env", "QUERY_MEMORY=2000MB",
               "--env", "REFEREE_DB=/work/case.duckdb", "--mount", "type=volume,target=/work",
               "--entrypoint", "python"]  # fmt: skip
    for source, target in mounts.items():
        command += ["--mount", f"type=bind,source={source.resolve()},target={target},readonly"]
    command += [IMAGE, "-I", "/judge.py", Path(pipeline.change_file(c)).name]
    done = None
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=SECONDS)  # noqa: S603
        return dict(json.loads(done.stdout))
    except (subprocess.TimeoutExpired, ValueError) as e:
        subprocess.run(["docker", "kill", name], capture_output=True)  # noqa: S603, S607
        why = f"The referee did not finish: {type(e).__name__}"
        if done:
            why += f", exit {done.returncode}: {done.stderr[-300:]}"
        return {"verdict": "NEEDS_HUMAN", "reject": [], "human": [{"check": "referee_error",
                "trips": 0, "why": why}]}  # fmt: skip


def verdict(note: Path) -> dict[str, Any]:
    change = note.name[:3]
    ran = json.loads(note.read_text("utf-8"))
    if not ran["ran"]:
        limit = any(x in ran["error"] for x in OUT_OF_ROOM)
        found = [{"check": "could_not_run", "trips": 0, "why": ran["error"][:300]}]
        return {
            "verdict": "NEEDS_HUMAN" if limit else "REJECT",
            "reject": [] if limit else found,
            "human": found if limit else [],
        }
    return judge(change, note.with_suffix(".parquet"))


def main() -> None:
    if FROZEN.exists() and json.loads(FROZEN.read_text("utf-8"))["judge_sha256"] != version():
        sys.exit("The referee changed after it was frozen")
    only = sys.argv[1:]
    old = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    out = {
        k: v for k, v in old.items() if v["referee"] == version() and "referee_error" not in str(v)
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for note in sorted((WORK / "fixes").glob("*.json")):
        if note.stem in out or (only and not note.stem.startswith(tuple(only))):
            continue
        out[note.stem] = verdict(note) | {"referee": version()}
        v = out[note.stem]
        print(note.stem, v["verdict"],
              [(x["check"], x["trips"]) for x in v["reject"] + v["human"]], flush=True)  # fmt: skip
        text = json.dumps(dict(sorted(out.items())), indent=1)
        OUT.write_text(text + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
