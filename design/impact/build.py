"""Two designs for the Impact page's main visual, drawn with real numbers from results/analytics."""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def rows(name):
    with (ROOT / f"results/analytics/{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


months = [m["month"] for m in rows("dim_month")]
exposure = {(r["month"], r["rule_id"]): r for r in rows("fact_exposure")}
gaps = {
    r["month"]: r for r in rows("fact_reported_vs_correct") if r["scenario"] == "newest rule missed"
}
rules = rows("dim_rule")
data = {
    "months": months,
    "answered": [m["has_approved_answer"] == "true" for m in rows("dim_month")],
    "newest": [m["newest_rule_id"] for m in rows("dim_month")],
    "total": [float(exposure[m, rules[0]["rule_id"]]["month_charges"]) for m in months],
    "rules": [
        {
            "id": r["rule_id"],
            "name": r["rule_name"],
            "start": r["start_date"],
            "official": r["start_date_is"] == "official date",
            "share": [float(exposure[m, r["rule_id"]]["share_of_month"] or -1) for m in months],
            "charges": [float(exposure[m, r["rule_id"]]["exposed_charges"] or 0) for m in months],
        }
        for r in rules
    ],
    "gap": {
        m: [float(g["missing_charges"]), float(g["missing_charges"]) / float(g["correct_charges"])]
        for m, g in gaps.items()
    },
}
# The first full month after each rule started, with that rule missed.
first = [data["gap"][months[months.index(r["start_date"][:7]) + 1]][1] for r in rules]
data["range"] = [round(100 * min(first)), round(100 * max(first), 1)]
data["what_if"] = {}
for r in rows("fact_what_if"):
    data["what_if"].setdefault(r["month"], {})[r["rules_off"]] = [
        float(r["correct_charges"]),
        float(r["reported_charges"]),
        float(r["missing_charges"]),
        int(r["missing_trips"]),
    ]
style = (ROOT / "web/src/style.css").read_text("utf-8")
page = (HERE / "page.html").read_text("utf-8")
for name in "ab":
    (HERE / f"{name}.html").write_text(
        page.replace("/*STYLE*/", style)
        .replace("/*DATA*/", json.dumps(data))
        .replace("/*WHICH*/", name),
        "utf-8",
        newline="\n",
    )
(HERE / "simulator.html").write_text(
    (HERE / "simulator-page.html")
    .read_text("utf-8")
    .replace("/*STYLE*/", style)
    .replace("/*DATA*/", json.dumps(data)),
    "utf-8",
    newline="\n",
)
