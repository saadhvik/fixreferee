"""python -m fixreferee.intake COMMAND DATASET [...]

  add DATASET FILES            take in files already on this computer
  fetch DATASET                ask the publisher for missing months, politely
  rebuild DATASET [FROM TO]    build every month that needs it, or continue a stopped run
  status DATASET               are the service targets met?
  moved DATASET MONTH          what would a replaced file change?
  choose DATASET MONTH SHA     a person picks which published file to use

docs/runbook.md explains when to use each one.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from fixreferee.arrivals import month_after
from fixreferee.intake.build import rebuild
from fixreferee.intake.fetch import catch_up
from fixreferee.intake.look import moved, status
from fixreferee.intake.settings import read
from fixreferee.intake.store import Bad, Store


def months(first: str, last: str) -> list[str]:
    out = [first]
    while out[-1] < last:
        out.append(month_after(out[-1]))
    return out


def main(args: list[str]) -> int:
    if len(args) < 2:
        print(__doc__)
        return 2
    command, name, *rest = args
    settings, store = read(name), Store(name)
    if command == "add":
        bad = 0
        for path in map(Path, rest):
            month = settings.month_of(path.name)
            try:
                print(f"{month}: {store.add(month, path)}")
            except Bad as e:
                bad = 1
                print(f"{month}: REFUSED. {e}")
        return bad
    if command == "rebuild":
        wanted = months(rest[0], rest[-1]) if rest else store.months()
        found = rebuild(settings, store, wanted)
        return int(any(v not in ("built", "already built") for v in found.values()))
    if command == "fetch":
        return int(not catch_up(settings, store))
    if command == "status":
        found_now = status(settings, store, datetime.now(UTC).date())
        print(json.dumps(found_now, indent=1))
        return int(not all(t["met"] for t in found_now["targets"].values()))
    if command == "moved":
        print(json.dumps(moved(settings, store, rest[0]), indent=1))
        return 0
    if command == "choose":
        store.choose(rest[0], rest[1])
        print(f"{rest[0]}: now uses {rest[1]}. Run rebuild to update its tables.")
        return 0
    print(f"Unknown command: {command}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
