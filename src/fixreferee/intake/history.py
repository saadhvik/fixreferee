"""The report the platform makes for the site: real months, real problems, nothing invented."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fixreferee.intake.look import status
from fixreferee.intake.settings import read
from fixreferee.intake.store import Store, connect

OUT = Path("results/platform")


def save(name: str, value: Any) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(
        json.dumps(value, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n"
    )


def months(name: str) -> None:
    settings, store = read(name), Store(name)
    out = []
    for month in store.months():
        state = store.state(month)
        built = state["built"]
        counts = built["counts"]
        chosen = next(f for f in state["files"] if f["sha256"] == state["chosen"])
        report = store.table("report", month).as_posix()
        row = (
            connect()
            .execute(
                "select sum(trips)::bigint, sum(valid_trips)::bigint, sum(total_cents)::bigint, "
                f"sum(valid_total_cents)::bigint from read_parquet('{report}')"
            )
            .fetchone()
        )
        assert row is not None
        published = store.raw(month, state["chosen"]).as_posix()
        same = (
            connect()
            .execute(
                f"select count(*) - count(distinct hash(t)) from read_parquet('{published}') t"
            )
            .fetchone()
        )
        repeated = int(same[0]) if same else 0
        out.append({
            "month": month, "file": chosen["file"], "sha256": chosen["sha256"],
            "files_kept": len(state["files"]),
            "in": counts["in"]["rows"], "kept": counts["kept"]["rows"],
            "set_aside": counts["set_aside"]["rows"], "reasons": built["reasons"],
            "in_cents": counts["in"][settings.money[-1]],
            "kept_cents": counts["kept"][settings.money[-1]],
            "set_aside_cents": counts["set_aside"][settings.money[-1]],
            "report": dict(zip(["rows", "valid", "total_cents", "valid_total_cents"], row,
                               strict=True)),
            "content": built["content"], "seconds": built["seconds"],
            "notes": state["columns"]["notes"], "look_the_same": repeated,
        })  # fmt: skip
    newest = out[-1]["month"]
    when = next(c["name"] for c in settings.columns if c["type"] == "timestamp")
    aside = (
        connect()
        .execute(
            f"select source_row, {when}, {settings.money[-1]}, reasons from "
            f"read_parquet('{store.table('quarantined', newest).as_posix()}') order by source_row"
        )
        .fetchall()
    )
    save(f"{name}.json", {
        "note": "Every row and cent in each published file, and where it went.",
        "made": datetime.now(UTC).date().isoformat(),
        "status": status(settings, store, datetime.now(UTC).date()),
        "months": out,
        "set_aside_in_newest": [
            {"row": r, "when": str(w), "total": t, "reasons": why} for r, w, t, why in aside
        ],
    })  # fmt: skip


if __name__ == "__main__":
    months(sys.argv[1])
