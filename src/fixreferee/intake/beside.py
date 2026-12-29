"""The new platform next to today's monthly job, row by row, on every month both have built."""

from __future__ import annotations

from pathlib import Path

from fixreferee.intake.history import save
from fixreferee.intake.store import Store, connect

TODAY = Path("data/clean")


def main() -> None:
    store, out = Store("yellow"), []
    for old in sorted(TODAY.glob("*.parquet")):
        month = old.stem
        new = store.table("clean", month).as_posix()
        aside = store.table("quarantined", month).as_posix()
        row = (
            connect()
            .execute(
                "select count(*), count(*) filter (n.source_row is null), "
                "count(*) filter (q.source_row is not null), "
                "count(*) filter (n.source_row is not null "
                "and o.is_valid is distinct from n.is_valid), "
                "count(*) filter (o.file_row_number is null) "
                f"from (select file_row_number, is_valid from read_parquet('{old.as_posix()}')) o "
                f"full join (select source_row, is_valid from read_parquet('{new}')) n "
                "on o.file_row_number = n.source_row "
                f"left join (select source_row from read_parquet('{aside}')) q "
                "on q.source_row = o.file_row_number"
            )
            .fetchone()
        )
        assert row is not None
        names = ["trips", "missing_here", "set_aside_here", "different_answer", "only_here"]
        out.append({"month": month, **dict(zip(names, row, strict=True))})
    save("beside.json", {"note": "Today's job keeps every row. The platform sets some aside.",
                         "months": out})  # fmt: skip
    print(*out, sep="\n")


if __name__ == "__main__":
    main()
