"""Look at what the platform holds: freshness, what a replaced file changes, and where a number
comes from. Nothing here changes a table."""

from __future__ import annotations

from datetime import date
from typing import Any

from fixreferee.arrivals import month_ended
from fixreferee.intake.build import is_built, measure, published_columns, recipe
from fixreferee.intake.columns import decide
from fixreferee.intake.settings import Settings
from fixreferee.intake.store import Store


def status(settings: Settings, store: Store, today: date) -> dict[str, Any]:
    """The four service targets, each true or false, with what breaks it."""
    want = recipe(settings)
    states = [store.state(m) for m in store.months()]
    newest = max((s["month"] for s in states if s["files"]), default=None)
    age = (today - month_ended(newest)).days if newest else None
    limit = 31 + int(settings.body["arrival"]["late_after_days"])
    checks = {
        "newest month arrived on time": [] if age is not None and age <= limit else [str(newest)],
        "every month is built": [s["month"] for s in states if not is_built(store, s, want)],
        "every row and cent is accounted for": [
            s["month"] for s in states if (b := s.get("built")) and any(
                b["counts"]["in"][k] != b["counts"]["kept"][k] + b["counts"]["set_aside"][k]
                for k in b["counts"]["in"])
        ],
        "no replaced file is waiting for a person": [s["month"] for s in states if "waiting" in s],
    }  # fmt: skip
    return {"dataset": settings.name, "newest_month": newest, "days_since_it_ended": age,
            "late_after_days": limit, "months": len(states),
            "targets": {k: {"met": not v, "months": v} for k, v in checks.items()}}  # fmt: skip


def moved(settings: Settings, store: Store, month: str) -> dict[str, Any]:
    """What a replaced file would change, in rows and cents, before anyone chooses it."""
    state = store.state(month)
    if "waiting" not in state:
        raise SystemExit(f"{month} has no replaced file waiting")
    found = {}
    for which in ("chosen", "waiting"):
        path = store.raw(month, state[which])
        columns = decide(settings, month, published_columns(path))
        names = {c["name"]: c["published"] for c in columns.columns}
        found[which] = {
            "sha256": state[which],
            "columns": columns.action,
            **measure(settings, f"read_parquet('{path.as_posix()}')", names),
        }
    now, new = found["chosen"], found["waiting"]
    return {
        "month": month,
        "in_use": now,
        "new_file": new,
        "difference": {k: new[k] - now[k] for k in ["rows", *settings.money] if new[k] != now[k]},
    }
