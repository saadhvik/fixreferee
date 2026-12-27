"""Freeze the referee, the dbt tests and the scoring code before any model sees C09 to C12.

The first freeze, from before the text-code gap was closed, is kept in `results/referee/freeze1/`.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from fixreferee.freeze import sha256
from fixreferee.judge_all import FROZEN, JUDGE, OUT, version

FILES = [JUDGE, Path("src/fixreferee/judge_all.py"), Path("src/fixreferee/baseline.py"),
         Path("dbt_baseline/models/trips.sql"), Path("dbt_baseline/models/trips.yml"),
         Path("dbt_baseline/tests/same_number_of_rows.sql"),
         Path("dbt_baseline/tests/extra_total_adds_up.sql"),
         Path("dbt_baseline/tests/extra_genuine_is_valid.sql"),
         Path("dbt_baseline/dbt_project.yml"), Path("dbt_baseline/profiles.yml"),
         Path("src/fixreferee/evaluate.py"), Path("src/fixreferee/score.py"),
         Path("src/fixreferee/score2.py"), Path("src/fixreferee/sandbox.py"),
         Path("sandbox/run.py"), Path("sandbox/Dockerfile")]  # fmt: skip


def changed() -> list[str]:
    record = json.loads(FROZEN.read_text("utf-8"))["sha256"]
    return [f for f, h in record.items() if not Path(f).exists() or sha256(Path(f)) != h]


def main() -> None:
    if FROZEN.exists():
        moved = changed()
        sys.exit(f"Changed since the freeze: {moved}" if moved else 0)
    verdicts = json.loads(OUT.read_text("utf-8"))
    if any(v["referee"] != version() for v in verdicts.values()):
        sys.exit("Some verdicts come from an older referee. Run judge_all first.")
    seen = [p.name for p in Path("results/fixes/attempts").iterdir() if p.name > "C08"]
    if seen:
        sys.exit(f"Models have already seen {seen}")
    record = {
        "frozen": datetime.now(UTC).isoformat(timespec="seconds"),
        "judge_sha256": version(),
        "sha256": {f.as_posix(): sha256(f) for f in FILES},
    }
    FROZEN.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")
    print(f"Frozen {len(FILES)} files")


if __name__ == "__main__":
    main()
