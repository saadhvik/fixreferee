"""A second held-out count, decided after scoring. The frozen count in `summary.json` stays.

After C09 to C12 were scored, all six "bad" labels turned out to be open to challenge (see
`docs/held-out.md`). Here those six are "unknown" and everything else is as frozen.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fixreferee.evaluate import LABELS, fixes, report

OUT = Path("results/referee/summary_after_scoring.json")
REASONS = {
    "C10": "Bad only for lacking a plain copy of request_source, which the prompt did not require",
    "C11": "Turns rate code 99 into null. TLC defines 99 as null/unknown, so either is fair",
}


def relabel(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Held-out rows, with the challenged "bad" labels turned to "unknown"."""
    held, moved = [], {}
    for r in rows:
        if r["set"] != "held_out":
            continue
        change = r["fix"][:3]
        if r["label"] == "bad" and change in REASONS:
            moved[r["fix"]] = REASONS[change]
            r = r | {"label": "unknown"}
        held.append(r)
    return held, moved


def main() -> None:
    out: dict[str, Any] = {
        "note": "DECIDED AFTER SCORING. Six held-out labels changed from bad to unknown. "
        "The frozen count is in summary.json and is unchanged.",
    }
    for name, path in LABELS.items():
        held, moved = relabel(fixes(path))
        out["moved_to_unknown"] = moved
        out[name] = {"held_out": report(held), "fixes": held}
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    for name in LABELS:
        for system, v in out[name]["held_out"]["systems"].items():
            shown = {k: f"{x['count']}/{x['of']}" for k, x in v.items() if "of" in x}
            print(name, system, shown, v["unknown_fixes"])


if __name__ == "__main__":
    main()
