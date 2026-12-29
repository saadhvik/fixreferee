"""Run detect and judge inside the real container, with a folder in place of S3 and DynamoDB.

Reads real TLC files already on this computer. Contacts neither AWS nor TLC.
"""

import json
import resource
import shutil
import sys
import threading
import time
from pathlib import Path

import handler

BUCKET = Path("/bucket")
OUT = Path("/tmp/out")  # noqa: S108


class Folder:
    def download_file(self, bucket: str, key: str, path: str) -> None:
        shutil.copyfile(BUCKET / key, path)

    def upload_file(self, path: str, bucket: str, key: str) -> None:
        saved[key] = Path(path).stat().st_size

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> None:  # noqa: N803
        saved[Key] = len(Body)

    def put_item(self, Item: dict) -> None:  # noqa: N803
        items.append(Item)


def watch() -> None:
    """The most memory really in use, leaving out copies of files that Linux can drop."""
    while True:
        stat = dict(x.split() for x in Path("/sys/fs/cgroup/memory.stat").read_text().splitlines())
        peak["in_use"] = max(peak["in_use"], int(stat["anon"]) + int(stat["shmem"]))
        peak["disk"] = max(peak["disk"], shutil.disk_usage("/tmp").used - start_disk)  # noqa: S108
        time.sleep(0.05)


start_disk = shutil.disk_usage("/tmp").used  # noqa: S108
peak = {"in_use": 0, "disk": 0}
threading.Thread(target=watch, daemon=True).start()
saved: dict[str, int] = {}
items: list[dict] = []
handler.s3 = handler.table = Folder()
handler.raw_files = lambda: sorted(f"raw/{p.name}" for p in (BUCKET / "raw").glob("yellow_*"))
name = sys.argv[1]
if len(sys.argv) > 2:  # Before June 2026 the files lack a column the query names.
    bring = handler.bring

    def bring_with_column(folder: Path, new_file: str, count: int) -> list[Path]:
        paths = bring(folder, new_file, count)
        if count == 3:
            shutil.copyfile(BUCKET / "raw" / sys.argv[2], folder / "data" / sys.argv[2])
        return paths

    handler.bring = bring_with_column
event = {"month": name[-15:-8], "file": name}
out: dict = {"file": name, "steps": {}}
for step in (handler.detect, handler.judge):
    start = time.monotonic()
    answer = step(event, None)
    out["steps"][step.__name__] = {
        "seconds": round(time.monotonic() - start, 1),
        "disk_mb": sum(p.stat().st_size for p in handler.TMP.rglob("*") if p.is_file()) // 10**6,
        "answer": answer,
    }
out["peak_memory_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
out["peak_in_use_mb"] = peak["in_use"] // 1024**2
out["peak_disk_mb"] = peak["disk"] // 1024**2
out["peak_with_file_copies_mb"] = int(Path("/sys/fs/cgroup/memory.peak").read_text()) // 1024**2
out["saved_bytes"] = saved
out["records"] = [{k: v for k, v in i.items() if k != "recorded_at"} for i in items]
json.dump(out, sys.stdout, indent=1, default=float)
print()
