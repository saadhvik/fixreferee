"""Judge a proposed query against the one in use, and write the pull request comment.

Both queries run in the locked-down sandbox. Then, in its own container, a row check and the frozen
referee compare the two outputs with the original files. Uses only the standard library, so a GitHub
runner needs nothing but Python and Docker. This program never sees a token.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from fixreferee.checked import COLUMNS, HOME, JUDGE, ROWS, judge
from fixreferee.sandbox import run

FROZEN = HOME / "results" / "referee" / "frozen.json"
OUT_OF_ROOM = ("OutOfMemory", "stopped after", "container exit", "exceeds the limit")
MARK = "<!-- fixreferee -->"
SAY = {
    "APPROVE": "✅ **APPROVE**: every check passed.",
    "REJECT": "❌ **REJECT**: the original files show this query is wrong.",
    "NEEDS_HUMAN": "🟡 **NEEDS HUMAN**: nothing is proven wrong, but something could not be proven "
    "right.",
}


def only(kind: str, check: str, why: str) -> dict[str, Any]:
    found = [{"check": check, "trips": 0, "why": why}]
    reject = kind == "REJECT"
    return {"verdict": kind, "reject": found if reject else [], "human": [] if reject else found}


def check(before: str, after: str, files: list[Path], new_file: str, memory: int) -> dict[str, Any]:
    if new_file not in [f.name for f in files]:
        return only("NEEDS_HUMAN", "referee_error", f"{new_file} is not among the data files")
    names = [str(f) for f in files]
    with tempfile.TemporaryDirectory() as d:
        given, fix = Path(d) / "given.parquet", Path(d) / "fix.parquet"
        ran = run(before, names, given, memory_gb=memory)
        if not ran["ran"]:
            return only("NEEDS_HUMAN", "referee_error", f"Today's query failed: {ran['error']}")
        ran = run(after, names, fix, memory_gb=memory)
        if not ran["ran"]:
            limit = any(x in ran["error"] for x in OUT_OF_ROOM)
            return only("NEEDS_HUMAN" if limit else "REJECT", "could_not_run", ran["error"])
        return judge(fix, given, files, new_file)


def quiet(text: str) -> str:
    """Column names and errors can come from the pull request, so nothing in them may take effect.

    Only plain characters survive: no Markdown, HTML, links or mentions.
    """
    text = re.sub(r"[^A-Za-z0-9_ .,;()'$%+=-]", " ", text[:300])
    return re.sub(r"(?i)www\.", "www ", text).replace("_", "\\_").strip()


def comment(result: dict[str, Any], path: str, files: list[Path], new_file: str) -> str:
    lines = [MARK, "## FixReferee", "", SAY[result["verdict"]], ""]
    found = [("❌ Wrong", x) for x in result["reject"]] + [
        ("🟡 Not proven", x) for x in result["human"]
    ]
    if found:
        lines += ["| | Evidence | Count | Check |", "|---|---|---:|---|"]
        for kind, x in found:
            count = f"{x['trips']:,}" if x["trips"] else ""
            lines.append(f"| {kind} | {quiet(x['why'])} | {count} | `{x['check']}` |")
        lines.append("")
    seen = []
    if "trips_seen" in result:
        trips, every = result["trips_seen"], result["trips_in_files"]
        seen = [f"The referee saw {trips:,} of {every:,} trips."]
    lines += [
        f"Checked `{path}` against {len(files)} original TLC files. The new one is `{new_file}`.",
        *seen,
        "",
        "Only that query was checked, not other files in this pull request. The referee comes from "
        "the main branch, so this pull request cannot change it. It never merges anything. "
        "A person decides.",
        "",
        f"<sub>Referee `{hashlib.sha256(JUDGE.read_bytes()).hexdigest()[:12]}`, "
        f"row check `{hashlib.sha256(ROWS.read_bytes()).hexdigest()[:12]}`, "
        f"column check `{hashlib.sha256(COLUMNS.read_bytes()).hexdigest()[:12]}`</sub>",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before", type=Path, required=True, help="the query in use today")
    p.add_argument("--after", type=Path, required=True, help="the proposed query")
    p.add_argument("--path", required=True, help="the query's path, shown in the comment")
    p.add_argument("--data", type=Path, required=True, help="folder with the original files")
    p.add_argument("--new-file", required=True, help="the file whose arrival prompted the fix")
    p.add_argument("--memory-gb", type=int, default=6)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    frozen = json.loads(FROZEN.read_text("utf-8"))["judge_sha256"]
    if hashlib.sha256(JUDGE.read_bytes()).hexdigest() != frozen:
        raise SystemExit("The referee does not match its freeze")
    # The sandbox runs as an unprivileged user, who must be able to write to its output folder.
    # On Linux that folder belongs to the runner, so it is opened up. Its parent stays private.
    os.umask(0)
    files = sorted(a.data.glob("*.parquet"))
    after = a.after.read_text("utf-8", errors="replace")
    result = check(a.before.read_text("utf-8"), after, files, a.new_file, a.memory_gb)
    a.out.mkdir(parents=True, exist_ok=True)
    text = comment(result, a.path, files, a.new_file)
    (a.out / "comment.md").write_text(text, "utf-8", newline="\n")
    (a.out / "verdict.json").write_text(json.dumps(result, indent=1) + "\n", "utf-8", newline="\n")
    print(result["verdict"])


if __name__ == "__main__":
    main()
