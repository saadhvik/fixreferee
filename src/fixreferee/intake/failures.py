"""Break the platform on purpose, on copies of real files, and check that it does the safe thing.

These are failure tests, not data. The copies live in their own folder, are deleted afterwards, and
never reach a table, a score or a report. Green taxis are used because their files are small.
"""

from __future__ import annotations

import json
import os
import shutil
import urllib.error
from collections.abc import Callable
from datetime import date
from email.message import Message
from pathlib import Path
from typing import Any

import duckdb

from fixreferee.intake import build
from fixreferee.intake.fetch import catch_up
from fixreferee.intake.look import moved, status
from fixreferee.intake.settings import Settings, read
from fixreferee.intake.store import Bad, Store

HOME = Path("data/platform-tests")
RAW = Path("data/raw")
OUT = Path("results/platform/failures.json")
MONTH, NEXT = "2025-01", "2025-02"


def damaged(name: str, select: str, month: str = MONTH) -> Path:
    """A labelled copy of a real file with one thing wrong."""
    folder = HOME / "damaged copies" / name
    folder.mkdir(parents=True, exist_ok=True)
    file = settings.file_name(month)
    source = f"read_parquet('{(RAW / file).as_posix()}', file_row_number = true)"
    duckdb.connect().execute(
        f"copy (select {select.format(source=source)}) to '{(folder / file).as_posix()}' "
        "(format parquet)"
    )
    return folder / file


def quiet(_: str) -> None: ...


def fresh(*months: str) -> Store:
    store = Store(settings.name, HOME / "platform")
    shutil.rmtree(store.root, ignore_errors=True)
    for month in months:
        store.add(month, RAW / settings.file_name(month))
    return store


def run(store: Store, *months: str, using: Settings | None = None) -> dict[str, str]:
    return build.rebuild(using or settings, store, list(months), quiet)


def refused(store: Store, path: Path) -> str:
    try:
        return store.add(MONTH, path)
    except Bad as e:
        return f"refused: {e}"


def same_file_twice() -> Any:
    store = fresh(MONTH)
    run(store, MONTH)
    before = store.state(MONTH)
    again = store.add(MONTH, RAW / settings.file_name(MONTH))
    return [again, run(store, MONTH)[MONTH], store.state(MONTH) == before], [
        "same", "already built", True]  # fmt: skip


