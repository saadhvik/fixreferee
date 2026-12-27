"""Run one untrusted query inside the container and write its rows to one Parquet file.

Rows go straight to disk, so a result of any size needs little memory. The container's file-size
limit stops the file from growing past the size the caller allows.
"""

import glob
import json
import os
import sys

import duckdb

OUT = "/out/result.parquet"
con = duckdb.connect(
    config={"threads": 3, "memory_limit": os.environ.get("QUERY_MEMORY", "1800MB")}
)
con.execute("set enable_progress_bar = false")
con.execute("set preserve_insertion_order = false")
con.execute("set temp_directory = ''")
con.execute("set variable files = $1::varchar[]", [sorted(glob.glob("/data/*.parquet"))])
con.execute("set allowed_directories = ['/data/']")
con.execute(f"set allowed_paths = ['{OUT}']")
con.execute("set enable_external_access = false")
con.execute("set lock_configuration = true")
out = {"ran": False}
try:
    with open("/fix.sql", encoding="utf-8") as f:
        statements = con.extract_statements(f.read())
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise ValueError("not one SELECT statement")
    query = statements[0].query.strip().rstrip(";")
    con.execute(f"copy (\n{query}\n) to '{OUT}' (format parquet, compression zstd)")
    out["rows"] = con.execute(f"select count(*) from read_parquet('{OUT}')").fetchone()[0]
    out["columns"] = [
        r[:2] for r in con.execute(f"describe select * from read_parquet('{OUT}')").fetchall()
    ]
    out["ran"] = True
except Exception as e:
    out["error"] = f"{type(e).__name__}: {e}"[:1500]
json.dump(out, sys.stdout)
