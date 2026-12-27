"""Fetch named TLC files, one at a time, and stop at the first refusal.

Each file must match the checksum recorded in `results/phase0/source_manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

HOME = Path(__file__).resolve().parents[2]
MANIFEST = HOME / "results" / "phase0" / "source_manifest.json"
PAUSE_SECONDS = 20


def read(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "fixreferee"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=300) as r:  # noqa: S310
        return bytes(r.read())


def fetch(
    names: list[str],
    folder: Path,
    get: Callable[[str], bytes] = read,
    wait: Callable[[float], None] = time.sleep,
) -> None:
    known = {f["file"]: f for f in json.loads(MANIFEST.read_text("utf-8"))["files"]}
    folder.mkdir(parents=True, exist_ok=True)
    asked = False
    for name in names:
        want, path = known[name], folder / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == want["sha256"]:
            print(f"{name}: already here")
            continue
        if asked:
            wait(PAUSE_SECONDS)
        asked = True
        try:
            body = get(want["url"])
        except (urllib.error.URLError, TimeoutError) as e:
            sys.exit(f"{name}: refused or failed ({e}). Stopping, nothing else is requested.")
        if hashlib.sha256(body).hexdigest() != want["sha256"]:
            sys.exit(f"{name}: not the file recorded in the manifest. Stopping.")
        path.write_bytes(body)
        print(f"{name}: fetched")


if __name__ == "__main__":
    fetch(sys.argv[2:], Path(sys.argv[1]))
