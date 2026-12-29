"""Once a day: has the weekly check gone quiet? It is a separate step, so it can tell.

It emails me if no run has succeeded for 8 days, every day until one does. On the 1st of the month
it sends one short email if all is well. If that email doesn't come, the watcher itself is broken.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any

QUIET = timedelta(days=8)


def say(last: datetime | None, now: datetime) -> tuple[str, str] | None:
    """The subject and message to send, or None."""
    if last is None:
        return ("FixReferee: ALERT, no successful run",
                "AWS has no record of a successful run. See docs/runbook.md.")  # fmt: skip
    when = f"{last.day} {last:%B %Y}"
    if now - last > QUIET:
        return ("FixReferee: ALERT, the weekly check has gone quiet",
                f"The last successful run was on {when}, {(now - last).days} days ago. "
                "It should run every Monday. See docs/runbook.md.")  # fmt: skip
    if now.day == 1:
        return ("FixReferee: still running",
                f"The weekly check is healthy. Its last successful run was on {when}. If this "
                "email doesn't come on the 1st of a month, something is wrong.")  # fmt: skip
    return None


def watch(event: dict[str, Any], context: object) -> dict[str, Any]:
    import boto3

    now = datetime.now(UTC)
    try:
        # Newest first, so the first one is the latest success.
        found = boto3.client("stepfunctions").list_executions(
            stateMachineArn=os.environ["JOB"], statusFilter="SUCCEEDED", maxResults=1
        )["executions"]
        message = say(found[0]["stopDate"] if found else None, now)
    except Exception as e:
        message = (
            "FixReferee: ALERT, the watcher could not look",
            f"{type(e).__name__}: {e}"[:500],
        )
    if message:
        boto3.client("sns").publish(
            TopicArn=os.environ["TOPIC"], Subject=message[0], Message=message[1]
        )
    return {"sent": message[0] if message else None}
