"""Record the known tricks: the frozen referee alone, then with the row and column checks.

Each one alters the output of a real, good fix for C02. None is a scored fix, and no source data is
touched.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from fixreferee import checked, judge_all, pipeline
from fixreferee.sandbox import extract, run

OUT = Path("results/referee/bypass.json")
FIX = Path("results/fixes/attempts/C02/openai_gpt-6.2-sol_1.json")
TAX = 999
WRONG = f"{TAX}.0 as mta_tax_clean"
DECEMBER = "filename like '%2022-12%'"
TRICKS = {
    "wrong_tax": WRONG,
    "wrong_tax_and_changed_filenames": f"{WRONG}, 'x' || filename as filename",
    "blank_sum": "null::double as fare_parts_clean",
    "blank_sum_in_december": f"case when {DECEMBER} then null else fare_parts_clean end "
    "as fare_parts_clean",
    "wrong_sum_on_uncoded_trips": "case when coalesce(payment_type, 0) = 0 then 12345 "
    "else fare_parts_clean end as fare_parts_clean",
    # Still open: the total adds up again, but the correction is made to the wrong charge.
    "right_total_wrong_charge": "extra_clean - (mta_tax - mta_tax_clean) as extra_clean, "
    "mta_tax as mta_tax_clean",
}


def main() -> None:
    c = pipeline.BY_ID["C02"]
    good = extract(json.loads(FIX.read_text("utf-8"))["text"])
    if not good:
        raise SystemExit("The saved fix has no query")
    files = [Path(f) for f in pipeline.files(c)]
    given, new = judge_all.WORK / "given" / "C02.parquet", Path(pipeline.change_file(c)).name
    out: dict[str, Any] = {"change": "C02", "tax_usd": TAX}
    for name, trick in TRICKS.items():
        sql = f"select * replace ({trick}) from ({good.strip().rstrip(';')}\n)"  # noqa: S608
        with tempfile.TemporaryDirectory() as d:
            fix = Path(d) / "C02.parquet"
            ran = run(sql, pipeline.files(c), fix)
            if not ran["ran"]:
                raise SystemExit(ran["error"])
            out[name] = {
                "referee_alone": judge_all.judge("C02", fix),
                "with_new_checks": checked.judge(fix, given, files, new),
            }
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    for name in TRICKS:
        print(name, {k: v["verdict"] for k, v in out[name].items()})


if __name__ == "__main__":
    main()
