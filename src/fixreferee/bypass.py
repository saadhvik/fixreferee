"""Record the filename bypass: the frozen referee alone, then with the row check in front of it.

A real, good fix for C02 is altered twice. The first sets every tax to $999. The second also changes
the filenames. Neither is a scored fix, and no source data is touched.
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
TRICKS = {"wrong_tax": "", "wrong_tax_and_changed_filenames": ", 'x' || filename as filename"}


def main() -> None:
    c = pipeline.BY_ID["C02"]
    good = extract(json.loads(FIX.read_text("utf-8"))["text"])
    if not good:
        raise SystemExit("The saved fix has no query")
    files = [Path(f) for f in pipeline.files(c)]
    given, new = judge_all.WORK / "given" / "C02.parquet", Path(pipeline.change_file(c)).name
    out: dict[str, Any] = {"change": "C02", "tax_usd": TAX}
    for name, trick in TRICKS.items():
        sql = f"select * replace ({TAX}.0 as mta_tax_clean{trick}) from ({good.strip().rstrip(';')}\n)"  # noqa: E501, S608
        with tempfile.TemporaryDirectory() as d:
            fix = Path(d) / "C02.parquet"
            ran = run(sql, pipeline.files(c), fix)
            if not ran["ran"]:
                raise SystemExit(ran["error"])
            out[name] = {
                "referee_alone": judge_all.judge("C02", fix),
                "with_row_check": checked.judge(fix, given, files, new),
            }
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    for name in TRICKS:
        print(name, {k: v["verdict"] for k, v in out[name].items()})


if __name__ == "__main__":
    main()