def half_a_file() -> Any:
    path = damaged("half a file", "* exclude (file_row_number) from {source}")
    whole = path.read_bytes()
    path.write_bytes(whole[: len(whole) // 2])
    store = fresh()
    return [refused(store, path)[:7], store.months()], ["refused", []]


def replaced_month() -> Any:
    store = fresh(MONTH)
    run(store, MONTH)
    first = store.state(MONTH)["built"]["content"]
    path = damaged("a replaced month", "* exclude (file_row_number) from {source} "
                   "where file_row_number >= 100")  # fmt: skip
    came = store.add(MONTH, path)
    waiting = store.state(MONTH)
    still = run(store, MONTH)[MONTH]
    change = moved(settings, store, MONTH)["difference"]["rows"]
    told = status(settings, store, date(2025, 3, 1))["targets"]
    flagged = told["no replaced file is waiting for a person"]["months"]
    store.choose(MONTH, waiting["waiting"][:12])
    rebuilt = run(store, MONTH)[MONTH]
    rows = store.state(MONTH)["built"]["counts"]["in"]["rows"]
    store.choose(MONTH, waiting["chosen"][:12])
    run(store, MONTH)
    back = store.state(MONTH)["built"]["content"] == first
    kept = len(store.state(MONTH)["files"])
    return [came, still, change, flagged, rebuilt, rows, back, kept], [
        "replaced", "already built", -100, [MONTH], "built", waiting["files"][1]["rows"], True, 2,
    ]  # fmt: skip


def unexplained_column() -> Any:
    """Nothing is damaged here: a real file, with the settings as they were before the new fee."""
    old = json.loads(json.dumps(settings.body))
    fee = next(c["name"] for c in old["columns"] if c.get("since") == MONTH)
    old["columns"] = [c for c in old["columns"] if c["name"] != fee]
    del old["total"]["adds"][fee]
    before = Settings(settings.name, old)
    store = fresh("2024-12", MONTH)
    held = run(store, "2024-12", MONTH, using=before)
    explained = run(store, "2024-12", MONTH)
    return [held["2024-12"], held[MONTH], store.table("clean", MONTH).exists(),
            explained[MONTH]], ["built", "hold", True, "built"]  # fmt: skip


def missing_column() -> Any:
    store = fresh(NEXT)
    total = settings.body["total"]["column"]
    store.add(MONTH, damaged("a missing column",
                             f"* exclude (file_row_number, {total}) from {{source}}"))  # fmt: skip
    found = run(store, MONTH, NEXT)
    return [found[MONTH], store.table("clean", MONTH).exists(), found[NEXT]], [
        "stop", False, "built"]  # fmt: skip


def changed_type() -> Any:
    store = fresh()
    total = settings.body["total"]["column"]
    store.add(MONTH, damaged(
        "a changed type", f"* exclude (file_row_number) replace ('$' || {total} as {total}) "
        "from {source}"))  # fmt: skip
    return [run(store, MONTH)[MONTH], store.table("clean", MONTH).exists()], ["stop", False]


def real_type_change() -> Any:
    """Nothing is damaged here: in February 2023 TLC really changed decimals to whole numbers."""
    store = fresh("2023-01", "2023-02")
    found = run(store, "2023-01", "2023-02")
    return list(found.values()), ["built", "built"]


def unreadable_value() -> Any:
    code = next(c["name"] for c in settings.columns if c["name"] == "ratecodeid")
    path = damaged(
        "unreadable values", f"* exclude (file_row_number) replace (case when file_row_number < 3 "
        f"then 1.5 else {code}::double end as {code}) from {{source}}")  # fmt: skip
    store = fresh()
    store.add(MONTH, path)
    done = run(store, MONTH)[MONTH]
    built = store.state(MONTH)["built"]
    counts = built["counts"]
    whole = all(counts["in"][k] == counts["kept"][k] + counts["set_aside"][k] for k in counts["in"])
    return [done, built["reasons"].get(f"unreadable {code}"), whole], ["built", 3, True]


def stopped_halfway() -> Any:
    store = fresh(MONTH, NEXT)
    run(store, MONTH)
    before = store.state(MONTH)["built"]
    changed = json.loads(json.dumps(settings.body))
    changed["checks"] = changed["checks"][:-1]  # A new recipe, so the month is built again.
    new, real, moves = Settings(settings.name, changed), os.replace, []

    def crash(a: Any, b: Any) -> None:
        moves.append(b)
        if "part.parquet" in str(b) and sum("part.parquet" in str(m) for m in moves) == 2:
            raise KeyboardInterrupt
        real(a, b)

    build.os.replace = crash  # type: ignore[attr-defined]
    try:
        run(store, MONTH, NEXT, using=new)
        stopped = False
    except KeyboardInterrupt:
        stopped = True
    finally:
        build.os.replace = real  # type: ignore[attr-defined]
    noticed = not build.is_built(store, store.state(MONTH), build.recipe(settings))
    after = run(store, MONTH, NEXT)
    same = store.state(MONTH)["built"]["content"] == before["content"]
    return [stopped, noticed, after, same], [
        True, True, {MONTH: "built", NEXT: "built"}, True]  # fmt: skip


def changed_table() -> Any:
    store = fresh(MONTH)
    run(store, MONTH)
    before = store.state(MONTH)["built"]["content"]
    with store.table("clean", MONTH).open("ab") as f:
        f.write(b"x")
    again = run(store, MONTH)[MONTH]
    return [again, store.state(MONTH)["built"]["content"] == before], ["built", True]


def changed_raw_file() -> Any:
    store = fresh()
    path = damaged("a raw file changed later", "* exclude (file_row_number) from {source}")
    original = path.read_bytes()
    store.add(MONTH, path)
    with store.raw(MONTH, store.state(MONTH)["chosen"]).open("ab") as f:
        f.write(b"x")
    stopped = run(store, MONTH)[MONTH]
    path.unlink()
    path.write_bytes(original)
    return [stopped, store.add(MONTH, path), run(store, MONTH)[MONTH]], [
        "stop", "restored", "built"]  # fmt: skip


def publisher(refuse: set[str], changed: bool, asked: list[str]) -> Any:
    """Stands in for the publisher, with its real files. The real one is never contacted."""
    known = json.loads(Path("results/phase0/source_manifest.json").read_text("utf-8"))["files"]
    about = {f["file"]: f for f in known}

    def get(url: str, method: str) -> tuple[bytes, dict[str, Any]]:
        file = url.rsplit("/", 1)[1]
        month = settings.month_of(file)
        asked.append(f"{method} {month}")
        if month in refuse or file not in about:
            raise urllib.error.HTTPError(url, 403, "Forbidden", Message(), None)
        said = {k: about[file][k] for k in ("last_modified", "etag", "bytes")}
        if changed and method == "HEAD":
            said["etag"] = "a different tag"
        return b"" if method == "HEAD" else (RAW / file).read_bytes(), said

    return get


def fetching(refuse: set[str], changed: bool, today: date) -> tuple[bool, list[str], Store]:
    store, asked = fresh(), list[str]()
    file = RAW / settings.file_name("2026-07")
    store.add("2026-07", file, publisher(set(), False, [])(settings.url("2026-07"), "GET")[1])
    fine = catch_up(settings, store, today, publisher(refuse, changed, asked), quiet_wait, quiet)
    return fine, asked, store


def quiet_wait(_: float) -> None: ...


def catches_up() -> Any:
    _, asked, store = fetching(set(), False, date(2026, 12, 28))
    return [asked, store.months()], [
        ["HEAD 2026-07", "GET 2026-08", "GET 2026-09", "GET 2026-10", "GET 2026-11"],
        ["2026-07", "2026-08", "2026-09", "2026-10"]]  # fmt: skip


def refused_halfway() -> Any:
    fine, asked, store = fetching({"2026-09"}, False, date(2026, 12, 28))
    return [fine, asked, store.months()], [
        False, ["HEAD 2026-07", "GET 2026-08", "GET 2026-09"], ["2026-07", "2026-08"]]  # fmt: skip


def replaced_at_publisher() -> Any:
    _, asked, store = fetching(set(), True, date(2026, 8, 10))
    state = store.state("2026-07")
    return [asked, state["compared"]["result"], len(state["files"])], [
        ["HEAD 2026-07"], "replaced", 1]  # fmt: skip


TESTS: list[tuple[Callable[[], Any], str, str]] = [
    (same_file_twice, "The same file arrives twice", "Nothing changes"),
    (half_a_file, "Half a file arrives", "It is refused and nothing is saved"),
    (replaced_month, "A month is replaced by a different file",
     "Both files are kept. The old one stays in use until a person chooses, and can be restored"),
    (unexplained_column, "A new column nobody has explained (real file, older settings)",
     "That month waits for a person. Others go on"),
    (missing_column, "A column we need is gone", "That month stops. Others go on"),
    (changed_type, "Money arrives as text", "That month stops"),
    (real_type_change, "Codes change from decimals to whole numbers (real, February 2023)",
     "It goes on, because nothing is lost"),
    (unreadable_value, "Three codes can't be read as whole numbers",
     "Those three rows are set aside with the reason, and every cent still matches"),
    (stopped_halfway, "The run is stopped while tables are being put in place",
     "The next run notices, rebuilds the month and gets the same rows"),
    (changed_table, "A finished table is changed by something else",
     "The next run notices and rebuilds the same rows"),
    (changed_raw_file, "A saved raw file is changed by something else",
     "That month stops until the original is added again"),
    (catches_up, "Three months are missing", "They load in order, one at a time"),
    (refused_halfway, "The publisher refuses one of them", "Nothing more is asked for"),
    (replaced_at_publisher, "The publisher says a file has changed",
     "It is reported. Nothing is downloaded"),
]  # fmt: skip
settings = read("green")


def main() -> None:
    out = []
    try:
        for test, broken, safe in TESTS:
            got, want = test()
            out.append({"broken": broken, "safe_result": safe, "passed": got == want,
                        "damaged_copy": test in DAMAGED})  # fmt: skip
            print("ok  " if got == want else f"FAILED {got} instead of {want}", broken, flush=True)
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "note": "Made on purpose, on copies of real green taxi files. Not data, and not in any "
        "table, score or report. A stand-in answered for TLC, which was not contacted.",
        "tests": out}, indent=1) + "\n", "utf-8", newline="\n")  # fmt: skip
    if not all(t["passed"] for t in out):
        raise SystemExit(1)


DAMAGED = {half_a_file, replaced_month, missing_column, changed_type, unreadable_value,
           changed_table, changed_raw_file}  # fmt: skip
if __name__ == "__main__":
    main()
