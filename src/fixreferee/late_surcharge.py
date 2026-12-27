"""Record how the collected C02 fixes treat $0.30 surcharges charged after the change to $1.00.

These trips break the approved C01 rule, so they are left out of the scores. The difference is
written down here because the scores cannot show it.
"""

from __future__ import annotations

import json
from pathlib import Path

from fixreferee import pipeline
from fixreferee.collect import ATTEMPTS
from fixreferee.reference import TABLES
from fixreferee.sandbox import extract, run
from fixreferee.score import WORK, connect, reference

OUT = Path("results/fixes/c02_late_surcharge.json")
LATE = "abs(improvement_surcharge) = 0.3 and lpep_pickup_datetime >= timestamp '2022-12-19'"


def main() -> None:
    con = connect()
    frozen = (TABLES / "C02.parquet").as_posix()

    def count(made: Path) -> dict[str, int]:
        row = con.execute(
            f"""select count(*), count(*) filter (left_out), count(*) filter (f.is_valid),
                  count(*) filter (abs(total_amount - fare_parts_clean) < 0.005)
            from read_parquet('{made.as_posix()}') f join read_parquet('{frozen}') r
              on r.source_file = parse_filename(f.filename) and r.source_row = f.file_row_number
            where {LATE}""".replace("fare_parts_clean", "f.fare_parts_clean")
        ).fetchone()
        assert row
        names = ["late_trips", "left_out_of_scores", "accepted", "parts_match_total"]
        return dict(zip(names, row, strict=True))

    out = {"reference": count(reference("C02"))}
    for path in sorted((ATTEMPTS / "C02").glob("*_1.json")):
        r = json.loads(path.read_text("utf-8"))
        sql = extract(r["text"] or "")
        if sql:
            made = WORK / "late.parquet"
            assert run(sql, pipeline.files(pipeline.BY_ID["C02"]), made)["ran"]
            out[r["model"]] = count(made)
            made.unlink()
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
