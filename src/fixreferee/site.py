"""Build the static site in `site/` from the results files. No JavaScript, no outside requests."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path
from typing import Any

from fixreferee.audit.changes import HELD_OUT_FROM
from fixreferee.readme import NAMES, load, of, values

SITE = Path("site/index.html")
TEMPLATE = Path("site/template.html")
METRICS = {
    "false_approvals": "Bad fixes approved",
    "false_rejections": "Good fixes rejected",
    "sent_to_a_person": "Sent to a person",
}
KINDS = {
    "real-world change": "Real change",
    "reporting problem": "Reporting problem",
    "format change": "Format change",
    "unknown": "Unexplained",
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
VERDICTS = {"APPROVE": "approved", "REJECT": "rejected", "NEEDS_HUMAN": "to a person"}


def words(text: str) -> str:
    """Escaped text, with `backticks` shown as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def bar(share: float, ours: bool) -> str:
    kind = "ours" if ours else "other"
    return (
        '<svg class="bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">'
        f'<rect class="track" width="100" height="10"/>'
        f'<rect class="{kind}" width="{100 * share:.1f}" height="10"/></svg>'
    )


def scoreboard(systems: dict[str, Any]) -> str:
    head = "".join(f'<th scope="col">{t}</th>' for t in METRICS.values())
    rows = []
    for name, shown in NAMES.items():
        cells = []
        for key, title in METRICS.items():
            v = systems[name][key]
            inner = (
                f"<b>{of(v)}</b>{bar(v['count'] / v['of'], name == 'FixReferee')}"
                if v["of"]
                else "<b>None to judge</b>"
            )
            cells.append(f'<td data-title="{title}">{inner}</td>')
        ours = ' class="us"' if name == "FixReferee" else ""
        rows.append(f'<tr{ours}><th scope="row">{shown}</th>{"".join(cells)}</tr>')
    return (
        f'<table class="score"><thead><tr><th scope="col">Check</th>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def groups(by_group: dict[str, Any]) -> str:
    rows = []
    for group, labels in by_group.items():
        cells = []
        for label in ("good", "bad", "unknown"):
            found = labels.get(label, {}).get("FixReferee", {})
            cells.append(
                "<br>".join(f"{n} {VERDICTS[v]}" for v, n in sorted(found.items())) or "none"
            )
        rows.append(
            f'<tr><th scope="row">{escape(group)}</th>'
            + "".join(
                f'<td data-title="{t}">{c}</td>'
                for t, c in zip(("Good fixes", "Bad fixes", "Unknown"), cells, strict=True)
            )
            + "</tr>"
        )
    return (
        '<table class="groups"><thead><tr><th scope="col">Independent group</th>'
        '<th scope="col">Good fixes</th><th scope="col">Bad fixes</th>'
        '<th scope="col">Unknown</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>"
    )


def view(v2: dict[str, Any], v1: dict[str, Any]) -> str:
    return (
        scoreboard(v2["systems"])
        + "<details><summary>FixReferee's verdicts by group</summary>"
        + groups(v2["by_group"])
        + "</details><details><summary>The same count against the older labels</summary>"
        + scoreboard(v1["systems"])
        + "</details>"
    )


def month(text: str) -> str:
    year, number = text.split("-")[:2]
    return f"{MONTHS[int(number) - 1]} {year}"


def day(text: str) -> str:
    parts = text.split("-")
    return f"{int(parts[2])} {month(text)}" if len(parts) == 3 else month(text)


def columns(months: list[dict[str, Any]]) -> str:
    """Four small columns: the share of trips showing the change, month by month."""
    if not any(m.get("in_scope") for m in months):
        return '<p class="nochart">Seen in the file’s own column list</p>'
    out = []
    for i, m in enumerate(months):
        x, share = i * 46, m["matching"] / m["in_scope"] if m.get("in_scope") else None
        tall = 44 * share if share else 0
        if share is None:
            value = "–"
        elif 0 < share < 0.005:
            value = "&lt;1%"
        else:
            value = f"{share:.0%}"
        out.append(
            f'<rect class="col" x="{x + 9}" y="{58 - tall:.1f}" width="24" height="{tall:.1f}"/>'
            f'<text x="{x + 21}" y="{53 - tall:.1f}">{value}</text>'
            f'<text class="when" x="{x + 21}" y="72">{month(m["month"])[:3]}</text>'
        )
    label = ", ".join(
        f"{month(m['month'])} {m['matching'] / m['in_scope']:.1%}" for m in months if m["in_scope"]
    ) if all("in_scope" in m for m in months) else "Share of trips by month"  # fmt: skip
    return (
        f'<svg class="cols" viewBox="0 0 184 76" role="img" aria-label="{label}">'
        f'<line x1="4" x2="180" y1="58.5" y2="58.5"/>{"".join(out)}</svg>'
    )


def timeline(changes: list[dict[str, Any]]) -> str:
    items = []
    for c in sorted(changes, key=lambda c: (c["month"], c["date"])):
        if not c["testable"]:
            used = "Not tested: the right answer can’t be proven"
        elif c["month"] >= HELD_OUT_FROM:
            used = "Held out for the test"
        else:
            used = "Used to build the referee"
        kind = c["label"]
        measure = f'<p class="measure">Share: {words(c["measure"])}</p>' if c["measure"] else ""
        chart = columns(c["months"])
        items.append(
            f"<li><time>{day(c['date'])}</time><div><h3>{words(c['title'])}</h3>"
            f'<p class="tags"><span class="tag {kind.split()[0].split("-")[0]}">{KINDS[kind]}'
            f"</span> {c['taxi'].title()} taxis. {used}.</p>"
            f"{'' if 'nochart' in chart else measure}</div>{chart}</li>"
        )
    return "<ol>" + "".join(items) + "</ol>"


def receipt(trip: dict[str, Any]) -> str:
    lines = "".join(
        f"<tr><td>{c['name']}</td><td>{c['amount']:.2f}</td></tr>"
        for c in trip["charges"]
        if c["amount"]
    )
    when = trip["pickup"]
    return (
        f"<table><caption>New York yellow taxi<br>{day(when[:10])}, {when[11:16]} · "
        f"{trip['miles']} miles</caption><tbody>{lines}</tbody>"
        f"<tfoot><tr><td>Total charged</td><td>${trip['total']:.2f}</td></tr></tfoot></table>"
        f"<p>Row {trip['row']:,} of {trip['file']}, counting from zero</p>"
    )


def build() -> str:
    frozen = load("results/referee/summary.json")
    later = load("results/referee/summary_after_scoring.json")
    rows = [
        r for r in frozen["version_2"]["fixes"] if r["set"] == "tuning" and r["label"] == "good"
    ]
    alone = sum(r["FixReferee"] == "APPROVE" for r in rows)
    parts = values() | {
        "receipt": receipt(load("results/story/receipt.json")),
        "timeline": timeline(load("results/phase0/real_changes.json")),
        "changes": str(len(load("results/phase0/real_changes.json"))),
        "built": view(frozen["version_2"]["tuning"], frozen["version_1"]["tuning"]),
        "held": view(frozen["version_2"]["held_out"], frozen["version_1"]["held_out"]),
        "after": view(later["version_2"]["held_out"], later["version_1"]["held_out"]),
        "good_alone": f"{alone} of {len(rows)}",
        "good_all": f"{len(rows)} of {len(rows)}",
    }
    parts["said"], parts["query_line"] = escape(parts["said"]), escape(parts["query_line"])
    text = TEMPLATE.read_text("utf-8")
    for name in re.findall(r"\{(\w+)\}", text):
        text = text.replace("{" + name + "}", parts[name])
    return text


def main() -> None:
    SITE.write_text(build(), "utf-8", newline="\n")
    print(f"{SITE}: {SITE.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
