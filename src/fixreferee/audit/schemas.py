"""Read the schema of every monthly file and list each change between consecutive months."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from fixreferee.audit.download import RAW

OUT = Path("results/phase0")
Columns = list[tuple[str, str]]


def diff(old: Columns, new: Columns) -> list[dict[str, str]]:
    """Describe how one month's columns differ from the month before."""
    a, b = dict(old), dict(new)
    by_lower = {c.lower(): c for c in a}
    changes: list[dict[str, str]] = []
    matched: set[str] = set()
    for name, typ in b.items():
        prior = name if name in a else by_lower.get(name.lower())
        if prior is None:
            changes.append({"kind": "added", "column": name, "to": typ})
            continue
        matched.add(prior)
        if prior != name:
            changes.append({"kind": "recased", "column": name, "from": prior, "to": name})
        if a[prior] != typ:
            changes.append({"kind": "retyped", "column": name, "from": a[prior], "to": typ})
    changes += [{"kind": "removed", "column": c, "from": a[c]} for c in a if c not in matched]
    before = [c.lower() for c in a if c in matched]
    after = [c.lower() for c in b if c.lower() in before]
    if before != after:
        changes.append({"kind": "reordered", "column": "*"})
    return changes


def read(path: Path) -> dict[str, Any]:
    f = pq.ParquetFile(path)
    return {
        "columns": [(c.name, str(c.type)) for c in f.schema_arrow],
        "rows": f.metadata.num_rows,
        "row_groups": f.metadata.num_row_groups,
        "writer": f.metadata.created_by,
    }


def main() -> None:
    schemas: dict[str, dict[str, Any]] = {}
    events: list[dict[str, str]] = []
    for taxi in ("yellow", "green"):
        months = {p.stem[-7:]: read(p) for p in sorted(RAW.glob(f"{taxi}_tripdata_*.parquet"))}
        schemas[taxi] = months
        keys = list(months)
        for prev, cur in zip(keys, keys[1:], strict=False):
            for c in diff(months[prev]["columns"], months[cur]["columns"]):
                events.append({"taxi": taxi, "month": cur, "previous_month": prev, **c})
            if months[prev]["writer"] != months[cur]["writer"]:
                events.append(
                    {
                        "taxi": taxi,
                        "month": cur,
                        "previous_month": prev,
                        "kind": "writer_changed",
                        "column": "*",
                        "from": months[prev]["writer"],
                        "to": months[cur]["writer"],
                    }
                )
    (OUT / "schemas.json").write_text(json.dumps(schemas, indent=1) + "\n")
    (OUT / "schema_changes.json").write_text(json.dumps(events, indent=1) + "\n")
    for t, m in schemas.items():
        print(t, len(m), "files", sum(v["rows"] for v in m.values()), "rows")
    for e in events:
        print(e["taxi"], e["month"], e["kind"], e["column"], e.get("from", ""), "->", e.get("to"))


if __name__ == "__main__":
    main()
