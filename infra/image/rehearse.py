"""Run detect and judge inside the real container, with a folder in place of S3 and DynamoDB.

Reads real TLC files already on this computer. Contacts neither AWS nor TLC.
"""

import json
import resource
import shutil
import sys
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


saved: dict[str, int] = {}
items: list[dict] = []
handler.s3 = handler.table = Folder()
handler.raw_files = lambda: sorted(f"raw/{p.name}" for p in (BUCKET / "raw").glob("yellow_*"))
name = sys.argv[1]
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
out["saved_bytes"] = saved
out["records"] = [{k: v for k, v in i.items() if k != "recorded_at"} for i in items]
json.dump(out, sys.stdout, indent=1, default=float)
print()
