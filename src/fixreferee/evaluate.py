"""Compare the referee and dbt tests with the labels. This is the only file that reads both."""

from __future__ import annotations

import json
from math import comb
from pathlib import Path
from typing import Any

from fixreferee.audit.changes import GROUPS

SYSTEMS = ["dbt tests", "dbt tests + total test", "FixReferee"]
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


def main() -> None:
    def load(p: str) -> Any:
        return json.loads(Path(p).read_text("utf-8"))

    labels = {
        f"{d['change']}_{d['model'].replace('/', '_')}_{d['try']}": d
        for d in load("results/fixes/labels_v2.json")
    }
    judged, dbt = load("results/referee/verdicts.json"), load("results/referee/dbt.json")
    group = {i: g for g, ids in GROUPS.items() for i in ids}
    rows = [
        {
            "fix": k,
            "group": group[k[:3]],
            "label": d["label"],
            "dbt tests": dbt[k]["ordinary"],
            "dbt tests + total test": dbt[k]["with_total_test"],
            "FixReferee": judged[k]["verdict"],
            "why": [x["check"] for x in judged[k]["reject"] + judged[k]["human"]],
        }
        for k, d in labels.items()
        if d["label"] != "incomplete"
    ]
    out = {
        "note": "Tuning set: the referee was built while these labels were known to its builder. "
        "Fixes within a group are not independent, so read the group rows first.",
        "systems": {s: summarise(rows, s) for s in SYSTEMS},
        "fixes": rows,
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out["systems"], indent=1))
    for r in rows:
        print(r["fix"], r["label"], *(r[s] for s in SYSTEMS), r["why"])


if __name__ == "__main__":
    main()
