"""Ask the publisher for missing months, by the rules in arrivals.py. One file at a time.

The AWS job follows the same rules. This is for a person catching up on their own computer.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from fixreferee import arrivals
from fixreferee.intake.settings import Settings
from fixreferee.intake.store import Store

Ask = Callable[[str, str], tuple[bytes, dict[str, Any]]]


def ask(url: str, method: str) -> tuple[bytes, dict[str, Any]]:
    if not url.startswith("https://"):
        raise ValueError(f"refusing a web address that is not https: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "fixreferee"}, method=method)  # noqa: S310
    with urllib.request.urlopen(request, timeout=300) as r:  # noqa: S310
        body, h = bytes(r.read()), r.headers
    return body, {"last_modified": h.get("Last-Modified", ""), "etag": h.get("ETag", ""),
                  "bytes": int(h.get("Content-Length") or len(body))}  # fmt: skip


def chosen_file(state: dict[str, Any]) -> dict[str, Any]:
    return dict(next(f for f in state["files"] if f["sha256"] == state["chosen"]))


def catch_up(
    settings: Settings,
    store: Store,
    today: date | None = None,
    get: Ask = ask,
    wait: Callable[[float], None] = time.sleep,
    say: Callable[[str], None] = print,
) -> bool:
    """True unless the publisher refused something that should have been there."""
    day = today or datetime.now(UTC).date()
    states = {m: s for m in store.months() if (s := store.state(m))["files"]}
    if not states:
        raise SystemExit("Add the files you already have first. This never downloads history.")
    requests = 0

    def pause() -> None:
        nonlocal requests
        if requests:
            wait(arrivals.PAUSE_SECONDS)
        requests += 1

    for month in arrivals.missing(states, day):
        pause()
        try:
            body, about = get(settings.url(month), "GET")
        except urllib.error.HTTPError as e:
            late = arrivals.is_late(month, day)
            say(f"{month}: not available (HTTP {e.code}){', and LATE' if late else ''}. Stopping.")
            return not late
        path = store.work(month) / settings.file_name(month)
        path.write_bytes(body)
        if len(body) != about["bytes"]:
            say(f"{month}: only part of the file arrived. Nothing was kept. Stopping.")
            return False
        say(f"{month}: {store.add(month, Path(path), about)}")
        path.unlink()
        states[month] = store.state(month)
    old = to_compare(states, day)
    return old is None or compare(settings, store, old, day, get, pause, say)


def to_compare(states: dict[str, dict[str, Any]], day: date) -> str | None:
    """Only a file with the publisher's own details can be compared."""
    asked = {m: s["compared"]["on"] for m, s in states.items() if "compared" in s}
    can = [m for m, s in states.items() if chosen_file(s).get("last_modified")]
    return arrivals.file_to_compare(can, asked, day)


def compare(
    settings: Settings,
    store: Store,
    month: str,
    day: date,
    get: Ask,
    pause: Callable[[], None],
    say: Callable[[str], None],
) -> bool:
    """False only if the publisher refused, which ends the run. Any other trouble doesn't."""
    state, on = store.state(month), {"on": day.isoformat()}
    pause()
    try:
        _, there = get(settings.url(month), "HEAD")
    except urllib.error.HTTPError as e:
        store.save(state | {"compared": {**on, "result": "refused"}})
        say(f"{month}: REFUSED (HTTP {e.code}). We hold this file. Stopping.")
        return False
    except OSError as e:
        store.save(state | {"compared": {**on, "result": "failed"}})
        say(f"{month}: could not be compared ({e}). Going on.")
        return True
    same = arrivals.same_file(chosen_file(state), there)
    result = "same" if same else "replaced"
    store.save(state | {"compared": {**on, "result": result, "now": there}})
    say(f"{month}: {'unchanged' if same else 'REPLACED by the publisher. See the runbook'}")
    return True
