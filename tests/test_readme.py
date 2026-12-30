"""Every number in the README comes from a results file, and the README is up to date."""

import re

from fixreferee.readme import PAGES, build

# Facts about the change, versions, sizes and names. None is a measurement of ours.
ALLOWED = {"$0.30", "$1.00", "2022", "2026", "5.6", "3.12", "6", "3", "1", "10,000,000", "2", "15"}


def test_the_readme_and_chart_match_the_results() -> None:
    for path, text in build().items():
        assert path.read_text("utf-8") == text, f"{path} is out of date"


def test_no_measured_number_is_typed_into_the_template() -> None:
    text = "\n".join(source.read_text("utf-8") for source in PAGES)
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"^\d\. ", "", text, flags=re.MULTILINE)
    text = re.sub(r'width="\d+"', "", text)  # The size of a picture isn't a measurement.
    text = re.sub(r"\]\([^)]*\)|\{\w+\}|https?://\S+", "", text)
    assert set(re.findall(r"\$?\d[\d,.]*\d|\d", text)) <= ALLOWED
