"""Run one Lambda step in the real container, with folders in place of S3, DynamoDB and TLC.

Each step is its own container, as in AWS, so a step that is killed leaves only what it saved.
TLC is never contacted: its real October file is read from this computer.
"""

import io
import json
import shutil
import sys
import urllib.error
from email.message import Message
from pathlib import Path

import handler

HELD, SAVED = Path("/raw"), Path("/saved")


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
        self.record(Item).write_text(json.dumps(Item, default=str))

    def get_item(self, Key: dict, ConsistentRead: bool) -> dict:  # noqa: N803
        found = self.record(Key)
        return {"Item": json.loads(found.read_text())} if found.exists() else {}


class Answer(io.BytesIO):
    headers = Message()


def instead_of_tlc(request: object, timeout: int) -> Answer:
    name = request.full_url.split("/")[-1]
    with (SAVED / "asked_tlc_for").open("a") as f:
        f.write(name + "\n")
    if not (HELD / name).exists():
        raise urllib.error.HTTPError(name, 403, "Forbidden", Message(), None)
    return Answer((HELD / name).read_bytes())


if not (SAVED / "bucket").exists():
    for held in ("yellow_tripdata_2026-08.parquet", "yellow_tripdata_2026-09.parquet"):
        (SAVED / "bucket/raw").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HELD / held, SAVED / "bucket/raw" / held)
handler.s3 = handler.table = Store()
handler.raw_files = lambda: sorted(f"raw/{p.name}" for p in (SAVED / "bucket/raw").iterdir())
handler.urllib.request.urlopen = instead_of_tlc
print(json.dumps(getattr(handler, sys.argv[1])(json.loads(sys.argv[2]), None)))
