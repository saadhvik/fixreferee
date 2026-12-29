"""Read one dataset's settings file, and refuse it if something is missing or misspelt."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FOLDER = Path("datasets")
TYPES = {"bigint", "double", "varchar", "timestamp", "boolean", "date"}
PARTS = {"dataset", "arrival", "columns", "quarantine", "total", "checks", "report"}
ABOUT = {"name", "title", "owner", "publisher", "url", "file", "first_month", "one_row_is",
         "row_key"}  # fmt: skip


@dataclass(frozen=True)
class Settings:
    name: str
    body: dict[str, Any]

    @property
    def columns(self) -> list[dict[str, Any]]:
        return list(self.body["columns"])

    @property
    def money(self) -> list[str]:
        """Every charge, then the total."""
        return [*self.body["total"]["adds"], str(self.body["total"]["column"])]

    def file_name(self, month: str) -> str:
        return str(self.body["dataset"]["file"]).format(month=month)

    def url(self, month: str) -> str:
        return str(self.body["dataset"]["url"]).format(month=month)

    def month_of(self, file: str) -> str:
        """The month in a published file's name."""
        before, after = str(self.body["dataset"]["file"]).split("{month}")
        month = file.removeprefix(before).removesuffix(after)
        if self.file_name(month) != file or len(month) != 7 or not month[:4].isdigit():
            raise ValueError(f"{file} is not named like {self.body['dataset']['file']}")
        return month


def problems(body: dict[str, Any]) -> list[str]:
    out = [f"missing part: {p}" for p in sorted(PARTS - body.keys())]
    out += [f"unknown part: {p}" for p in sorted(body.keys() - PARTS)]
    if out:
        return out
    out += [f"dataset has no {k}" for k in sorted(ABOUT - body["dataset"].keys())]
    names = [c.get("name", "?") for c in body["columns"]]
    out += [f"column listed twice: {n}" for n in sorted({n for n in names if names.count(n) > 1})]
    for c in body["columns"]:
        out += [f"{c.get('name', '?')} has no {k}" for k in ("name", "type", "means", "unit")
                if not c.get(k)]  # fmt: skip
        if c.get("type") not in TYPES:
            out.append(f"{c.get('name', '?')} has an unknown type: {c.get('type')}")
    money = [*body["total"].get("adds", {}), body["total"].get("column")]
    out += [f"not a column: {m}" for m in money if m not in names]
    return out


def read(name: str, folder: Path = FOLDER) -> Settings:
    body = tomllib.loads((folder / f"{name}.toml").read_text("utf-8"))
    if wrong := problems(body):
        raise SystemExit(f"{name}.toml: " + "; ".join(wrong))
    return Settings(name, body)
