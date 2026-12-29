"""What each fix would do to four numbers a business reads. Writes `results/web/kpi.json`.

For today's query, the AI's fix and the reference: how many trips are valid, what those trips were
charged, and how much of the fee that changed they hold. Everything is summed from the trips in
`data/`. No verdict or label uses this file. It is made after them, and only the site reads it.

All three are counted on the same trips: the ones reference version 2 can settle, which are the
ones the labels are scored on. Which trips the reference calls valid comes from version 2. Its
amounts come from the reference query.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fixreferee.reference import TABLES
from fixreferee.score import WORK, columns, connect, reference
from fixreferee.score2 import LABELS
from fixreferee.version2 import TABLES2, given

OUT = Path("results/web/kpi.json")
# The fee each change is about. The other changes are about codes and columns, not amounts.
FEES = {
    "C01": ("improvement_surcharge_clean", "extra_clean"),
    "C02": ("mta_tax_clean",),
    "C04": ("airport_fee_clean",),
    "C05": ("airport_fee_clean",),
    "C06": ("extra_clean",),
    "C07": ("cbd_congestion_fee_clean",),
    "C08": ("cbd_congestion_fee_clean",),
    "C09": ("airport_fee_clean",),
}


def sums(con: Any, path: Path, change: str, valid: str) -> dict[str, Any]:
    """`x` is one query's output and `k` is what the reference settles for the same trip."""
    have = columns(con, path)
    fees = FEES.get(change, ())
    cents = "coalesce(sum(round(x.{} * 100)::bigint) filter ({}), 0)::bigint"
    parts = [cents.format(c, valid) if c in have else "null" for c in fees]
    row = con.execute(
        f"""select count(*), count(distinct (k.source_file, k.source_row)),
              count(*) filter ({valid}), {cents.format("total_amount", valid)},
              count(*) filter (k.is_valid and not {valid}),
              count(*) filter (k.is_valid and not {valid} and k.may_stay_rejected),
              count(*) filter (k.adds_up and not {valid}),
              count(*) filter ({valid} and not k.is_valid)
              {"".join(", " + p for p in parts)}
            from settled k join read_parquet('{path.as_posix()}') x
              on parse_filename(x.filename) = k.source_file and x.file_row_number = k.source_row"""
    ).fetchone()
    trips, distinct, n, total, missing, allowed, genuine, extra, *amounts = row
    if trips != distinct:
        raise SystemExit(f"{path.name}: {trips} rows for {distinct} trips")
    return {
        "trips": trips,
        "valid": n,
        "total_cents": total,
        "fee_cents": dict(zip(fees, amounts, strict=True)),
        "reference_valid_but_not_here": missing,
        "of_these_already_rejected_and_allowed": allowed,
        "genuine_not_valid_here": genuine,
        "valid_here_but_not_in_reference": extra,
    }


def main() -> None:
    con = connect()
    labels = [
        x for x in json.loads(LABELS.read_text("utf-8")) if x["label"] in ("good", "bad", "unknown")
    ]
    out: dict[str, Any] = {}
    for change in sorted({x["change"] for x in labels}):
        con.execute(
            f"""create or replace temp table settled as
            select source_file, source_row, is_valid, adds_up, may_stay_rejected
            from read_parquet('{(TABLES2 / f"{change}.parquet").as_posix()}') where not left_out"""
        )
        every, settled = (
            (con.execute(f"select count(*) from {t}").fetchone() or [0])[0]
            for t in (f"'{(TABLES / f'{change}.parquet').as_posix()}'", "settled")
        )
        own = "coalesce(x.is_valid, false)"
        fixes = {}
        for x in labels:
            if x["change"] != change:
                continue
            name = f"{change}_{x['model'].replace('/', '_')}_{x['try']}"
            got = sums(con, WORK / "fixes" / f"{name}.parquet", change, own)
            # The published labels were counted by other code. Both must agree.
            for mine, theirs in (
                ("trips", "scored_trips"),
                ("genuine_not_valid_here", "genuine_trips_still_rejected"),
            ):
                if theirs in x and got[mine] != x[theirs]:
                    raise SystemExit(f"{name}: {mine} is {got[mine]}, the label says {x[theirs]}")
            fixes[name] = got
        out[change] = {
            "trips_in_files": every,
            "trips_counted": settled,
            "today": sums(con, given(change), change, own),
            "reference": sums(con, reference(change), change, "k.is_valid"),
            "fixes": fixes,
        }
        for part in (out[change]["today"], out[change]["reference"], *fixes.values()):
            if part["trips"] != settled:
                raise SystemExit(f"{change}: {part['trips']} of {settled} trips were found")
        print(change, len(fixes), flush=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
