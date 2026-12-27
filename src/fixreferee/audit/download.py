"""Fetch the published TLC files into an immutable local raw zone.

The list of months comes from the agency's own page, not from a guessed date range, so a
missing month is seen as missing. Each file is recorded with its source URL, fetch time,
Last-Modified header and SHA-256. A file already on disk is verified, never replaced.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

PAGE = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"
HOST = "https://d37ci6vzurychx.cloudfront.net/"
ZONES = HOST + "misc/taxi_zone_lookup.csv"
DOCUMENTS = [
    "https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf",
    "https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf",
    "https://www.nyc.gov/assets/tlc/downloads/pdf/trip_record_user_guide.pdf",
    "https://www.nyc.gov/assets/tlc/downloads/pdf/working_parquet_format.pdf",
    PAGE,
    "https://www.nyc.gov/site/tlc/passengers/taxi-fare.page",
]
FIRST_MONTH = "2022-01"
RAW = Path("data/raw")
MANIFEST = Path("results/phase0/source_manifest.json")
_LINK = re.compile(re.escape(HOST) + r"trip-data/(yellow|green)_tripdata_(\d{4}-\d{2})\.parquet")


def _open(url: str):  # type: ignore[no-untyped-def]
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-https url: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310
    return urllib.request.urlopen(req, timeout=300)  # noqa: S310


def published_files(page_html: str, first_month: str = FIRST_MONTH) -> list[str]:
    """Return the sorted, distinct yellow and green file URLs from first_month onward."""
    return sorted({m.group(0) for m in _LINK.finditer(page_html) if m.group(2) >= first_month})


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url: str, known: dict[str, dict[str, object]]) -> dict[str, object]:
    name = url.rsplit("/", 1)[1]
    dest = RAW / name
    if dest.exists() and name in known:
        if sha256(dest) != known[name]["sha256"]:
            raise RuntimeError(f"{name} on disk does not match the manifest")
        return known[name]
    part = dest.with_suffix(dest.suffix + ".part")
    with _open(url) as r, part.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
        headers = r.headers
    size = part.stat().st_size
    if size != int(headers["Content-Length"] or size):  # web pages may not state a length
        raise RuntimeError(f"{name}: short download, {size} bytes")
    part.replace(dest)
    return {
        "file": name,
        "url": url,
        "bytes": size,
        "last_modified": headers["Last-Modified"],
        "etag": headers["ETag"],
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha256": sha256(dest),
    }


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    known: dict[str, dict[str, object]] = {}
    if MANIFEST.exists():
        known = {e["file"]: e for e in json.loads(MANIFEST.read_text())["files"]}
    with _open(PAGE) as r:
        urls = [*published_files(r.read().decode("utf-8", "replace")), ZONES, *DOCUMENTS]
    with ThreadPoolExecutor(6) as pool:
        files = list(pool.map(lambda u: fetch(u, known), urls))
    MANIFEST.write_text(json.dumps({"page": PAGE, "files": files}, indent=1) + "\n")
    print(f"{len(files)} files, {sum(int(str(f['bytes'])) for f in files) / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
