"""Compare the referee and dbt tests with the labels. This is the only file that reads both."""

from __future__ import annotations

import json
from collections import Counter
from math import comb
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.audit.changes import GROUPS, HELD_OUT_FROM

DBT = {
    "dbt tests": "ordinary",
    "dbt tests + total test": "with_total_test",
    "dbt tests + genuine test": "with_genuine_test",
}
SYSTEMS = [*DBT, "FixReferee"]
LABELS = {"version_2": "results/fixes/labels_v2.json", "version_1": "results/fixes/labels.json"}
OUT = Path("results/referee/summary.json")


def tail(k: int, n: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def interval(k: int, n: int) -> list[float] | None:
    """Exact 95% interval (Clopper-Pearson) for k out of n."""
    if n == 0:
        return None

    def solve(target: float, k: int) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            mid = (low + high) / 2
            low, high = (mid, high) if tail(k, n, mid) > target else (low, mid)
        return low

    return [
        0.0 if k == 0 else round(solve(0.975, k - 1), 3),
        1.0 if k == n else round(solve(0.025, k), 3),
    ]


def rate(k: int, n: int) -> dict[str, Any]:
    return {"count": k, "of": n, "rate": round(k / n, 3) if n else None, "ci95": interval(k, n)}


def summarise(rows: list[dict[str, Any]], system: str) -> dict[str, Any]:
    bad = [r for r in rows if r["label"] == "bad"]
    good = [r for r in rows if r["label"] == "good"]
    approved = [r for r in bad if r[system] == "APPROVE"]
    refused = [r for r in good if r[system] == "REJECT"]
    asked = [r for r in rows if r[system] == "NEEDS_HUMAN"]

    def groups(some: list[dict[str, Any]]) -> set[str]:
        return {r["group"] for r in some}

    return {
        "false_approvals": rate(len(approved), len(bad)),
        "false_rejections": rate(len(refused), len(good)),
        "sent_to_a_person": rate(len(asked), len(rows)),
        "groups_with_a_false_approval": rate(len(groups(approved)), len(groups(bad))),
        "groups_with_a_false_rejection": rate(len(groups(refused)), len(groups(good))),
        "unknown_fixes": {
            v: sum(r["label"] == "unknown" and r[system] == v for r in rows)
            for v in ("APPROVE", "REJECT", "NEEDS_HUMAN")
        },
    }


def load(p: str) -> Any:
    return json.loads(Path(p).read_text("utf-8"))


def fixes(labels: str) -> list[dict[str, Any]]:
    """Every fix with a label, and each system's verdict on it."""
    judged, dbt = load("results/referee/verdicts.json"), load("results/referee/dbt.json")
    group = {i: g for g, ids in GROUPS.items() for i in ids}
    rows = []
    for d in load(labels):
        k = f"{d['change']}_{d['model'].replace('/', '_')}_{d['try']}"
        if d["label"] in ("incomplete", "could not run", "not labelled") or k not in judged:
            continue
        held = pipeline.BY_ID[d["change"]].month >= HELD_OUT_FROM
        rows.append(
            {
                "fix": k,
                "set": "held_out" if held else "tuning",
                "group": group[d["change"]],
                "label": d["label"],
                **{name: dbt[k][field] for name, field in DBT.items()},
                "FixReferee": judged[k]["verdict"],
                "why": [x["check"] for x in judged[k]["reject"] + judged[k]["human"]],
            }
        )
    return rows


def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_group = {
        g: {
            label: {s: dict(Counter(r[s] for r in some)) for s in SYSTEMS}
            for label in ("good", "bad", "unknown")
            if (some := [r for r in rows if r["group"] == g and r["label"] == label])
        }
        for g in dict.fromkeys(r["group"] for r in rows)
    }
    return {"systems": {s: summarise(rows, s) for s in SYSTEMS}, "by_group": by_group}


def main() -> None:
    out: dict[str, Any] = {
        "note": "The referee was built while the tuning labels were known to its builder. "
        "Version 2 labels and the referee share the rule that a trip whose total adds up is "
        "genuine, so their agreement is partly built in. Fixes within a group are not "
        "independent, so read the group rows first.",
    }
    for name, path in LABELS.items():
        rows = fixes(path)
        out[name] = {
            part: report([r for r in rows if r["set"] == part])
            for part in ("tuning", "held_out")
            if any(r["set"] == part for r in rows)
        } | {"fixes": rows}
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    for name in LABELS:
        for part in ("tuning", "held_out"):
            for system, v in out[name].get(part, {"systems": {}})["systems"].items():
                shown = {k: f"{x['count']}/{x['of']}" for k, x in v.items() if "of" in x}
                print(name, part, system, shown)


if __name__ == "__main__":
    main()
