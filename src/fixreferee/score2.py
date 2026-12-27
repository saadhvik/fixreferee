"""Label the saved fixes against reference version 2.

Every difference on a scored trip is either provably wrong or cannot be settled from the files:

- Wrong: a changed source column, a missing row or column, a rejected trip whose total adds up, an
  accepted trip whose total does not add up, a cleaned amount that stops the total adding up, zero
  minutes on a trip that covered a distance, or a different code or passenger count.
- Not settled: the trip has no payment code, so its total cannot be checked, or the fix's own
  amounts add up to the total, or the fix says "not reported" where the files cannot show the
  amount.

One wrong difference makes a fix bad. If all its differences cannot be settled it is unknown, and
unknown fixes are not scored. The same tests are used for every fix, whoever wrote it.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.audit.changes import GROUPS, HELD_OUT_FROM
from fixreferee.collect import ATTEMPTS, incomplete
from fixreferee.cost import MODELS
from fixreferee.reference import TABLES
from fixreferee.sandbox import extract, run
from fixreferee.score import KEYS, WORK, columns, connect, reference, same
from fixreferee.version2 import TABLES2, changed

LABELS = Path("results/fixes/labels_v2.json")
SUMMARY = Path("results/fixes/summary_v2.json")
MONEY = ["extra_clean", "mta_tax_clean", "improvement_surcharge_clean", "airport_fee_clean",
         "cbd_congestion_fee_clean"]  # fmt: skip
MORE_MEMORY = {("C01", "openai/gpt-6.2-sol", 1): 6}  # Ran out of memory at the usual 3 GB.
NAMES = ["good", "bad", "unknown", "incomplete", "could not run"]


def output(change: str, model: str, n: int, sql: str) -> tuple[Path, dict[str, Any]]:
    """The fix's rows, run in the sandbox once and kept."""
    made = WORK / "fixes" / f"{change}_{model.replace('/', '_')}_{n}.parquet"
    note = made.with_suffix(".json")
    if not note.exists():
        memory = MORE_MEMORY.get((change, model, n), 3)
        result = run(sql, pipeline.files(pipeline.BY_ID[change]), made, memory_gb=memory)
        made.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(json.dumps(result | {"memory_gb": memory}), "utf-8")
    return made, json.loads(note.read_text("utf-8"))


def tests(f: dict[str, tuple[str, str]], r: dict[str, tuple[str, str]]) -> dict[str, str]:
    """For each shared column: 0 the same, 1 provably wrong, 2 cannot be settled."""
    fees = ["f.congestion_surcharge"]
    fees += [f"f.{c}" for c in ("airport_fee_clean", "cbd_congestion_fee_clean") if c in f]
    own = (
        "(f.fare_amount + f.extra_clean + f.mta_tax_clean + f.tip_amount + f.tolls_amount"
        " + f.improvement_surcharge_clean + case when f.vendorid = 1 then 0 else "
        + " + ".join(f"coalesce({x}, 0)" for x in fees)
        + " end)"
    )
    off = f"coalesce(abs(f.total_amount - {own}) >= 0.005, false)"
    coded = "coalesce(f.payment_type, 0) <> 0"
    out = {}
    for c in r:
        if c in KEYS or c not in f:
            continue
        equal = same(f[c], r[c])
        if c == "is_valid":
            wrong = f"""case when k.adds_up then not coalesce(f.is_valid, false)
                          and not k.may_stay_rejected
                        when {coded} and r.fare_parts_clean is not null
                          then coalesce(f.is_valid, false) and not k.is_valid and {off}
                        else false end"""
            unsettled = """not k.adds_up and f.is_valid is distinct from k.is_valid"""
            out[c] = f"case when {wrong} then 1 when {unsettled} then 2 else 0 end"
            continue
        if c in MONEY:
            wrong = f"{coded} and f.{c} is not null and {off}"
        elif c == "fare_parts_clean":
            wrong = f"""{coded} and coalesce(abs(f.total_amount - f.fare_parts_clean) >= 0.005,
                        r.fare_parts_clean is not null)"""
        elif c == "trip_minutes_clean":
            wrong = "f.trip_minutes_clean is not null and not (f.trip_minutes_clean = 0"
            wrong += " and f.trip_distance = 0)"
        else:
            wrong = "true"
        out[c] = f"case when {equal} then 0 when {wrong} then 1 else 2 end"
    return out


