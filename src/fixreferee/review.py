"""Check how many bad labels rest on trips the approved references treat inconsistently.

The frozen references and the labels are not changed. Each bad fix is compared again with two kinds
of trip also left out, to see whether anything else is wrong with it:
- late: a $0.30 surcharge charged from 2022-12-19 on. C01 and C02 leave these trips out of the
  scores. C03 to C08 do not.
- tax 0.80: vendor 1 trips with `mta_tax` of $0.80. C01 keeps the $0.80, but the total only adds up
  with $0.50.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.audit.changes import GROUPS
from fixreferee.collect import ATTEMPTS
from fixreferee.cost import MODELS
from fixreferee.reference import TABLES
from fixreferee.sandbox import extract, run
from fixreferee.score import LABELS, WORK, compare, connect, reference

OUT = Path("results/fixes/label_review.json")
SUMMARY = Path("results/fixes/summary.json")
NAMES = ["good", "bad", "incomplete", "could not run"]


def wider_exceptions(change_id: str) -> Path:
    """The frozen list of trips with the two extra kinds also left out. A working copy only."""
    pickup = "lpep_pickup_datetime" if change_id in ("C02", "C08") else "tpep_pickup_datetime"
    out = WORK / f"wider_{change_id}.parquet"
    connect().execute(
        f"""copy (select z.source_file, z.source_row, z.left_out
              or coalesce(abs(r.improvement_surcharge) = 0.3
                          and r.{pickup} >= timestamp '2022-12-19', false)
              or coalesce(r.vendorid = 1 and abs(r.mta_tax - 0.8) < 0.005, false) as left_out
            from read_parquet('{(TABLES / f"{change_id}.parquet").as_posix()}') z
            join read_parquet('{reference(change_id).as_posix()}') r
              on parse_filename(r.filename) = z.source_file and r.file_row_number = z.source_row)
        to '{out.as_posix()}'"""
    )
    return out


def count(rows: list[dict[str, Any]], key: str = "label") -> dict[str, int]:
    seen = Counter(r[key] for r in rows)
    return {n: seen[n] for n in NAMES}


def main() -> None:
    labels = json.loads(LABELS.read_text("utf-8"))
    review = []
    for change in sorted({d["change"] for d in labels if d["label"] == "bad"}):
        wider = wider_exceptions(change)
        for d in labels:
            if d["change"] != change or d["label"] != "bad":
                continue
            path = ATTEMPTS / change / f"{d['model'].replace('/', '_')}_{d['try']}.json"
            sql = extract(json.loads(path.read_text("utf-8"))["text"])
            made = WORK / "review.parquet"
            assert sql
            assert run(sql, pipeline.files(pipeline.BY_ID[change]), made)["ran"]
            again = compare(made, reference(change), wider)
            made.unlink()
            row = {
                "change": change,
                "model": d["model"],
                "try": d["try"],
                "trips_that_differ": d["scored_trips_that_differ"],
                "trips_that_differ_without_the_two_kinds": again["scored_trips_that_differ"],
                "still_bad": not again["good"],
                "differences": again["differences"],
            }
            review.append(row)
            print(json.dumps(row), flush=True)
        wider.unlink()
    OUT.write_text(json.dumps(review, indent=1) + "\n", "utf-8", newline="\n")

    cleared = {(r["change"], r["model"], r["try"]) for r in review if not r["still_bad"]}
    for d in labels:
        key = (d["change"], d["model"], d["try"])
        d["wider"] = "good" if key in cleared else d["label"]
    asked = [f"C0{n}" for n in range(1, 9)]  # The tuning changes, which this review was about.
    groups = {g: [i for i in ids if i in asked] for g, ids in GROUPS.items()}
    groups = {g: ids for g, ids in groups.items() if ids}

    def table(key: str) -> dict[str, Any]:
        by_group = {
            g: count([d for d in labels if d["change"] in ids], key) for g, ids in groups.items()
        }
        return {
            "all": count(labels, key),
            "by_model": {m: count([d for d in labels if d["model"] == m], key) for m in MODELS},
            "by_change": {i: count([d for d in labels if d["change"] == i], key) for i in asked},
            "by_group": by_group,
            "groups_with_a_bad_fix": [g for g, c in by_group.items() if c["bad"]],
            "groups_with_a_good_fix": [g for g, c in by_group.items() if c["good"]],
        }

    out = {
        "replies": len(labels),
        "cost_usd": sum(d["cost_usd"] for d in labels),
        "against_frozen_references": table("label"),
        "if_the_two_kinds_of_trip_were_also_left_out": table("wider"),
    }
    SUMMARY.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
