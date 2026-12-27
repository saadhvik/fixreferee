"""The site must match the results files, and must not load or run anything from elsewhere."""

import re

from fixreferee.site import SITE, TEMPLATE, build


def test_the_site_is_up_to_date() -> None:
    assert SITE.read_text("utf-8") == build()


def test_no_measured_number_is_typed_into_the_template() -> None:
    body = TEMPLATE.read_text("utf-8").split("<body>")[1]
    text = re.sub(r"<[^>]+>|\{\w+\}", " ", body)
    allowed = {"2022", "0.30", "$0.30", "$1.00", "0"}
    assert set(re.findall(r"\$?\d[\d,.]*\d|\d", text)) <= allowed


def test_the_site_runs_no_code_and_loads_nothing_from_elsewhere() -> None:
    page = SITE.read_text("utf-8")
    assert "<script" not in page
    assert not re.search(r"\son\w+=", page)
    assert "<form" not in page
    assert re.findall(r'(?:src|<link[^>]*href)="([^"]+)"', page) == ["style.css"]
