"""A new file's columns against the settings: continue, hold for a person, or stop.

- continue: we know what every column means, and nothing can be lost.
- hold: the file can be read, but it has a column nobody has explained. A new fee would make the
  charges stop adding up, so a person reads the publisher's notes and updates the settings first.
- stop: a column we need is gone, or its kind has changed. Nothing sensible can be built.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fixreferee.intake.settings import Settings

WHOLE = {"tinyint", "smallint", "integer", "bigint", "utinyint", "usmallint", "uinteger"}
NUMBER = WHOLE | {"float", "double", "hugeint", "ubigint"}


def kind(type_: str) -> str:
    t = type_.lower().split("(")[0]
    if t in NUMBER or t == "decimal":
        return "number"
    return "time" if t.startswith(("timestamp", "date")) else t


@dataclass
class Decision:
    action: str = "continue"
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    columns: list[dict[str, Any]] = field(default_factory=list)


def decide(settings: Settings, month: str, published: list[tuple[str, str]]) -> Decision:
    out = Decision()
    left = {name.lower(): (name, type_) for name, type_ in published}
    stop, hold = [], []
    for c in settings.columns:
        known = [c["name"], *c.get("also", [])]
        found = next((left.pop(k.lower()) for k in known if k.lower() in left), None)
        name, type_ = found or (None, None)
        out.columns.append(
            {"name": c["name"], "type": c["type"], "published": name, "published_type": type_}
        )
        if found is None:
            if month >= c.get("since", "") and not c.get("optional"):
                stop.append(f"{c['name']} is missing")
            continue
        if str(type_).strip('"').upper() == "NULL":
            if not c.get("may_be_empty"):
                stop.append(f"{name} has no values")
            out.notes.append(f"{name} is empty")
            out.columns[-1] |= {"published": None, "published_type": None}
        elif kind(str(type_)) != kind(c["type"]):
            stop.append(f"{name} is now {type_}, not {c['type']}")
        elif str(type_).lower() != c["type"]:
            out.notes.append(f"{name} arrives as {type_}, read as {c['type']}")
        if str(name).lower() != c["name"]:
            out.notes.append(f"{name} is our {c['name']}")
    hold = [f"{name} ({type_}) is new and nobody has explained it" for name, type_ in left.values()]
    out.reasons = stop or hold
    out.action = "stop" if stop else "hold" if hold else "continue"
    return out
