"""The trip-cleaning query, as it stood before and after each approved change.

The query is built from the set of changes already handled. "Before C05" means every earlier
change is handled and C05 is not. "After C05" is the approved reference for C05. Both come from
the same code, so the only difference between them is the approved rule.
"""

from __future__ import annotations

from fixreferee.audit.changes import CHANGES, Change, shift
from fixreferee.audit.download import RAW

ORDER = [c.id for c in CHANGES if c.testable]
BY_ID = {c.id: c for c in CHANGES}


def before(change_id: str) -> frozenset[str]:
    return frozenset(ORDER[: ORDER.index(change_id)])


def after(change_id: str) -> frozenset[str]:
    return before(change_id) | {change_id}


# Months that hold the next change are left out, so each case tests one change only.
WINDOWS = {"C06": (-2, -1, 0), "C10": (-1, 0), "C11": (-1, 0)}


def months(c: Change) -> list[str]:
    """Normally the month before the change, the month it happened and the month after."""
    return [shift(c.month, d) for d in WINDOWS.get(c.id, (-1, 0, 1))]


def change_file(c: Change) -> str:
    return files(c)[months(c).index(c.month)]


def files(c: Change) -> list[str]:
    return [f"{RAW.as_posix()}/{c.taxi}_tripdata_{m}.parquet" for m in months(c)]


def checks(taxi: str, done: frozenset[str]) -> dict[str, str]:
    """The pipeline's own quality checks. Each is true for a trip that passes."""
    late = "tpep_pickup_datetime" if taxi == "yellow" else "lpep_pickup_datetime"
    surcharge = (
        f"abs(improvement_surcharge_clean) in "
        f"(0, case when {late} >= timestamp '2022-12-19' then 1.0 else 0.3 end)"
        if "C01" in done
        else "abs(improvement_surcharge_clean) in (0, 0.3)"
    )
    vendors = "1, 2, 6, 7" if "C06" in done or taxi == "green" else "1, 2, 6"
    out = {
        "known_vendor": f"vendorid in ({vendors})",
        "known_rate_code": "rate_code_clean in (1, 2, 3, 4, 5, 6, 99)",
        "accepted_improvement_surcharge": surcharge,
        "fare_parts_match_total": "abs(total_amount - fare_parts_clean) < 0.005",
    }
    if taxi == "yellow":
        fees = "0, 1.25" + ", 1.75" * ("C05" in done) + ", 2" * ("C09" in done)
        skip = "vendorid = 7 or " if "C06" in done else ""
        out["accepted_airport_fee"] = f"{skip}abs(airport_fee_clean) in ({fees})"
    if "C10" in done:
        codes = "'CC', 'A', 'HV0003'" + ", 'HV0005'" * ("C12" in done)
        out["known_request_source"] = (
            f"request_source_clean in ({codes}) or request_source_clean like 'EH____'"
        )
    return out


def render(taxi: str, done: frozenset[str]) -> str:
    yellow = taxi == "yellow"
    t = "tpep" if yellow else "lpep"

    def unless_vendor_7(expr: str) -> str:
        return f"case when vendorid = 7 then null else {expr} end" if "C06" in done else expr

    code = "cast({} as bigint)" if "C03" in done else "{}"
    cols = {
        "passenger_count_clean": code.format("passenger_count"),
        "rate_code_clean": code.format("ratecodeid"),
        "extra_clean": unless_vendor_7("extra"),
        "mta_tax_clean": "case when vendorid = 1 and mta_tax = 1.5 then 0.5 else mta_tax end"
        if not yellow and "C02" in done
        else "mta_tax",
        "improvement_surcharge_clean": "improvement_surcharge",
        "trip_minutes_clean": unless_vendor_7(
            f"date_diff('second', {t}_pickup_datetime, {t}_dropoff_datetime) / 60.0"
        ),
    }
    extra_parts = ["congestion_surcharge"]
    if yellow:
        cols["airport_fee_clean"] = "airport_fee"
        extra_parts.append("airport_fee_clean")
    if "C07" in done:
        cols["cbd_congestion_fee_clean"] = "cbd_congestion_fee"
        extra_parts.append("coalesce(cbd_congestion_fee_clean, 0)")
    if "C10" in done:
        cols["request_source_clean"] = "request_source"
    union = ", union_by_name = true" if done & {"C07", "C10"} else ""
    col_sql = ",\n    ".join(f"{v} as {k}" for k, v in cols.items())
    check_sql = "\n    and ".join(f"coalesce({v}, true)" for v in checks(taxi, done).values())
    return f"""-- One output row per source row. Source columns are kept as they are.
with raw as (
  select * from read_parquet(getvariable('files'), filename = true, file_row_number = true{union})
),
cleaned as (
  select *,
    {col_sql}
  from raw
),
parts as (
  -- Vendor 1 already includes the state surcharge and airport fee in extra.
  -- Trips with no payment code are not checked.
  select *,
    case when coalesce(payment_type, 0) = 0 then null
      else fare_amount + extra_clean + mta_tax_clean + tip_amount + tolls_amount
        + improvement_surcharge_clean
        + case when vendorid = 1 then 0
            else {" + ".join(extra_parts)} end
    end as fare_parts_clean
  from cleaned
)
select *,
  (
    {check_sql}
  ) as is_valid
from parts
"""  # noqa: S608
