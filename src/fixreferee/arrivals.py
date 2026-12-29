"""When may the job ask TLC for something, and what? Used by the AWS job and on this computer.

The rules, in order:
1. A saved month with no verdict is finished first. TLC isn't asked.
2. Once a calendar month, ask whether one saved file has changed. No download.
3. Ask for the oldest missing month. If it comes, do the next one, until nothing is missing.
4. The first refusal ends the run. TLC gives the same answer for "not published yet", so rule 2 has
   to come before rule 3: after a refusal nothing else may be asked.

Only the standard library is used, because this file also goes into the Lambda container.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta

PAUSE_SECONDS = 60  # Between two requests to TLC.
TOO_SOON_DAYS = 14  # After the month ends. No file since 2024 came sooner, so don't ask yet.
LATE_AFTER_DAYS = 60  # After the month ends. Earlier than this, a missing file is normal.
RECHECK_NEWEST = 12  # Only the newest files are compared again, one a month, in turn.


def month_after(month: str) -> str:
    year, number = (int(x) for x in month.split("-"))
    return f"{year + number // 12}-{number % 12 + 1:02d}"


def month_ended(month: str) -> date:
    """The first day after the month."""
    return date.fromisoformat(f"{month_after(month)}-01")


def missing(held: Iterable[str], today: date) -> list[str]:
    """Months to ask for, oldest first: gaps, then months since the newest one that may be out."""
    have = set(held)
    out, month = [], min(have)
    while month_ended(month) + timedelta(TOO_SOON_DAYS) <= today:
        if month not in have:
            out.append(month)
        month = month_after(month)
    return out


def is_late(month: str, today: date) -> bool:
    return (today - month_ended(month)).days > LATE_AFTER_DAYS


def file_to_compare(held: Iterable[str], asked: Mapping[str, str], today: date) -> str | None:
    """The saved month to ask TLC about, or None if this calendar month's request is used up."""
    if any(day[:7] == today.isoformat()[:7] for day in asked.values()):
        return None
    newest = sorted(held)[-RECHECK_NEWEST:]
    return min(newest, key=lambda m: (asked.get(m, ""), m))


def same_file(saved: Mapping[str, object], now: Mapping[str, object]) -> bool:
    """The file's own tag decides. Without one on both sides, its date and size must both match."""
    if saved.get("etag") and now.get("etag"):
        return saved["etag"] == now["etag"]
    return all(
        saved.get(k) and str(saved[k]) == str(now.get(k)) for k in ("last_modified", "bytes")
    )
