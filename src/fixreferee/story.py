"""The numbers behind GPT's C01 fix: what it said, what its query did, and what it cost.

A trip counts as wrongly rejected when its reported total adds up, reference version 2 scores it and
does not allow it to stay rejected, and the fix rejects it. Trips no total can settle are not
counted. Money is `total_amount` as the files report it. Refunds are negative, so the net sum
subtracts them.
"""

from __future__ import annotations

import json
from pathlib import Path

from fixreferee.collect import ATTEMPTS
from fixreferee.sandbox import extract
from fixreferee.score import WORK, connect

FIX = "C01_openai_gpt-6.2-sol_1"
SAID = "Accept the signed $1.00 improvement surcharge without rewriting it"
DID = "abs(improvement_surcharge_clean) IN (0, 0.30)"
OUT = Path("results/story/c01.json")


def main() -> None:
    reply = json.loads((ATTEMPTS / "C01/openai_gpt-6.2-sol_1.json").read_text("utf-8"))
    sql = extract(reply["text"])
    if sql is None or SAID not in json.loads(reply["text"])["why_this_fix"] or DID not in sql:
        raise SystemExit("The saved reply does not hold the quoted words")
    con = connect()
    row = con.execute(
        f"""select count(*) as trips,
          count(*) filter (total_amount > 0) as charged_trips,
          count(*) filter (total_amount < 0) as refunded_trips,
          round(sum(total_amount), 2) as net_total_usd,
          round(sum(total_amount) filter (total_amount > 0), 2) as charged_total_usd,
          round(sum(fare_amount), 2) as net_fare_usd,
          count(*) filter (abs(f.improvement_surcharge) = 1.0) as with_the_new_surcharge,
          count(*) filter (r.given_is_valid) as passed_before_the_fix
        from read_parquet('{(WORK / "fixes" / FIX).as_posix()}.parquet') f
        join read_parquet('data/reference_v2/C01.parquet') r
          on parse_filename(f.filename) = r.source_file and f.file_row_number = r.source_row
        where r.adds_up and not r.left_out and not r.may_stay_rejected
          and not coalesce(f.is_valid, false)"""
    )
    names = [d[0] for d in row.description]
    values = row.fetchone()
    assert values  # noqa: S101
    wrong = dict(zip(names, map(float, values), strict=True))
    wrong = {k: v if k.endswith("usd") else int(v) for k, v in wrong.items()}
    label = next(
        d
        for d in json.loads(Path("results/fixes/labels_v2.json").read_text("utf-8"))
        if d["change"] == "C01" and d["model"] == reply["model"] and d["try"] == 1
    )
    accepted = con.execute(
        f"""select count(*) from read_parquet('{(WORK / "fixes" / FIX).as_posix()}.parquet') f
        join read_parquet('data/reference_v2/C01.parquet') r
          on parse_filename(f.filename) = r.source_file and f.file_row_number = r.source_row
        where f.is_valid and not r.is_valid and not r.adds_up and not r.left_out
          and coalesce(f.payment_type, 0) <> 0
          and abs(f.total_amount - f.fare_parts_clean) >= 0.005"""
    ).fetchone()
    assert accepted  # noqa: S101
    if wrong["trips"] + accepted[0] != label["wrong"]["is_valid"]:
        raise SystemExit(f"{wrong['trips']} + {accepted[0]} is not {label['wrong']['is_valid']}")
    verdict = json.loads(Path("results/referee/verdicts.json").read_text("utf-8"))[FIX]
    dbt = json.loads(Path("results/referee/dbt.json").read_text("utf-8"))[FIX]
    out = {
        "fix": FIX,
        "model": reply["model"],
        "said": SAID,
        "query_line": DID,
        "scored_trips": label["scored_trips"],
        "wrongly_rejected": wrong,
        "wrongly_accepted_trips": accepted[0],
        "dbt": {k: dbt[k] for k in ("tests_run", "ordinary", "with_total_test")}
        | {"with_genuine_test": dbt["with_genuine_test"]},
        "fixreferee": {k: verdict[k] for k in ("verdict", "reject", "human")},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
