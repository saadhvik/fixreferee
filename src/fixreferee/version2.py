"""Reference version 2: one rule for all 12 changes.

Made on 2026-12-26, AFTER seeing the first fixes for C01 to C08 and before any model saw C09 to
C12. Version 1 is kept as it was.

The rule: if a trip's total adds up from its parts, the trip is genuine and rejecting it is wrong.
If the files cannot settle it, the trip is left out. Settled per trip like this:

1. The total adds up: genuine, even with a late $0.30 surcharge or another unusual amount.
2. Late $0.30 surcharge and the total does not add up, or cannot be checked: left out.
3. Vendor 1 `mta_tax` of $0.80: left out.
4. Any other trip version 1 left out: still left out, unless its total adds up.
5. All other trips are as in version 1.

A total "cannot be checked" when the trip has no payment code, because its fees may be missing.

One allowance: the models were told to leave failures that already happened before the change. So
a fix may accept or leave a genuine trip that the query it was given rejects, and version 1
rejects too. These trips are marked `may_stay_rejected`. It never covers an amount the change
introduced: in C01, a trip charged the new $1.00 before the official date is genuine, and
rejecting it is wrong. A lone $5.00 airport fee in C09 is not what that change is about, so it is
covered.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.freeze import rows_fingerprint, sha256
from fixreferee.reference import TABLES
from fixreferee.sandbox import run
from fixreferee.score import WORK, connect, reference

TABLES2 = Path("data/reference_v2")
OUT = Path("results/reference_v2")
RECORD = OUT / "frozen.json"


def given(change_id: str) -> Path:
    """The output of the query the models were given, run in the sandbox once."""
    out = WORK / "given" / f"{change_id}.parquet"
    if not out.exists():
        c = pipeline.BY_ID[change_id]
        sql = pipeline.render(c.taxi, pipeline.before(change_id))
        result = run(sql, pipeline.files(c), out)
        if not result["ran"]:
            raise RuntimeError(result["error"])
    return out


def build(change_id: str) -> dict[str, Any]:
    c = pipeline.BY_ID[change_id]
    pickup = "tpep_pickup_datetime" if c.taxi == "yellow" else "lpep_pickup_datetime"
    old = pipeline.checks(c.taxi, pipeline.before(change_id))
    new = pipeline.checks(c.taxi, pipeline.after(change_id))
    rewritten = [f"coalesce({sql}, true)" for name, sql in new.items() if old.get(name) != sql]
    fee = "coalesce(abs(airport_fee), 0)" if c.taxi == "yellow" else "0"
    con = connect()
    out = TABLES2 / f"{change_id}.parquet"
    con.execute(
        f"""copy (
          with t as (
            select z.* exclude (is_valid, left_out), z.is_valid as v1_is_valid,
              z.left_out as v1_left_out, g.is_valid as given_is_valid,
              coalesce(abs(r.total_amount - r.fare_parts_clean) < 0.005, false) as adds_up,
              abs(r.improvement_surcharge) = 0.3
                and r.{pickup} >= timestamp '2022-12-19' as late_030,
              r.other_checks_reject_it, r.amounts,
              r.vendorid = 1 and abs(r.mta_tax - 0.8) < 0.005 as tax_080
            from read_parquet('{(TABLES / f"{change_id}.parquet").as_posix()}') z
            join (select *, {" and ".join(rewritten) or "true"} as other_checks_reject_it,
                    concat_ws('|', abs(improvement_surcharge), {fee}) as amounts
                  from read_parquet('{reference(change_id).as_posix()}')) r
              on parse_filename(r.filename) = z.source_file and r.file_row_number = z.source_row
            join read_parquet('{given(change_id).as_posix()}') g
              on parse_filename(g.filename) = z.source_file and g.file_row_number = z.source_row)
          select * exclude (late_030, tax_080, other_checks_reject_it, amounts),
            adds_up or v1_is_valid as is_valid,
            case when tax_080 then 'tax of $0.80'
              when adds_up then null
              when late_030 then 'late $0.30, total not shown to add up'
              when v1_left_out then 'left out in version 1' end as why_left_out,
            coalesce(why_left_out is not null, false) as left_out,
            coalesce(adds_up and not v1_is_valid and not given_is_valid
              and (other_checks_reject_it or amounts not in (
                select amounts from t where v1_is_valid and not given_is_valid)), false)
              as may_stay_rejected
          from t) to '{out.as_posix()}' (compression zstd)"""
    )
    names = ["trips", "v1_left_out", "v2_left_out", "put_back", "newly_left_out",
             "genuine_but_rejected_by_v1", "of_these_may_stay_rejected"]  # fmt: skip
    row = con.execute(
        f"""select count(*), count(*) filter (v1_left_out), count(*) filter (left_out),
              count(*) filter (v1_left_out and not left_out),
              count(*) filter (left_out and not v1_left_out),
              count(*) filter (is_valid and not v1_is_valid and not left_out),
              count(*) filter (may_stay_rejected and not left_out)
            from read_parquet('{out.as_posix()}')"""
    ).fetchone()
    why = con.execute(
        f"select why_left_out, count(*) from read_parquet('{out.as_posix()}') where left_out "
        "group by 1 order by 1"
    ).fetchall()
    return {"change": change_id, **dict(zip(names, row or (), strict=True)), "why": dict(why)}


def files() -> list[Path]:
    return sorted([*TABLES2.glob("*.parquet"), OUT / "summary.json", OUT / "exceptions.parquet"])


def changed() -> list[str]:
    record = json.loads(RECORD.read_text("utf-8"))["sha256"]
    return [f for f, h in record.items() if not Path(f).exists() or sha256(Path(f)) != h]


def main() -> None:
    if RECORD.exists():
        bad = changed()
        sys.exit(f"Changed since the freeze: {bad}" if bad else 0)
    TABLES2.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in pipeline.ORDER:
        rows.append(build(i))
        print(json.dumps(rows[-1]), flush=True)
    (OUT / "summary.json").write_text(json.dumps(rows, indent=1) + "\n", "utf-8", newline="\n")
    connect().execute(
        f"""copy (select parse_filename(filename)[:3] as change_id, source_file, source_row,
              why_left_out from read_parquet('{TABLES2.as_posix()}/*.parquet', filename = true,
              union_by_name = true) where left_out order by all)
        to '{(OUT / "exceptions.parquet").as_posix()}' (compression zstd)"""
    )
    record = {
        "frozen": datetime.now(UTC).isoformat(timespec="seconds"),
        "note": "Made after seeing the first fixes for C01 to C08, before any model saw C09 to C12",
        "sha256": {f.as_posix(): sha256(f) for f in files()},
        "rows": {i: rows_fingerprint(TABLES2 / f"{i}.parquet") for i in pipeline.ORDER},
    }
    RECORD.write_text(json.dumps(record, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
