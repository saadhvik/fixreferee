"""Judge every scored fix again with the row check and the column check around the referee.

The scored verdicts stay as they were. This says, for each one, whether the referee saw every trip
and whether the verdict is still the same.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fixreferee import judge_all, pipeline
from fixreferee.checked import COLUMNS, ROWS, judge
from fixreferee.freeze import sha256

OUT = Path("results/referee/row_check.json")
AT_ONCE = 2  # Each container may use 3 GB.


def verdict(note: Path) -> dict[str, Any]:
    """What `judge_all.verdict` does, with the row check first."""
    if not json.loads(note.read_text("utf-8"))["ran"]:
        return judge_all.verdict(note)  # The query produced no rows, so there is nothing to check.
    c = pipeline.BY_ID[note.name[:3]]
    given = judge_all.WORK / "given" / f"{c.id}.parquet"
    files = [Path(f) for f in pipeline.files(c)]
    return judge(note.with_suffix(".parquet"), given, files, Path(pipeline.change_file(c)).name)


def compare(name: str, scored: dict[str, Any]) -> dict[str, Any]:
    now = verdict(judge_all.WORK / "fixes" / f"{name}.json")
    parts = ("verdict", "reject", "human")
    out = {
        "frozen_verdict": scored["verdict"],
        "frozen_checks": [x["check"] for x in scored["reject"] + scored["human"]],
        "verdict": now["verdict"],
        "same_verdict": now["verdict"] == scored["verdict"],
        "same_evidence": all(now[k] == scored[k] for k in parts),
        "trips_seen": now.get("trips_seen"),
        "trips_in_files": now.get("trips_in_files"),
        "found": now["reject"] + now["human"],
    }
    print(name, out, flush=True)
    return out


def main() -> None:
    scored = json.loads(judge_all.OUT.read_text("utf-8"))
    with ThreadPoolExecutor(AT_ONCE) as pool:
        fixes = dict(zip(scored, pool.map(compare, scored, scored.values()), strict=True))
    body = {
        "judge_sha256": judge_all.version(),
        "check_rows_sha256": sha256(ROWS),
        "check_columns_sha256": sha256(COLUMNS),
        "fixes": fixes,
    }
    OUT.write_text(json.dumps(body, indent=1) + "\n", "utf-8", newline="\n")
    changed = [k for k, v in fixes.items() if not v["same_verdict"]]
    print(f"{len(fixes)} fixes, {len(changed)} changed verdicts")
    print(changed)


if __name__ == "__main__":
    main()
