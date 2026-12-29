"""Where files and records live, and how they get there without ever being half written.

raw/MONTH/CHECKSUM.parquet   the published file, never changed. A replaced month keeps both
clean/month=MONTH/           usable rows
quarantine/month=MONTH/      rows that can't be used, with reasons
reports/month=MONTH/         counts and charges
state/MONTH.json             what was fetched, chosen and built. Written last
work/                        anything unfinished. Safe to lose
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

HOME = Path("data/platform")
TABLES = {"clean": "clean", "quarantined": "quarantine", "report": "reports"}


class Bad(Exception):
    """A file that must not enter the platform."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def connect() -> duckdb.DuckDBPyConnection:
    memory = os.environ.get("PLATFORM_MEMORY", "700MB")
    return duckdb.connect(config={"threads": 3, "memory_limit": memory})


class Store:
    def __init__(self, dataset: str, home: Path = HOME) -> None:
        self.root = home / dataset

    def state(self, month: str) -> dict[str, Any]:
        path = self.root / "state" / f"{month}.json"
        if not path.exists():
            return {"month": month, "files": []}
        return dict(json.loads(path.read_text("utf-8")))

    def save(self, state: dict[str, Any]) -> None:
        path = self.root / "state" / f"{state['month']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(state, indent=1) + "\n", "utf-8", newline="\n")
        os.replace(part, path)

    def months(self) -> list[str]:
        return sorted(p.stem for p in (self.root / "state").glob("*.json"))

    def raw(self, month: str, sha: str) -> Path:
        return self.root / "raw" / month / f"{sha[:16]}.parquet"

    def table(self, name: str, month: str) -> Path:
        return self.root / TABLES[name] / f"month={month}" / "part.parquet"

    def work(self, month: str) -> Path:
        """An empty folder. Whatever an earlier run left there was never used."""
        path = self.root / "work" / month
        shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True)
        return path

    def add(self, month: str, file: Path, about: dict[str, Any] | None = None) -> str:
        """Take in a published file. Returns new, same, restored or replaced."""
        with file.open("rb") as f:
            start = f.read(4)
            f.seek(max(0, file.stat().st_size - 4))
            if start != b"PAR1" or f.read(4) != b"PAR1":
                raise Bad(f"{file.name} is incomplete: it does not start and end like Parquet")
        try:
            row = connect().execute("select count(*) from read_parquet(?)", [str(file)]).fetchone()
        except duckdb.Error as e:
            raise Bad(f"{file.name} can't be read: {str(e).splitlines()[0]}") from e
        if not row or not row[0]:
            raise Bad(f"{file.name} has no rows")
        sha, state = sha256(file), self.state(month)
        kept = self.raw(month, sha)
        known = any(f["sha256"] == sha for f in state["files"])
        if known and kept.exists() and sha256(kept) == sha:
            return "same"
        kept.parent.mkdir(parents=True, exist_ok=True)
        part = kept.with_suffix(".part")
        part.unlink(missing_ok=True)
        try:
            os.link(file, part)  # The same bytes on this disk, without a second copy.
        except OSError:
            shutil.copyfile(file, part)
        os.replace(part, kept)
        if known:
            return "restored"  # Our copy was lost or damaged, and this is the same file again.
        state["files"].append(
            {"sha256": sha, "file": file.name, "bytes": file.stat().st_size, "rows": int(row[0]),
             "added_at": now(), **(about or {})}
        )  # fmt: skip
        first = "chosen" not in state
        if first:
            state["chosen"] = sha
        else:
            state["waiting"] = sha  # A person decides. The chosen file stays in use.
        self.save(state)
        return "new" if first else "replaced"

    def choose(self, month: str, sha: str) -> None:
        """A person picks which published file to use. Both stay."""
        state = self.state(month)
        found = [f["sha256"] for f in state["files"] if f["sha256"].startswith(sha)]
        if len(found) != 1:
            raise SystemExit(f"{month} has {len(found)} files starting with {sha}")
        state["chosen"] = found[0]
        state.pop("waiting", None)
        state.setdefault("choices", []).append({"sha256": found[0], "at": now()})
        self.save(state)
