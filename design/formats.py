"""Parquet or Iceberg, and how to split the files? Measured on real months already cleaned.

Run it in an environment with pyiceberg and duckdb, which the project itself doesn't need:
    python design/formats.py layouts    # three common questions, four ways to store the same rows
    python design/formats.py iceberg    # the same rows as an Iceberg table, and replacing a month
"""

import json
import shutil
import statistics
import sys
import time
from pathlib import Path

import duckdb

CLEAN = "data/platform/yellow/clean"
WORK = Path("data/format-test")
OUT = Path("results/platform/formats.json")
MONTHS = ["2026-08", "2026-09", "2026-10"]
QUESTIONS = {
    "one month by vendor": "select vendorid, count(*), sum(total_amount) from {t} "
    "where month = '2026-10' group by 1",
    "one fee across months": "select month, sum(cbd_congestion_fee) from {t} group by 1",
    "one day's invalid trips": "select * from {t} where month = '2026-09' and not is_valid "
    "and tpep_pickup_datetime >= timestamp '2026-09-15' "
    "and tpep_pickup_datetime < timestamp '2026-09-16'",
}


def connect():
    return duckdb.connect(config={"threads": 2, "memory_limit": "500MB",
                                  "temp_directory": str(WORK / "spill")})  # fmt: skip


def ask(con, table):
    """Median of five, after one run to warm up."""
    out = {}
    for name, sql in QUESTIONS.items():
        took = []
        for _ in range(6):
            t = time.perf_counter()
            con.execute(sql.format(t=table)).fetchall()
            took.append((time.perf_counter() - t) * 1000)
        out[name] = round(statistics.median(took[1:]))
    return out


def size(folder):
    files = list(Path(folder).rglob("*.parquet"))
    return {"files": len(files), "mb": round(sum(f.stat().st_size for f in files) / 1e6, 1)}


def save(part, value):
    found = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"months": MONTHS}
    found[part] = value
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(found, indent=1) + "\n", "utf-8", newline="\n")
    print(json.dumps(value, indent=1))


def source():
    return ", ".join(f"'{CLEAN}/month={m}/part.parquet'" for m in MONTHS)


def layouts():
    out = {}
    rows = f"select * from read_parquet([{source()}], hive_partitioning = false)"
    ways = {
        "one file a month": "partition_by (month)",
        "one file a day": "partition_by (month, day)",
        "one file for everything": None,
    }
    for name, how in ways.items():
        folder = WORK / name.replace(" ", "_")
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        con = connect()
        # Written with one thread, so every layout fits in the little memory this laptop has.
        con.execute("set threads = 1; set preserve_insertion_order = false")
        con.execute("set memory_limit = '800MB'")
        t = time.perf_counter()
        if how:
            extra = ", day(tpep_pickup_datetime) as day" if "day" in how else ""
            for m in MONTHS:  # A month at a time, as the pipeline writes them.
                con.execute(
                    f"copy (select *{extra} from read_parquet('{CLEAN}/month={m}/part.parquet', "
                    f"hive_partitioning = false)) to '{folder.as_posix()}' (format parquet, "
                    f"compression zstd, {how}, overwrite_or_ignore, "
                    "write_partition_columns true)")  # fmt: skip
        else:
            con.execute(f"copy ({rows}) to '{folder.as_posix()}/all.parquet' "
                        "(format parquet, compression zstd)")  # fmt: skip
        wrote = round(time.perf_counter() - t, 1)
        con = connect()
        table = f"read_parquet('{folder.as_posix()}/**/*.parquet', hive_partitioning = true)"
        out[name] = {**size(folder), "write_seconds": wrote, "milliseconds": ask(con, table)}
        shutil.rmtree(folder)
    save("layouts", out)


def iceberg():
    import pyarrow.parquet as pq
    from pyiceberg.catalog.sql import SqlCatalog
    from pyiceberg.expressions import EqualTo
    from pyiceberg.transforms import IdentityTransform

    home = WORK / "iceberg"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    here = home.as_posix()  # Not a full path: the library can't read Windows drive letters.
    catalog = SqlCatalog("test", uri=f"sqlite:///{here}/catalog.db", warehouse=here)
    catalog.create_namespace("taxi")

    def read(month):
        # Without the list column, so both formats hold plain columns.
        names = [n for n in pq.ParquetFile(f"{CLEAN}/month={month}/part.parquet").schema_arrow.names
                 if n != "failed_checks"]  # fmt: skip
        return pq.ParquetFile(f"{CLEAN}/month={month}/part.parquet").read(columns=names)

    first = read(MONTHS[0])
    table = catalog.create_table("taxi.trips", schema=first.schema)
    with table.update_spec() as spec:
        spec.add_field("month", IdentityTransform(), "month")
    t = time.perf_counter()
    table.append(first)
    del first
    for m in MONTHS[1:]:
        table.append(read(m))
    wrote = round(time.perf_counter() - t, 1)
    stored = size(home)
    con = connect()
    con.execute("install iceberg; load iceberg")
    meta = table.metadata_location
    asked = ask(con, f"iceberg_scan('{meta}')")
    t = time.perf_counter()
    table.overwrite(read(MONTHS[0]), overwrite_filter=EqualTo("month", MONTHS[0]))
    replaced = round(time.perf_counter() - t, 1)
    other = sum(1 for f in home.rglob("*") if f.is_file() and f.suffix != ".parquet")
    after = size(home)
    con.close()
    catalog.engine.dispose()
    shutil.rmtree(home)
    save("iceberg", {**stored, "write_seconds": wrote, "milliseconds": asked,
                     "replace_a_month_seconds": replaced,
                     "after_replacing": after, "bookkeeping_files": other})  # fmt: skip


if __name__ == "__main__":
    {"layouts": layouts, "iceberg": iceberg}[sys.argv[1]]()
