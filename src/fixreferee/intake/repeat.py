"""Does a rebuild from nothing give the same rows? Build a few months again, elsewhere, compare."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from fixreferee.intake.build import rebuild
from fixreferee.intake.history import save
from fixreferee.intake.settings import read
from fixreferee.intake.store import Store

ELSEWHERE = Path("data/platform-repeat")


def main(name: str, *wanted: str) -> None:
    settings, first, again = read(name), Store(name), Store(name, ELSEWHERE)
    shutil.rmtree(ELSEWHERE, ignore_errors=True)
    out = []
    try:
        for month in wanted:
            state = first.state(month)
            file = next(f["file"] for f in state["files"] if f["sha256"] == state["chosen"])
            named = ELSEWHERE / "in" / file
            named.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(first.raw(month, state["chosen"]), named)
            again.add(month, named)
            rebuild(settings, again, [month])
            a, b = state["built"], again.state(month)["built"]
            out.append({"month": month, "rows": b["counts"]["in"]["rows"],
                        "seconds": b["seconds"], "same_rows": a["content"] == b["content"],
                        "same_counts_and_money": a["counts"] == b["counts"]})  # fmt: skip
            named.unlink()
    finally:
        shutil.rmtree(ELSEWHERE, ignore_errors=True)
    save("repeat.json", {"months": out})
    if not all(m["same_rows"] and m["same_counts_and_money"] for m in out):
        raise SystemExit("A rebuild gave different rows")


if __name__ == "__main__":
    main(*sys.argv[1:])
