"""A prediction is worth something only if it can't be changed after the answer is known."""

import hashlib
import json
from pathlib import Path

PAGE = Path("docs/predictions/2027-03-airport-fee.md")
DATA = Path("results/predictions/airport_fee_225.json")
# Set on 29 December 2026. Never update these. A result goes in a new file.
WRITTEN = {
    PAGE: "f2b254fa2f3e1e39e93add2459c8d51ac4f48d43a2575fc1b30913a96563cb5c",
    DATA: "dfb487056d0846c8b9c7e17ea54678bdf2ad431cac2203d794f18e35061bf2e3",
}


def test_the_march_2027_prediction_was_never_edited() -> None:
    for path, sha in WRITTEN.items():
        assert hashlib.sha256(path.read_text("utf-8").encode()).hexdigest() == sha, path


def test_the_page_matches_its_evidence_and_the_frozen_files() -> None:
    text, data = PAGE.read_text("utf-8"), json.loads(DATA.read_text("utf-8"))
    for p in data["predictions"]:
        assert all(p[k] in text for k in ("claim", "right_if", "wrong_if"))
    evidence = json.loads(Path(data["evidence"]["earlier_rises"]).read_text("utf-8"))
    referee = hashlib.sha256(Path(data["tested_with"]["referee"]).read_bytes()).hexdigest()
    assert referee == data["tested_with"]["referee_sha256"]
    for rise in evidence:
        assert rise["verdict"] == "REJECT" and rise["referee_sha256"] == referee
        assert all(f"{r['trips']:,}" in text for r in rise["reject"])
