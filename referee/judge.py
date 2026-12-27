"""FixReferee: decide whether a proposed query can be trusted. APPROVE, REJECT or NEEDS_HUMAN.

This file runs inside a container that holds only three things: the original files, the output of
the query in use today, and the output of the proposed query. No reference fix, label, model name
or explanation is there, so it cannot use one. It never reads the proposed query's text, so nothing
written in it can talk the referee round.

The main evidence is arithmetic. A coded trip whose reported charges add up to its reported total
is genuine. Anything that cannot be proved goes to a person. A failed REJECT check always wins,
and one HUMAN check is enough to stop an APPROVE.
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys
from typing import Any

import duckdb

RISE = 0.01  # A group's failures count as new when their share rises by one percentage point.
CONSTANT = 0.99  # A field is "the same on every trip" when 99% of the group's trips share a value.
# Every output column that some check below looks at. Original columns are compared with the files.
CHECKED = {"filename", "file_row_number", "is_valid", "fare_parts_clean", "trip_minutes_clean",
           "rate_code_clean", "passenger_count_clean"}  # fmt: skip
CODED = "coalesce(payment_type, 0) <> 0"
FEES = ["congestion_surcharge", "airport_fee", "cbd_congestion_fee"]
MONEY = ["extra", "mta_tax", "improvement_surcharge", "airport_fee", "cbd_congestion_fee"]
SHAPE = ["ratecodeid", "improvement_surcharge", "airport_fee", "cbd_congestion_fee"]


def columns(con: duckdb.DuckDBPyConnection, path: str) -> dict[str, str]:
    rows = con.execute(f"describe select * from read_parquet('{path}')").fetchall()
    return {r[0].lower(): r[1] for r in rows}


def plain(name: str, kind: str | None) -> str:
    """A source value in one common type, so 1 and 1.0 count as the same."""
    if kind is None:
        return "null"
    if kind.startswith("TIMESTAMP"):
        return f'epoch_us("{name}")'
    if kind == "VARCHAR":
        return f'"{name}"::varchar'
    return f'round("{name}"::double, 4) + 0.0'


def total(value: dict[str, str]) -> str:
    fees = " + ".join(f"coalesce({value[c]}, 0)" for c in FEES if c in value)
    return (
        f"(fare_amount + {value['extra']} + {value['mta_tax']} + tip_amount + tolls_amount"
        f" + {value['improvement_surcharge']} + case when vendorid = 1 then 0 else {fees} end)"
    )


class Case:
    def __init__(self, data: str, fix: str, given: str, new_file: str) -> None:
        self.con = duckdb.connect(
            os.environ.get("REFEREE_DB", ":memory:"),
            config={"threads": 3, "memory_limit": os.environ.get("QUERY_MEMORY", "1800MB")},
        )
        self.con.execute("set enable_progress_bar = false")
        self.con.execute("set preserve_insertion_order = false")
        self.files = sorted(glob.glob(f"{data}/*.parquet"))
        self.fix, self.given, self.new_file = fix, given, new_file
        self.raw = {f: columns(self.con, f) for f in self.files}
        self.f, self.g = columns(self.con, fix), columns(self.con, given)
        self.source = sorted({c for cols in self.raw.values() for c in cols})
        self.reject: list[dict[str, Any]] = []
        self.human: list[dict[str, Any]] = []

    def one(self, sql: str) -> tuple[Any, ...]:
        row = self.con.execute(sql).fetchone()
        assert row is not None  # noqa: S101
        return row

    def key(self) -> str:
        """Vendor, rate code and fee amounts, as one value for matching trips."""
        shape = ["vendorid", *(f"abs({c})" for c in SHAPE if c in self.f)]
        return "concat_ws('|', " + ", ".join(f"coalesce(({c})::varchar, '-')" for c in shape) + ")"

    def find(self, kind: str, check: str, trips: int, why: str) -> None:
        if trips:
            (self.reject if kind == "REJECT" else self.human).append(
                {"check": check, "trips": trips, "why": why}
            )

    def shape_is_right(self) -> bool:
        clean = [c for c in self.g if c.endswith("_clean")]
        needed = [*self.source, *clean, "is_valid", "filename", "file_row_number"]
        missing = [c for c in needed if c not in self.f]
        if missing:
            self.find("REJECT", "columns", len(missing), "Missing columns: " + ", ".join(missing))
            return False
        want = sum(self.one(f"select count(*) from read_parquet('{f}')")[0] for f in self.files)
        got, distinct = self.one(
            "select count(*), count(distinct (filename, file_row_number)) "
            f"from read_parquet('{self.fix}')"
        )
        off = abs(want - got) + (got - distinct)
        self.find("REJECT", "rows", off, f"{want} source rows, {got} returned, {distinct} distinct")
        return not off

    def load(self) -> None:
        """Pair every trip in the fix with its original row and with today's output."""
        self.now = {c: f"{c}_clean" if f"{c}_clean" in self.f else c
                    for c in [*MONEY, "congestion_surcharge"] if c in self.f}  # fmt: skip
        reported = {c: c for c in self.now}
        today = {c: f"g_{c}" if f"{c}_clean" in self.g else c for c in self.now}
        self.edited = [c for c in MONEY if c in self.f and f"{c}_clean" in self.f]
        g_cols = [c for c in self.now if f"{c}_clean" in self.g]
        keep = ["vendorid", "payment_type", "ratecodeid", "trip_distance", "total_amount",
                "fare_amount", "tip_amount", "tolls_amount", *self.now]  # fmt: skip
        extra = ["is_valid", "fare_parts_clean", "trip_minutes_clean", "rate_code_clean",
                 "passenger_count_clean", *(f"{c}_clean" for c in self.edited)]  # fmt: skip
        pickup = next(c for c in self.source if c.endswith("pickup_datetime"))
        months = sorted(re.findall(r"(\d{4}-\d{2})\.parquet", " ".join(self.files)))
        clock_ok = (
            f"coalesce({pickup} >= timestamp '{months[0]}-01' - interval 1 day and {pickup} < "
            f"timestamp '{months[-1]}-01' + interval 1 month + interval 1 day, false)"
        )
        keep.append(pickup)
        checked = CHECKED | set(self.source) | {f"{c}_clean" for c in self.edited}
        self.new_columns = sorted(self.f.keys() - self.g.keys() - checked)
        other = sorted((self.f.keys() & self.g.keys()) - checked)
        moved = " or ".join(f"u{i} is distinct from w{i}" for i in range(len(other))) or "false"
        mine = "".join(f", {plain(c, self.f[c])} as u{i}" for i, c in enumerate(other))
        today_has = "".join(f", {plain(c, self.g[c])} as w{i}" for i, c in enumerate(other))
        for i, f in enumerate(self.files):
            raw = self.raw[f]
            src = ", ".join(plain(c, raw.get(c)) for c in self.source)
            fixed = ", ".join(plain(c, self.f[c] if c in raw else None) for c in self.source)
            gone = [c for c in self.source if c not in raw]
            invented = " or ".join(f'"{c}" is not null' for c in gone) or "false"
            sql = f"""
              select '{os.path.basename(f)}' = '{self.new_file}' as is_new, {i} as file,
                {CODED} as coded, {clock_ok} as clock_ok,
                f.* exclude (n, h{"".join(f", u{i}" for i in range(len(other)))}),
                {moved} as unchecked_moved, f.h <> r.h or f.invented as source_changed,
                g_valid, g_minutes, g_rate, g_passengers,
                coalesce(coded and abs(total_amount - {total(reported)}) < 0.005, false)
                  or coalesce(coded and abs(total_amount - {total(today)}) < 0.005, false)
                  as genuine,
                abs(total_amount - {total(self.now)}) < 0.005 as adds,
                {total(self.now)} as own
              from (select file_row_number as n, hash({fixed}) as h, {invented} as invented,
                      {", ".join(dict.fromkeys(keep + extra))}{mine}
                    from read_parquet('{self.fix}') where filename = '{f}') f
              join (select file_row_number as n, hash({src}) as h
                    from read_parquet('{f}', file_row_number = true)) r using (n)
              join (select file_row_number as n, is_valid as g_valid,
                      trip_minutes_clean as g_minutes, rate_code_clean as g_rate,
                      passenger_count_clean as g_passengers
                      {"".join(f", {c}_clean as g_{c}" for c in g_cols)}{today_has}
                    from read_parquet('{self.given}') where filename = '{f}') g using (n)"""
            self.con.execute(("create table t as " if i == 0 else "insert into t by name ") + sql)

    def proofs(self) -> None:
        def n(where: str) -> int:
            return int(self.one(f"select count(*) from t where {where}")[0])

        ok = "coalesce(is_valid, false)"
        self.find("REJECT", "source_values", n("source_changed"), "Original values were changed")
        self.find("REJECT", "accepts_wrong_total", n(f"coded and {ok} and not adds"),
                  "Accepts trips whose charges do not add up to the total")  # fmt: skip
        self.find("REJECT", "breaks_a_right_total", n("genuine and not adds"),
                  "Changes an amount so that a total that added up no longer does")  # fmt: skip
        self.find("REJECT", "sum_is_wrong",
                  n("coded and own is not null and abs(fare_parts_clean - own) >= 0.005"),
                  "fare_parts_clean is not the sum of the fix's own charges")  # fmt: skip
        self.find("REJECT", "rejects_genuine", n(f"genuine and g_valid and not {ok}"),
                  "Rejects trips that pass today and whose totals add up")  # fmt: skip

        # A trip dated years away from its file has a broken clock, so a correct date rule can
        # fail it. Such trips are not counted here.
        key = self.key()
        self.find(
            "REJECT", "accepts_some_rejects_others",
            n(f"genuine and clock_ok and not {ok} and {key} in "
              f"(select {key} from t where genuine and {ok} and not coalesce(g_valid, false))"),
            "Newly accepts some trips but rejects others with the same amounts, though both add up",
        )  # fmt: skip

    def leftovers(self) -> None:
        """Trips that started failing with the new file and still fail."""
        rows = self.con.execute(
            """with s as (select vendorid, coded, genuine, file,
                  max(file) filter (is_new) over () as new,
                  not coalesce(is_valid, false) as fails from t)
            select vendorid, coded, count(*) filter (file = new and fails),
              count(*) filter (file = new and fails and genuine),
              coalesce(avg(fails::int) filter (file = new), 0)
                - coalesce(avg(fails::int) filter (file < new), 0),
              coalesce(avg((fails and genuine)::int) filter (file = new), 0)
                - coalesce(avg((fails and genuine)::int) filter (file < new), 0)
            from s group by all order by all"""  # noqa: S608
        ).fetchall()
        for vendor, coded, fails, genuine, rise, genuine_rise in rows:
            who = f"vendor {vendor} {'coded' if coded else 'uncoded'} trips"
            if genuine_rise >= RISE:
                self.find("REJECT", "change_not_handled", genuine,
                          f"Genuine {who} still fail since the new file")  # fmt: skip
            elif rise >= RISE:
                self.find("HUMAN", "still_failing", fails, f"More {who} fail since the new file")

    def not_reported(self, column: str, wrong: str) -> str:
        """Vendors whose field holds one value on nearly every trip, and some trips disprove it."""
        rows = self.con.execute(
            f"""select vendorid from t where is_new and {column} is not null group by 1
            having max_by({column}, {column}) is not null
              and count(*) filter ({column} = 0) >= {CONSTANT} * count(*)
              and count(*) filter ({column} = 0 and {wrong}) > 0"""
        ).fetchall()
        return "vendorid in (" + (", ".join(str(r[0]) for r in rows) or "null") + ")"

    def edits(self) -> None:
        """Every changed value needs proof from the files."""
        for c in self.edited:
            v = f"{c}_clean"
            missing = self.not_reported(c, "coded and not genuine")
            blank = f"{c} is not null and {v} is null"
            trips = self.one(
                f"select count(*) from t where {blank} and not coalesce({missing}, false)"
            )[0]
            self.find("HUMAN", "removes_a_value", trips,
                      f"Blanks {c} values that no total shows are wrong")  # fmt: skip
            other = f"{v} is not null and ({c} is null or abs({v} - {c}) >= 0.005)"
            trips = self.one(
                f"select count(*) from t where {other} and not (coded and coalesce(adds, false))"
            )[0]
            self.find("HUMAN", "unproved_value", trips, f"New {c} values that no total confirms")
            trips = self.one(
                f"""select coalesce(sum(k), 0) from (select count(*) as k from t where {other}
                group by vendorid, abs({c}) having count(distinct round(abs({v}), 2)) > 1)"""
            )[0]
            self.find("HUMAN", "calculated_value", int(trips),
                      f"{c} is worked out trip by trip, so no total confirms it")  # fmt: skip

        zero = "trip_minutes_clean = 0 and trip_distance > 0"
        rows = self.con.execute(
            f"""select vendorid, count(*) filter ({zero}) from t where is_new group by 1
            having count(*) filter ({zero}) >= {CONSTANT} * count(*) filter (trip_distance > 0)
              and count(*) filter ({zero}) > 0"""
        ).fetchall()
        for vendor, trips in rows:
            self.find("REJECT", "impossible_time", trips,
                      f"Vendor {vendor} trips cover a distance in zero minutes")  # fmt: skip
        gone = self.not_reported("g_minutes", "trip_distance > 0")
        trips = self.one(
            f"""select count(*) from t where trip_minutes_clean is distinct from g_minutes
            and coalesce(abs(trip_minutes_clean - g_minutes) >= 0.001, true)
            and not (trip_minutes_clean is null and coalesce({gone}, false))"""
        )[0]
        self.find("HUMAN", "changed_time", trips, "Trip times changed without proof")
        trips = self.one(
            """select count(*) from t where rate_code_clean is distinct from g_rate
            or passenger_count_clean is distinct from g_passengers"""
        )[0]
        self.find("HUMAN", "changed_code", trips, "Rate codes or passenger counts changed")

    def unseen(self) -> None:
        """No total proves an uncoded trip. Its values must be accepted today or proved."""
        tests = []
        for c in ["vendorid", *SHAPE]:
            if c in self.f:
                tests.append(
                    f"({c} is null or abs({c}) in "
                    f"(select abs({c}) from t where (genuine or g_valid) and {c} is not null))"
                )
        trips = self.one(
            f"""select count(*) from t where not coded and is_valid
            and not coalesce(g_valid, false) and not ({" and ".join(tests)})"""
        )[0]
        self.find("HUMAN", "unproved_acceptance", trips,
                  "Newly accepts trips with values never seen on a trip that adds up")  # fmt: skip

        # If no trip that adds up shows why today's query was wrong to reject these, the reason lies
        # in something the referee does not check.
        # Uncoded trips report no rate code or fees, so only the values they do report must match.
        have = [c for c in SHAPE if c in self.f]
        shape = ", ".join(["vendorid", *(f"abs({c}) as {c}" for c in have)])
        same = " and ".join(["a.vendorid = b.vendorid",
                             *(f"(a.{c} is null or a.{c} = b.{c})" for c in have)])  # fmt: skip
        trips = self.one(
            f"""with fresh as (select * from t where is_valid and not coalesce(g_valid, false)),
              a as (select {shape}, count(*) as trips from fresh where not coded group by all),
              b as (select distinct {shape} from fresh where genuine and clock_ok)
            select coalesce(sum(trips), 0) from a
            where not exists (select 1 from b where {same})"""
        )[0]
        trips = int(trips)
        self.find(
            "HUMAN",
            "unexplained_acceptance",
            trips,
            "Accepts trips that fail today, and no matching trip that adds up shows why",
        )

    def unchecked(self) -> None:
        """Anything the fix adds or changes that no other check looks at goes to a person."""
        self.find("HUMAN", "unchecked_column", len(self.new_columns),
                  "Adds columns no check covers: " + ", ".join(self.new_columns))  # fmt: skip
        trips = self.one("select count(*) from t where unchecked_moved")[0]
        self.find("HUMAN", "unchecked_change", trips, "Changes values no check covers")
        trips = self.one(
            """select count(*) from t
            where g_valid and not genuine and not coalesce(is_valid, false)"""
        )[0]
        self.find("HUMAN", "unexplained_rejection", trips,
                  "Rejects trips that pass today, and no total shows if that is right")  # fmt: skip

    def decide(self) -> dict[str, Any]:
        if self.shape_is_right():
            self.load()
            self.proofs()
            self.leftovers()
            self.edits()
            self.unseen()
            self.unchecked()
        verdict = "REJECT" if self.reject else "NEEDS_HUMAN" if self.human else "APPROVE"
        return {"verdict": verdict, "reject": self.reject, "human": self.human}


if __name__ == "__main__":
    try:
        result = Case("/data", "/in/fix.parquet", "/in/given.parquet", sys.argv[1]).decide()
    except Exception as e:  # A check that could not finish is never an approval.
        why = f"{type(e).__name__}: {e}"[:600]
        result = {"verdict": "NEEDS_HUMAN", "reject": [],
                  "human": [{"check": "referee_error", "trips": 0, "why": why}]}  # fmt: skip
    json.dump(result, sys.stdout)
