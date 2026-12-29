"""Build months from the saved files, prove each one, and publish it only if it is right.

A month that is already built from the same file, settings and models is checked and skipped, so the
same command also continues a run that stopped halfway.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.intake.columns import decide
from fixreferee.intake.settings import Settings
from fixreferee.intake.store import TABLES, Store, connect, now, sha256

WAREHOUSE = Path("warehouse")
PYTHON = Path(".venv-dbt/Scripts/python.exe" if os.name == "nt" else ".venv-dbt/bin/python")


def recipe(settings: Settings) -> str:
    """Changes whenever the settings, a model, a test or DuckDB changes."""
    found = hashlib.sha256(json.dumps([settings.body, duckdb.__version__]).encode())
    for path in sorted([*WAREHOUSE.glob("models/*"), *WAREHOUSE.glob("tests/*")]):
        found.update(path.read_bytes())
    return found.hexdigest()


def published_columns(path: Path) -> list[tuple[str, str]]:
    rows = connect().execute("describe select * from read_parquet(?)", [str(path)]).fetchall()
    return [(r[0], r[1]) for r in rows]


def measure(settings: Settings, relation: str, names: dict[str, str | None]) -> dict[str, int]:
    """Rows, and each kind of money in cents."""
    sums = [
        f'coalesce(sum(round("{names[m]}" * 100)::bigint), 0)::bigint' if names[m] else "0"
        for m in settings.money
    ]
    row = connect().execute(f"select count(*), {', '.join(sums)} from {relation}").fetchone()
    assert row is not None
    return dict(zip(["rows", *settings.money], (int(x) for x in row), strict=True))


def content(path: Path) -> str:
    """A fingerprint of what the rows say, whatever order they are stored in."""
    row = (
        connect()
        .execute(
            "select count(*), sum(hash(t)::hugeint)::varchar "
            f"from read_parquet('{path.as_posix()}') t"
        )
        .fetchone()
    )
    assert row is not None
    return f"{row[0]}-{row[1]}"


def prove(settings: Settings, raw: Path, work: Path, columns: list[dict[str, Any]]) -> Any:
    """Counted again here, apart from dbt's own tests: rows in = rows kept + rows set aside."""
    names = {c["name"]: c["published"] for c in columns}
    ours = {c: c for c in names}
    came = measure(settings, f"read_parquet('{raw.as_posix()}')", names)
    kept = measure(settings, f"read_parquet('{(work / 'clean.parquet').as_posix()}')", ours)
    aside = measure(settings, f"read_parquet('{(work / 'quarantined.parquet').as_posix()}')", ours)
    wrong = [k for k in came if came[k] != kept[k] + aside[k]]
    return {"in": came, "kept": kept, "set_aside": aside}, wrong


def reasons(path: Path) -> dict[str, int]:
    rows = (
        connect()
        .execute(
            "select r, count(*) from (select unnest(reasons) as r "
            f"from read_parquet('{path.as_posix()}')) group by 1 order by 1"
        )
        .fetchall()
    )
    return {str(r): int(n) for r, n in rows}


def is_built(store: Store, state: dict[str, Any], want: str) -> bool:
    """Built from this file and recipe, and every table is still the one that was written."""
    built = state.get("built")
    if not built or built["recipe"] != want or built["from"] != state["chosen"]:
        return False
    tables = {t: store.table(t, state["month"]) for t in TABLES}
    return all(p.exists() and sha256(p) == built["tables"][t] for t, p in tables.items())


def dbt(jobs: Iterator[dict[str, Any]], db: Path) -> Iterator[dict[str, Any]]:
    """One dbt process for every month, because starting it takes longer than a month does."""
    env = os.environ | {"WAREHOUSE_DB": db.resolve().as_posix()}
    env.pop("AI_GATEWAY_API_KEY", None)
    process = subprocess.Popen(  # noqa: S603
        [str(PYTHON.resolve()), str(WAREHOUSE / "run.py")], env=env, text=True, encoding="utf-8",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )  # fmt: skip
    assert process.stdin and process.stdout
    try:
        for job in jobs:
            process.stdin.write(json.dumps(job) + "\n")
            process.stdin.flush()
            for line in process.stdout:
                if line.startswith("ANSWER "):
                    yield {**job, **json.loads(line.removeprefix("ANSWER "))}
                    break
            else:
                raise RuntimeError(f"dbt stopped while building {job['month']}")
    finally:
        process.stdin.close()
        process.wait(timeout=60)


def rebuild(
    settings: Settings, store: Store, months: list[str], say: Callable[[str], None] = print
) -> dict[str, str]:
    """Build each month that needs it. A problem in one month never stops or changes another."""
    want, out = recipe(settings), dict[str, str]()

    def jobs() -> Iterator[dict[str, Any]]:
        for month in months:
            state = store.state(month)
            if not state["files"]:
                out[month] = "no file"
                say(f"{month}: no file")
                continue
            if is_built(store, state, want):
                out[month] = "already built"
                say(f"{month}: already built")
                continue
            raw = store.raw(month, state["chosen"])
            if sha256(raw) != state["chosen"]:
                out[month] = "stop"
                say(f"{month}: STOP. The saved file no longer matches its checksum")
                continue
            chosen = decide(settings, month, published_columns(raw))
            state["columns"] = {"action": chosen.action, "reasons": chosen.reasons,
                                "notes": chosen.notes}  # fmt: skip
            store.save(state)
            if chosen.action != "continue":
                out[month] = chosen.action
                say(f"{month}: {chosen.action.upper()}. {'; '.join(chosen.reasons)}")
                continue
            body = settings.body
            yield {
                "month": month, "raw_file": raw.resolve().as_posix(), "started": time.monotonic(),
                "work": store.work(month).resolve().as_posix(), "columns": chosen.columns,
                **{k: body[k] for k in ("quarantine", "total", "checks", "report")},
            }  # fmt: skip

    store.root.mkdir(parents=True, exist_ok=True)
    for done in dbt(jobs(), store.root / "work.duckdb"):
        month, work = done["month"], Path(done["work"])
        if done["failed"]:
            out[month] = "failed"
            say(f"{month}: FAILED. {'; '.join(done['failed'])}")
            continue
        counts, wrong = prove(settings, Path(done["raw_file"]), work, done["columns"])
        if wrong:
            out[month] = "failed"
            say(f"{month}: FAILED. These don't match the published file: {', '.join(wrong)}")
            continue
        state = store.state(month)
        # The old tables stay in place until these three moves. The state is written last, so a
        # crash in between leaves a month that is_built() refuses, and the next run repairs it.
        for table in TABLES:
            to = store.table(table, month)
            to.parent.mkdir(parents=True, exist_ok=True)
            os.replace(work / f"{table}.parquet", to)
        state["built"] = {
            "at": now(), "from": state["chosen"], "recipe": want, "dbt_steps": done["ran"],
            "seconds": round(time.monotonic() - done["started"], 1), "counts": counts,
            "reasons": reasons(store.table("quarantined", month)),
            "content": content(store.table("clean", month)),
            "tables": {t: sha256(store.table(t, month)) for t in TABLES},
        }  # fmt: skip
        store.save(state)
        out[month] = "built"
        say(f"{month}: built, {counts['kept']['rows']:,} rows kept, "
            f"{counts['set_aside']['rows']:,} set aside")  # fmt: skip
    return out
