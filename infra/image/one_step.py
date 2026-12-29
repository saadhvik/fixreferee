"""Run one Lambda step in the real container, with folders in place of S3, DynamoDB and TLC.

Each step is its own container, as in AWS, so a step that is killed leaves only what it saved.
TLC is never contacted: its real files are read from this computer. A test may make the stand-in
refuse a file, or answer as if one had been replaced. No file is changed.
"""

import io
import json
import os
import shutil
import sys
import urllib.error
from datetime import date
from email.message import Message
from pathlib import Path

import handler

HELD, SAVED = Path("/raw"), Path("/saved")
SCENE = json.loads(os.environ.get("SCENE", "{}"))
HAVE = SCENE.get("have", ["2026-08", "2026-09"])
KNOWN = {f["file"]: f for f in json.loads(
    Path("/opt/fixreferee/source_manifest.json").read_text())["files"]}  # fmt: skip


class Store:
    def path(self, key: str) -> Path:
        path = SAVED / "bucket" / key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def record(self, key: dict) -> Path:
        (SAVED / "records").mkdir(exist_ok=True)
        return SAVED / "records" / f"{key['month']}-{key['kind']}"

    def download_file(self, bucket: str, key: str, path: str) -> None:
        shutil.copyfile(self.path(key), path)

    def upload_file(self, path: str, bucket: str, key: str) -> None:
        shutil.copyfile(path, self.path(key))

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_: object) -> None:  # noqa: N803
        self.path(Key).write_bytes(Body)

    def put_item(self, Item: dict) -> None:  # noqa: N803
        if "die_before" in SCENE and SCENE["die_before"] == Item.get("result"):
            sys.exit("RuntimeError: killed on purpose")
        self.record(Item).write_text(json.dumps(Item, default=str))

    def get_item(self, Key: dict, ConsistentRead: bool) -> dict:  # noqa: N803
        found = self.record(Key)
        return {"Item": json.loads(found.read_text())} if found.exists() else {}


class Answer(io.BytesIO):
    headers: Message


def instead_of_tlc(request: object, timeout: int) -> Answer:
    name = request.full_url.split("/")[-1]
    with (SAVED / "asked_tlc_for").open("a") as f:
        f.write(f"{request.get_method()} {name}\n")
    if name[-15:-8] in SCENE.get("refuse", []) or not (HELD / name).exists():
        raise urllib.error.HTTPError(name, 403, "Forbidden", Message(), None)
    head = request.get_method() == "HEAD"
    answer = Answer(b"" if head else (HELD / name).read_bytes())
    answer.headers = Message()
    changed = name[-15:-8] in SCENE.get("replaced", [])
    answer.headers["ETag"] = "a different tag" if changed else KNOWN[name]["etag"]
    answer.headers["Last-Modified"] = KNOWN[name]["last_modified"]
    answer.headers["Content-Length"] = str(KNOWN[name]["bytes"])
    return answer


if not (SAVED / "bucket").exists():
    for held in (f"yellow_tripdata_{month}.parquet" for month in HAVE):
        (SAVED / "bucket/raw").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HELD / held, SAVED / "bucket/raw" / held)
# As if the file came after the container was built, like every file from now on.
listed = Path("/opt/fixreferee/source_manifest.json")
handler.HOME = Path("/tmp")  # noqa: S108
shutil.copytree("/opt/fixreferee", handler.HOME, dirs_exist_ok=True)
shown = [f for n, f in KNOWN.items() if n[-15:-8] not in SCENE.get("not_listed", [])]
(handler.HOME / listed.name).write_text(json.dumps({"files": shown}))
handler.s3 = handler.table = Store()
handler.raw_files = lambda: sorted(f"raw/{p.name}" for p in (SAVED / "bucket/raw").iterdir())
handler.urllib.request.urlopen = instead_of_tlc
handler.today = lambda: date.fromisoformat(SCENE.get("today", "2026-12-29"))
print(json.dumps(getattr(handler, sys.argv[1])(json.loads(sys.argv[2]), None)))