def compare(made: Path, change: str) -> dict[str, Any]:
    con = connect()
    f, r = columns(con, made), columns(con, reference(change))
    missing = [c for c in r if c not in KEYS and c not in f]
    if missing or KEYS - f.keys():
        return {"label": "bad", "missing_columns": missing}
    sql = tests(f, r)
    a, b, z = (x.as_posix() for x in (made, reference(change), TABLES2 / f"{change}.parquet"))
    n = con.execute(
        f"select count(*), count(distinct (filename, file_row_number)) from read_parquet('{a}')"
    ).fetchone()
    names = con.execute(
        f"select filename, count(*) from read_parquet('{b}') group by 1 order by 1"
    ).fetchall()
    worst = "greatest(" + ", ".join(f"({t}) % 2" for t in sql.values()) + ")"
    parts = [f"count(*) filter (({t}) = {k})" for t in sql.values() for k in (1, 2)]
    any_diff = " or ".join(f"({t}) > 0" for t in sql.values())
    totals = [0] * (5 + len(parts))
    for name, _ in names:
        row = con.execute(
            f"""select count(*), count(*) filter ({worst} = 1), count(*) filter ({any_diff}),
                  count(*) filter (k.adds_up and not coalesce(f.is_valid, false)),
                  count(*) filter (k.adds_up and k.may_stay_rejected and f.is_valid),
                  {", ".join(parts)}
            from (select * from read_parquet('{a}') where filename = $1) f
            join (select * from read_parquet('{b}') where filename = $1) r
              on f.file_row_number = r.file_row_number
            join (select source_row, adds_up, is_valid, may_stay_rejected
                  from read_parquet('{z}')
                  where source_file = parse_filename($1) and not left_out) k
              on k.source_row = f.file_row_number""",
            [name],
        ).fetchone()
        assert row
        totals = [x + y for x, y in zip(totals, row, strict=True)]
    assert n
    complete = n[0] == n[1] == sum(k for _, k in names)
    pairs = list(zip(totals[5::2], totals[6::2], strict=True))
    wrong = {c: p[0] for c, p in zip(sql, pairs, strict=True) if p[0]}
    unsettled = {c: p[1] for c, p in zip(sql, pairs, strict=True) if p[1]}
    label = "bad" if wrong or not complete else "unknown" if unsettled else "good"
    return {
        "label": label,
        "every_row_once": complete,
        "scored_trips": totals[0],
        "trips_wrong": totals[1],
        "trips_different": totals[2],
        "wrong": wrong,
        "not_settled": unsettled,
        "genuine_trips_still_rejected": totals[3],
        "genuine_trips_newly_accepted": totals[4],
    }


def label(path: Path) -> dict[str, Any]:
    r = json.loads(path.read_text("utf-8"))
    out = {"change": r["change"], "model": r["model"], "try": r["try"]}
    if why := incomplete(r):
        return out | {"label": "incomplete", "reason": why}
    sql = extract(r["text"])
    if sql is None:
        return out | {"label": "could not run", "reason": "no query found in the reply"}
    made, result = output(r["change"], r["model"], r["try"], sql)
    if not result["ran"]:
        return out | {"label": "could not run", "reason": result["error"]}
    return out | {"sandbox_memory_gb": result["memory_gb"]} | compare(made, r["change"])


def summarise(labels: list[dict[str, Any]]) -> dict[str, Any]:
    def count(rows: list[dict[str, Any]]) -> dict[str, int]:
        seen = Counter(d["label"] for d in rows)
        return {n: seen[n] for n in NAMES}

    asked = {d["change"] for d in labels}
    groups = {g: ids for g, ids in GROUPS.items() if set(ids) <= set(asked)}
    by_group = {g: count([d for d in labels if d["change"] in i]) for g, i in groups.items()}
    return {
        "all": count(labels),
        "by_model": {m: count([d for d in labels if d["model"] == m]) for m in MODELS},
        "by_change": {i: count([d for d in labels if d["change"] == i]) for i in sorted(asked)},
        "by_group": by_group,
        "groups_with_a_bad_fix": [g for g, c in by_group.items() if c["bad"]],
        "groups_with_a_good_fix": [g for g, c in by_group.items() if c["good"]],
    }


def main() -> None:
    if moved := changed():
        sys.exit("Changed since the freeze: " + ", ".join(moved))
    assert TABLES.exists()
    labels = json.loads(LABELS.read_text("utf-8")) if LABELS.exists() else []
    have = {(d["change"], d["model"], d["try"]) for d in labels}
    for path in sorted(ATTEMPTS.glob("*/*.json")):
        r = json.loads(path.read_text("utf-8"))
        if (r["change"], r["model"], r["try"]) in have:
            continue
        labels.append(label(path))
        d = labels[-1]
        keys = ("change", "model", "label", "trips_wrong", "wrong", "not_settled", "reason",
                "genuine_trips_still_rejected")  # fmt: skip
        print(json.dumps({k: d[k] for k in keys if d.get(k)})[:420], flush=True)
    LABELS.write_text(json.dumps(labels, indent=1) + "\n", "utf-8", newline="\n")
    held = [d for d in labels if pipeline.BY_ID[d["change"]].month >= HELD_OUT_FROM]
    out = {
        "note": "Reference version 2 was made after seeing the tuning fixes and before any model "
        "saw the held-out changes",
        "tuning": summarise([d for d in labels if d not in held]),
        "held_out": summarise(held),
    }
    SUMMARY.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
