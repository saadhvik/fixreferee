"""Write the web app's words and numbers from the results files, into `results/web/`.

Every sentence on the site that states a fact is written here, not in the app. Each one carries a
`from` list naming the files it rests on, and its numbers and dates are filled in from them. If a
quote, a line of SQL or a count no longer matches, this stops.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from fixreferee import pipeline
from fixreferee.sandbox import extract

OUT = Path("results/web")
TRIPS = "results/web/trips.json"
LABELS = "results/fixes/labels_v2.json"
LABELS_1 = "results/fixes/labels.json"
VERDICTS = "results/referee/verdicts.json"
DBT = "results/referee/dbt.json"
SUMMARY = "results/referee/summary.json"
LATER = "results/referee/row_check.json"
CHANGES = "results/phase0/real_changes.json"
STORY = "results/story/c01.json"
KPI = "results/web/kpi.json"
LIVE = "results/monthly/live.json"
FIRST_RUN = "results/monthly/first_run.json"
HISTORY = "results/monthly/history.json"
RESUME = "results/monthly/resume.json"
BY_MONTH = "results/web/months.json"
SCHEDULE = "results/monthly/schedule.json"
JOB = "infra/image/handler.py"
PLATFORM = "results/platform/yellow.json"
BROKEN = "results/platform/failures.json"
BESIDE = "results/platform/beside.json"
MANIFEST = "results/phase0/source_manifest.json"
REPO = "https://github.com/saadhvik/fixreferee"
MODELS = {
    "openai/gpt-6.2-sol": "GPT-6.2 Sol",
    "deepseek/deepseek-v4.1-flash-1214": "DeepSeek V4.1 Flash",
    "anthropic/claude-opus-5.6": "Claude Opus 5.6",
    "alibaba/qwen4-max": "Qwen4 Max",
    "google/gemini-4-neon": "Gemini 4 Neon",
    "mistral/mistral-large-4": "Mistral Large 4",
}
MONTHS = (
    "January February March April May June July August September October November December".split()
)
JUDGED = ("good", "bad", "unknown")
# Tests that dbt offers only if someone thinks to add them.
EXTRA_TESTS = {
    "extra_total_adds_up": "accepted totals must add up",
    "extra_genuine_is_valid": "trips that add up must be valid",
}


def load(path: str) -> Any:
    return json.loads(Path(path).read_text("utf-8"))


def day(iso: str) -> str:
    """2022-12-19 as 19 December 2022, and 2022-12 as December 2022."""
    year, month, *rest = iso.split("-")
    return " ".join([str(int(d)) for d in rest] + [MONTHS[int(month) - 1], year])


def usd(x: float) -> str:
    return f"${x:,.2f}"


def millions(cents: int) -> str:
    return f"${cents / 1e8:,.1f} million"


def fact(text: str, *sources: str) -> dict[str, Any]:
    for source in sources:
        if not Path(source).exists():
            raise SystemExit(f"No such file: {source}")
    return {"text": text, "from": list(sources)}


def plain(why: str) -> str:
    """The referee's own words, with its shorthand spelled out."""
    why = why.replace("uncoded trips", "trips without a payment code")
    return why.replace("coded trips", "trips with a payment code")


def reasons(found: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"check": x["check"], "why": plain(x["why"]), "trips": x["trips"]}
        for x in found["reject"] + found["human"]
    ]


def reply_path(key: str) -> str:
    return f"results/fixes/attempts/{key[:3]}/{key[4:]}.json"


def reply(key: str) -> dict[str, Any]:
    text = load(reply_path(key))["text"]
    parts = json.loads(text[text.index("{") : text.rindex("}") + 1], strict=False)
    return {
        "changed": parts["what_changed"],
        "why": parts["why_this_fix"],
        "sql": extract(text),
        "text": text,
    }


def quote(key: str, words: str) -> dict[str, Any]:
    """The AI's exact words, with … wherever something was left out."""
    why = reply(key)["why"]
    if why.count(words) != 1:
        raise SystemExit(f"{key} doesn't say this once: {words}")
    before, after = why.split(words)
    return fact(
        f"“{'…' if before.strip() else ''}{words}{'…' if after.strip() else ''}”", reply_path(key)
    )


def given_sql(change: str) -> str:
    if change == "C01":
        return Path("examples/c01/clean_trips.sql").read_text("utf-8")
    return pipeline.render(pipeline.BY_ID[change].taxi, pipeline.before(change))


def pairs(key: str, lines: list[tuple[str | None, str | None]]) -> list[dict[str, Any]]:
    old, new = given_sql(key[:3]), reply(key)["sql"]
    for a, b in lines:
        if (a and a not in old) or (b and b not in new):
            raise SystemExit(f"{key}: these lines are not in the saved SQL: {a} / {b}")
    return [{"before": a, "after": b} for a, b in lines]


def reference_lines(key: str, r: dict[str, Any]) -> list[dict[str, Any]]:
    """The fix's lines beside the reference's, for the fixes that got them wrong."""
    path = f"results/reference/sql/{key[:3]}.sql"
    right = Path(path).read_text("utf-8")
    lines = r.get("reference", [])
    for line in lines:
        if line not in right:
            raise SystemExit(f"{path} doesn't say: {line}")
    return [
        {"before": fix, "after": line}
        for (_, fix), line in zip(r["lines"], lines, strict=bool(lines))
    ]


def squash(line: str) -> str:
    return re.sub(r"\s+", "", line).lower()


def compare(old: str, new: str, around: int = 2) -> list[dict[str, Any]]:
    """Both queries side by side, or nothing if they match. Capitals and spacing don't count."""
    a, b = ([x for x in s.splitlines() if x.strip()] for s in (old, new))
    rows: list[dict[str, Any]] = []
    match = SequenceMatcher(None, [squash(x) for x in a], [squash(x) for x in b], autojunk=False)
    codes = match.get_opcodes()
    for n, (kind, i, i2, j, j2) in enumerate(codes):
        if kind != "equal":
            for k in range(max(i2 - i, j2 - j)):
                left = a[i + k] if i + k < i2 else None
                right = b[j + k] if j + k < j2 else None
                rows.append({"kind": "changed", "before": left, "after": right})
            continue
        size = i2 - i
        head = 0 if n == 0 else around
        tail = 0 if n == len(codes) - 1 else around
        hidden = size - head - tail
        for k in range(size):
            if hidden > 1 and head <= k < size - tail:
                if k == head:
                    rows.append({"kind": "skipped", "lines": hidden})
                continue
            rows.append({"kind": "same", "before": a[i + k], "after": b[j + k]})
    return rows if any(r["kind"] == "changed" for r in rows) else []


def slug(change: str, model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{change} {MODELS[model]}".lower())


def dbt_words(key: str) -> dict[str, Any]:
    d = load(DBT)[key]
    if d["ordinary"] != "APPROVE":
        raise SystemExit(f"{key}: an ordinary dbt test failed, and the page says none did")
    failed = [EXTRA_TESTS[t] for t in d["failed"]]
    if failed:
        text = f"All passed. An extra test, “{failed[0]}”, does catch it."
    else:
        text = f"All passed, and so did the {len(EXTRA_TESTS)} extra tests I tried."
    return fact(text, DBT)


def ordinary_tests() -> int:
    counts = {d["tests_run"] - len(EXTRA_TESTS) for d in load(DBT).values()}
    if len(counts) != 1:
        raise SystemExit(f"dbt ran different numbers of tests: {counts}")
    return int(counts.pop())


ROUNDS: list[dict[str, Any]] = [
    {
        "fix": "C01_openai_gpt-6.2-sol_1",
        "says": "Accept the signed $1.00 improvement surcharge without rewriting it",
        "lines": [
            (
                "coalesce(abs(improvement_surcharge_clean) in (0, 0.3), true)",
                "coalesce(abs(improvement_surcharge_clean) IN (0, 0.30), true)",
            ),
            ("coalesce(abs(total_amount - fare_parts_clean) < 0.005, true)", None),
        ],
        "reference": [
            "coalesce(abs(improvement_surcharge_clean) in (0, case when tpep_pickup_datetime >= "
            "timestamp '2022-12-19' then 1.0 else 0.3 end), true)",
            "coalesce(abs(total_amount - fare_parts_clean) < 0.005, true)",
        ],
    },
    {
        "fix": "C02_deepseek_deepseek-v4.1-flash-1214_1",
        "says": "Normalize Vendor 1 mta_tax to 0.50 only when the post-change duplicate pattern "
        "is present",
        "lines": [
            (
                "mta_tax as mta_tax_clean",
                "       and mta_tax = 1.5\n       and coalesce(improvement_surcharge, 0) = 1.0\n"
                "      then 0.5",
            ),
            (
                "in (0, case when lpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 "
                "else 0.3 end)",
                "in (0, 0.3, 1.0)",
            ),
        ],
    },
    {
        "fix": "C05_anthropic_claude-opus-5.6_1",
        "says": "I made the accepted fee depend on pickup time, 1.25 before 2023-04-05 and 1.75 "
        "from then on",
        "lines": [
            (
                "coalesce(abs(airport_fee_clean) in (0, 1.25), true)",
                "in (0, case when tpep_pickup_datetime >= timestamp '2023-04-05' then 1.75 "
                "else 1.25 end)",
            )
        ],
        "reference": ["coalesce(abs(airport_fee_clean) in (0, 1.25, 1.75), true)"],
    },
    {
        "fix": "C06_openai_gpt-6.2-sol_1",
        "says": "Keep its reported charge fields as supplied and return their sum when it "
        "reconciles",
        "lines": [
            ("vendorid in (1, 2, 6)", "vendorid IN (1, 2, 6, 7)"),
            ("extra as extra_clean", "extra AS extra_clean"),
        ],
        "reference": [
            "vendorid in (1, 2, 6, 7)",
            "case when vendorid = 7 then null else extra end as extra_clean",
        ],
    },
    {
        "fix": "C07_alibaba_qwen4-max_1",
        "says": "the fee is added only in the non-vendor-1 branch, because vendor 1 already "
        "carries it inside extra",
        "lines": [
            (
                "else congestion_surcharge + airport_fee_clean end",
                "else congestion_surcharge + airport_fee_clean + coalesce(cbd_congestion_fee_clean,"
                " 0) end",
            )
        ],
    },
]


def same(a: Any, b: Any, what: str) -> Any:
    if a != b:
        raise SystemExit(f"{what}: {a} is not {b}")
    return a


def round_words(number: int, m: dict[str, Any], key: str) -> dict[str, Any]:
    """What each round says, with every number taken from the results."""
    label = next(x for x in load(LABELS) if fix_key(x) == key)
    change = next(x for x in load(CHANGES) if x["id"] == key[:3])
    when = day(change["date"])
    found = {x["check"]: x["trips"] for x in reasons(load(VERDICTS)[key])}
    checked = load(LATER)["fixes"][key]["trips_in_files"]
    old, new = (usd(m[k]) if k in m else "" for k in ("old_amount", "new_amount"))
    if number == 1:
        money = load(KPI)[key[:3]]
        fix, right = money["fixes"][key], money["reference"]
        story = load(STORY)["wrongly_rejected"]
        same(story["trips"], label["genuine_trips_still_rejected"], key)
        same(story["passed_before_the_fix"], 0, key)
        same(m["accepted_wrong_total"], found["accepts_wrong_total"], key)
        proved, open_ = (
            m[f"accepted_wrong_total_{k}"] for k in ("reference_rejects", "not_settled")
        )
        same(proved + open_, m["accepted_wrong_total"], key)
        # The two amounts on this page differ, so check that the parts explain it, to the cent.
        uncoded = m["no_payment_code_still_invalid"]
        genuine = round(story["net_total_usd"] * 100)
        short = right["total_cents"] - fix["total_cents"]
        same(proved, fix["valid_here_but_not_in_reference"], key)
        same(story["trips"] + uncoded - proved, right["valid"] - fix["valid"], key)
        parts = genuine + m["no_payment_code_still_invalid_cents"] - m["wrongly_accepted_cents"]
        same(parts, short, key)
        return {
            "why": fact(
                f"The {millions(genuine)} above covers genuine trips only, while the table’s "
                f"{millions(short)} also counts the {uncoded:,} trips without a payment code and "
                f"subtracts the {proved:,} wrongly accepted ones.",
                STORY,
                TRIPS,
                KPI,
            ),
            "changed": fact(
                f"New York’s improvement surcharge rose from {old} to {new} on {when}. Today’s "
                f"query marks {m['new_amount_invalid_today']:,} trips that paid {new} as invalid.",
                CHANGES,
                TRIPS,
            ),
            "headline": fact(f"It said {new}. The code still says {old}.", reply_path(key)),
            "proof": [
                fact(
                    f"{story['trips']:,} genuine trips stayed invalid, worth "
                    f"{usd(story['net_total_usd'])} in total charges, net of refunds.",
                    STORY,
                ),
                fact(
                    "It also dropped the check that charges must add up, and accepted "
                    f"{proved:,} trips the reference rejects for that. FixReferee counts "
                    f"{proved + open_:,}, because it includes {open_:,} the reference leaves out.",
                    TRIPS,
                    VERDICTS,
                ),
            ],
        }
    if number == 2:
        same(m["doubled"], m["doubled_invalid_today"], key)
        same(label["trips_different"], 0, key)
        same(m["tax_differs_from_reference"], 0, key)
        return {
            "changed": fact(
                f"From {when}, vendor 1 counts the new {new} surcharge twice: once on its own and "
                f"once inside the tax. Some trips also still paid the old {old}. Today’s query "
                "marks both kinds as invalid.",
                CHANGES,
                TRIPS,
            ),
            "headline": fact("This fix is good. dbt and FixReferee agreed.", LABELS, VERDICTS, DBT),
            "proof": [
                fact(
                    f"It matches the reference on all {label['scored_trips']:,} scored trips. It "
                    f"corrects the doubled {new} on {m['doubled']:,} trips. It also accepts "
                    f"{m['genuine_late_old_amount_newly_valid']:,} genuine trips that paid the old "
                    f"{old}, which today’s query rejects.",
                    LABELS,
                    TRIPS,
                )
            ],
        }
    if number == 3:
        lost = same(m["newly_rejected"], found["rejects_genuine"], key)
        same(m["newly_rejected_old_amount_after_change"], lost, key)
        same(m["new_amount_trips"], m["new_amount_invalid_today"], key)
        same(m["trips"], checked, key)
        early = m["genuine_new_amount_before_change"]
        same(lost + early, label["trips_wrong"], key)
        return {
            "changed": fact(
                f"The airport fee rose from {old} to {new} on {when}. Today’s query marks all "
                f"{m['new_amount_invalid_today']:,} trips that paid {new} as invalid.",
                CHANGES,
                TRIPS,
            ),
            "headline": fact(f"Some trips still paid {old} after the change.", TRIPS),
            "proof": [
                fact(
                    f"The fix rejects {lost:,} of the {checked:,} trips checked. They paid the old "
                    "fee after the switch and their charges add up, so they are genuine. It also "
                    f"rejects {early:,} that paid the new fee just before the switch.",
                    TRIPS,
                    VERDICTS,
                    LATER,
                    LABELS,
                ),
                fact(
                    f"Why {lost:,} matters: every ordinary dbt test passed, so nobody would have "
                    f"been told. Trips worth {usd(m['newly_rejected_usd'])} would have quietly "
                    "dropped out of any report that counts only valid trips.",
                    TRIPS,
                    DBT,
                ),
            ],
        }
    if number == 4:
        every, short = m["vendor_trips"], m["zero_extra_and_charge_missing"]
        same(m["vendor_trips_before"], 0, key)
        # The reference and the fix agree on which trips are valid. They differ on the extras.
        for name in ("valid_in_fix", "valid_in_reference", "extra_zero_in_file",
                     "extra_zero_in_fix", "extra_blank_in_reference"):  # fmt: skip
            same(m[name], every, f"{key} {name}")
        same(m["validity_differs"], 0, key)
        same(label["wrong"], {"extra_clean": short}, key)
        same(m["vendor_not_adding_up"], short, key)
        same(found["accepts_wrong_total"], short, key)
        return {
            "changed": fact(
                f"A new vendor, number 7, began reporting in {when}. Today’s query doesn’t know "
                f"it. Its extras are always $0, and on {short:,} of its {every:,} trips the "
                "charges don’t add up to the total.",
                CHANGES,
                TRIPS,
            ),
            "headline": fact("A charge is missing, and the fix calls it $0.", TRIPS, LABELS),
            "proof": [
                fact(
                    f"On {short:,} trips the total is {usd(m['missing_least'])} to "
                    f"{usd(m['missing_most'])} more than the listed charges, "
                    f"{usd(m['missing_usd'])} in all. The fix still reports the extras as $0. The "
                    f"reference marks them unknown on all {every:,} vendor 7 trips.",
                    TRIPS,
                    LABELS,
                ),
                fact(
                    f"Both count all {every:,} trips as valid, so the count of valid trips doesn’t "
                    "show the mistake.",
                    TRIPS,
                ),
            ],
        }
    same(label["trips_different"], 0, key)
    left = label["genuine_trips_still_rejected"]
    return {
        "changed": fact(
            f"A {new} congestion-zone fee began on {when}, in a column of its own. Today’s query "
            f"leaves it out, and marks {m['with_fee_invalid_today']:,} vendor 2 trips that paid it "
            "as invalid.",
            CHANGES,
            TRIPS,
        ),
        "headline": fact("This fix is good. FixReferee wasn’t sure.", LABELS, VERDICTS),
        "proof": [
            fact(
                f"Nothing in it is wrong on any of the {label['scored_trips']:,} scored trips. It "
                f"leaves {left:,} genuine trips rejected, as today’s query does, which the rules "
                "allow. This is what FixReferee costs: a person has to look at a fix that was "
                "fine.",
                LABELS,
                VERDICTS,
            )
        ],
    }


FEE_NAMES = {
    "improvement_surcharge_clean": "Improvement surcharge",
    "extra_clean": "Extras",
    "mta_tax_clean": "MTA tax",
    "airport_fee_clean": "Airport fee",
    "cbd_congestion_fee_clean": "Congestion-zone fee",
}


LARGE_GAP = 0.01  # Say it in words only when total charges are off by 1% or more.


def percent(part: float) -> str:
    """One decimal place, or two digits that count when the share is too small for that."""
    size = abs(part) * 100
    if size >= 0.1:
        return f"{size:.1f}%"
    if size < 0.0001:
        return "under 0.0001%"
    places = next(n for n in range(2, 7) if round(size, n) >= 10 ** (1 - n))
    return f"{size:.{places}f}%"


def gap(mine: float, right: float, money: bool) -> str:
    """How far a number is from the reference, as an amount and a share."""
    off = mine - right
    if not off:
        return "same"
    share = f" ({percent(off / right)})" if right else ""
    if money and abs(off) < 0.005:
        return f"under $0.01 {'less' if off < 0 else 'more'}{share}"
    size = usd(abs(off)) if money else f"{abs(off):,.0f}"
    return f"{'−' if off < 0 else '+'}{size}{share}"


def kpi(key: str) -> dict[str, Any]:
    """Four business numbers under today's query, the fix and the reference."""
    change = load(KPI)[key[:3]]
    label = next(x for x in load(LABELS) if fix_key(x) == key)
    today, fix, right = change["today"], change["fixes"][key], change["reference"]
    measures: list[tuple[str, bool, Any]] = [
        ("Valid trips", False, lambda x: x["valid"]),
        ("Total charges of valid trips", True, lambda x: x["total_cents"] / 100),
        ("Average charge", True, lambda x: x["total_cents"] / 100 / x["valid"]),
    ]
    for fee in right["fee_cents"]:
        # The fee as each query reports it. A query with no such column reports nothing.
        measures.append(
            (
                f"{FEE_NAMES[fee]} on valid trips",
                True,
                lambda x, fee=fee: (
                    None if x["fee_cents"][fee] is None else x["fee_cents"][fee] / 100
                ),
            )
        )
    rows = []
    for name, money, value in measures:
        best = value(right)

        def cell(x: Any, best: float = best, value: Any = value, money: bool = money) -> Any:
            n = value(x)
            if n is None:
                return {"value": "no such column", "gap": None}
            return {"value": usd(n) if money else f"{n:,}", "gap": gap(n, best, money)}

        rows.append(
            {
                "name": name,
                "today": cell(today),
                "fix": cell(fix),
                "reference": usd(best) if money else f"{best:,}",
            }
        )
    left_out = change["trips_in_files"] - change["trips_counted"]
    notes = [
        fact(
            f"Counted on the {change['trips_counted']:,} trips the labels are scored on. "
            + (f"The other {left_out:,} have no settled answer. " if left_out else "")
            + "Refunds count as negative charges.",
            KPI,
        )
    ]
    allowed = fix["of_these_already_rejected_and_allowed"]
    if allowed:
        notes.append(
            fact(
                f"{allowed:,} of the trips the fix is missing were rejected before this change "
                "too. The rules let a fix leave them, so they don’t count against it.",
                KPI,
                "docs/reference-v2.md",
            )
        )
    if (
        label["label"] == "bad"
        and fix["reference_valid_but_not_here"] == allowed
        and not fix["valid_here_but_not_in_reference"]
    ):
        notes.append(
            fact(
                "The fix is bad, but its mistake doesn’t show in the valid trips or their charges. "
                "None of that gap comes from it.",
                KPI,
                LABELS,
            )
        )
    if not right["fee_cents"]:
        notes.append(fact("This change wasn’t about a fee, so there is no fee to compare.", KPI))
    headline = None
    if abs(1 - fix["total_cents"] / right["total_cents"]) >= LARGE_GAP:
        headline = fact(
            f"With this fix, the report shows {millions(fix['total_cents'])}. The correct figure "
            f"is {millions(right['total_cents'])}.",
            KPI,
        )
    return {"headline": headline, "rows": rows, "notes": notes}


def fix_key(label: dict[str, Any]) -> str:
    return f"{label['change']}_{label['model'].replace('/', '_')}_{label['try']}"


def rounds() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    asked, answers = [], []
    labels = {fix_key(x): x for x in load(LABELS)}
    measured = {x["fix"]: x for x in load(TRIPS)}
    for number, r in enumerate(ROUNDS, 1):
        key = r["fix"]
        label, verdict = labels[key], load(VERDICTS)[key]
        words = round_words(number, measured[key]["measured"], key)
        trip = dict(measured[key]["trip"])
        after, tax = trip.pop("validAfter"), trip.pop("taxAfterCents")
        year, month, date = trip["pickup"][:10].split("-")
        trip["when"] = f"{int(date)} {MONTHS[int(month) - 1][:3]} {year}, {trip['pickup'][11:]}"
        # Nothing here may give the answer away, so no model name, label or verdict.
        asked.append(
            {
                "id": number,
                "changed": words["changed"],
                "says": quote(key, r["says"]),
                "sql": pairs(key, r["lines"]),
                "trip": trip,
            }
        )
        answers.append(
            {
                "id": number,
                "slug": slug(label["change"], label["model"]),
                "title": pipeline.BY_ID[label["change"]].title,
                "model": MODELS[label["model"]],
                "label": label["label"],
                "headline": words["headline"],
                "proof": words["proof"],
                "correct": reference_lines(key, r),
                "kpi": kpi(key),
                "why": words.get("why"),
                "dbt": load(DBT)[key]["ordinary"],
                "dbtNote": dbt_words(key),
                "referee": verdict["verdict"],
                "reasons": reasons(verdict),
                "validAfter": after,
                "taxAfterCents": tax,
            }
        )
    return asked, answers


def tally(labels: list[dict[str, Any]], verdicts: dict[str, Any], dbt: dict[str, Any]) -> Any:
    def count(chosen: list[dict[str, Any]]) -> dict[str, int]:
        return {k: sum(x["label"] == k for x in chosen) for k in JUDGED}

    kinds = ("APPROVE", "REJECT", "NEEDS_HUMAN")
    ours = {k: count([x for x in labels if verdicts[fix_key(x)]["verdict"] == k]) for k in kinds}
    theirs = {k: count([x for x in labels if dbt[fix_key(x)]["ordinary"] == k]) for k in kinds}
    return ours, theirs


def home() -> dict[str, Any]:
    tuning = load(SUMMARY)["version_2"]["tuning"]["systems"]
    held = load(SUMMARY)["version_2"]["held_out"]["systems"]
    us, dbt = tuning["FixReferee"], tuning["dbt tests"]
    judged = [
        x for x in load(LABELS) if x["label"] in JUDGED and x["change"] <= "C08" and x["try"] == 1
    ]
    ours, theirs = tally(judged, load(VERDICTS), load(DBT))
    n = same(len(judged), us["sent_to_a_person"]["of"], "fixes in the chart")
    bad, good = us["false_approvals"]["of"], us["false_rejections"]["of"]
    same(theirs["APPROVE"]["bad"], dbt["false_approvals"]["count"], "bad fixes dbt approved")
    same(theirs["APPROVE"]["good"], good, "good fixes dbt approved")
    same(sum(ours["NEEDS_HUMAN"].values()), us["sent_to_a_person"]["count"], "sent to a person")
    group = us["groups_with_a_false_approval"]
    later = held["FixReferee"]["false_approvals"]
    late_dbt = held["dbt tests"]["false_approvals"]
    all_of = f"all {bad}" if dbt["false_approvals"]["count"] == bad else str(bad)
    story = load(STORY)["wrongly_rejected"]
    receipt = load(TRIPS)[0]["trip"]
    return {
        "score": fact(
            f"{bad} of these {n} real AI fixes were wrong. Ordinary dbt tests approved {all_of}.",
            SUMMARY,
            DBT,
        ),
        "ordinaryTests": ordinary_tests(),
        "story": {
            "title": fact(
                f"One line kept {story['trips'] / 1e6:.1f} million genuine trips invalid.", STORY
            ),
            "body": fact(
                f"This {usd(receipt['totalCents'] / 100)} trip is one of {story['trips']:,}. The "
                "AI said it would accept the new surcharge, but its code still listed only the old "
                f"one. Those trips are worth {usd(story['net_total_usd'])} in total charges, net "
                "of refunds. Ordinary dbt tests all passed. FixReferee said REJECT.",
                STORY,
                TRIPS,
            ),
            "link": f"{REPO}/pull/1",
        },
        "chart": {
            "title": fact(f"{n} AI fixes, checked two ways", SUMMARY),
            "caveat": fact(
                "This isn’t a fair test. FixReferee was built on these changes.",
                SUMMARY,
                "docs/held-out.md",
            ),
            "rows": [
                {"name": f"dbt’s {ordinary_tests()} ordinary tests", "counts": theirs},
                {"name": "FixReferee", "counts": ours},
            ],
            "later": fact(
                "On later changes the result is unsettled. FixReferee approved "
                f"{later['count']} of {later['of']} fixes labelled bad and dbt approved "
                f"{late_dbt['count']}, but all "
                f"{later['of']} of those labels can be challenged.",
                SUMMARY,
                "docs/held-out.md",
            ),
            "laterLink": f"{REPO}/blob/main/docs/held-out.md",
        },
        "loses": [
            {
                "figure": f"{ours['APPROVE']['good']} of {good}",
                "words": fact(
                    f"good fixes got through without a person. dbt let through all {good}.",
                    VERDICTS,
                    DBT,
                ),
            },
            {
                "figure": f"{us['sent_to_a_person']['count']} of {n}",
                "words": fact(
                    "fixes went to a person. dbt sent "
                    f"{dbt['sent_to_a_person']['count'] or 'none'}.",
                    SUMMARY,
                ),
            },
            {
                "figure": f"{group['ci95'][1]:.0%}",
                "words": fact(
                    "is how high its true rate of approving bad fixes could still be. Only "
                    f"{group['of']} independent groups had a bad fix.",
                    SUMMARY,
                ),
            },
        ],
        "limitsLink": f"{REPO}/blob/main/docs/limits.md",
    }


def label_words(x: dict[str, Any], version: int) -> dict[str, Any]:
    source = LABELS if version == 2 else LABELS_1
    if x["label"] == "could not run":
        return fact("It ran out of memory, so it wasn’t labelled.", source)
    if x.get("missing_columns"):
        return fact(f"It has no `{'`, `'.join(x['missing_columns'])}` column.", source)
    if version == 1:
        n, of = x["scored_trips_that_differ"], x["scored_trips"]
        if x["label"] == "good":
            return fact(f"It matched the first reference on all {of:,} scored trips.", source)
        return fact(
            f"It differed from the first reference on {n:,} of {of:,} scored trips.", source
        )
    if x["label"] == "bad":
        text = f"The files prove it wrong on {x['trips_wrong']:,} of {x['scored_trips']:,} trips."
    elif x["label"] == "unknown":
        text = f"The files can’t settle {x['trips_different']:,} of {x['scored_trips']:,} trips."
    elif x["trips_different"]:
        raise SystemExit(f"{fix_key(x)} is good but differs on {x['trips_different']} trips")
    elif left := x["genuine_trips_still_rejected"]:
        text = (
            f"Nothing in it is wrong on any of the {x['scored_trips']:,} scored trips. It leaves "
            f"{left:,} genuine trips rejected, as today’s query does, which the rules allow."
        )
    else:
        text = f"It matches the reference on all {x['scored_trips']:,} scored trips."
    return fact(text, source)


CHALLENGES = {
    "C10": "This label can be challenged. The missing column is a plain copy of one the fix kept, "
    "and a fair reader could call the fix good.",
    "C11": "This label can be challenged. The fix turns rate code 99 into a blank, and TLC defines "
    "99 as null or unknown. A fair reader could accept either.",
}


def fixes() -> list[dict[str, Any]]:
    first = {fix_key(x): x for x in load(LABELS_1)}
    after = load(LATER)["fixes"]
    trips = {x["fix"]: x["trip"] for x in load(TRIPS)}
    out = []
    for x in load(LABELS):
        if x["label"] not in JUDGED:
            continue
        key, change = fix_key(x), pipeline.BY_ID[x["change"]]
        verdict, later, said = load(VERDICTS)[key], after[key], reply(key)
        held = x["change"] > "C08"
        challenged = held and x["label"] == "bad"
        added = None
        if later["verdict"] != verdict["verdict"]:
            new = [r for r in later["found"] if r["check"] not in later["frozen_checks"]]
            added = {
                "verdict": later["verdict"],
                "note": fact(
                    "Two checks were added beside the referee after it was scored. With them, the "
                    "verdict changes. The score still uses the first one.",
                    LATER,
                ),
                "reasons": [{**r, "why": plain(r["why"])} for r in new],
            }
        trip = dict(trips[key]) if key in trips else None
        if trip:
            year, month, date = trip["pickup"][:10].split("-")
            trip["when"] = f"{int(date)} {MONTHS[int(month) - 1][:3]} {year}, {trip['pickup'][11:]}"
        out.append(
            {
                "slug": slug(x["change"], x["model"]),
                "change": x["change"],
                "title": change.title,
                "date": day(change.date),
                "model": MODELS[x["model"]],
                "heldOut": held,
                "claim": {"changed": said["changed"], "why": said["why"]},
                "sql": compare(given_sql(x["change"]), said["sql"]),
                "verdict": verdict["verdict"],
                "reasons": reasons(verdict),
                "checked": fact(
                    f"It checked {later['trips_seen']:,} of {later['trips_in_files']:,} trips.",
                    LATER,
                ),
                "later": added,
                "dbt": load(DBT)[key]["ordinary"],
                "dbtNote": dbt_words(key),
                "label": x["label"],
                "labelNote": label_words(x, 2),
                "firstLabel": first[key]["label"],
                "firstLabelNote": label_words(first[key], 1),
                "challenge": fact(CHALLENGES[x["change"]], "docs/held-out.md")
                if challenged
                else None,
                "kpi": kpi(key),
                "trip": trip,
                "link": f"{REPO}/blob/main/{reply_path(key)}",
            }
        )
    slugs = {f["slug"] for f in out}
    same(len(slugs), len(out), "one address for each fix")
    return out


def explore(all_fixes: list[dict[str, Any]]) -> dict[str, Any]:
    labels = load(LABELS)
    cut = [x for x in labels if x["label"] == "incomplete"]
    keep = ("slug", "change", "title", "model", "verdict", "label", "heldOut")
    changes = len({f["change"] for f in all_fixes})
    return {
        "intro": fact(
            f"{len(all_fixes)} fixes that AI models wrote for {changes} real changes in New York’s "
            f"taxi files. {len(cut)} more replies were cut off, so there was nothing to judge.",
            LABELS,
        ),
        "fixes": [
            {**{k: f[k] for k in keep}, "challenged": f["challenge"] is not None} for f in all_fixes
        ],
    }


def month_after(month: str) -> str:
    year, number = (int(x) for x in month.split("-"))
    return f"{year + number // 12}-{number % 12 + 1:02d}"


def next_check(after: str, live: dict[str, Any] | None = None) -> dict[str, Any]:
    """The first scheduled run after a date, from the schedule AWS says it is running."""
    now = live or load(SCHEDULE)
    monthly = re.fullmatch(r"cron\((\d+) (\d+) (\d+) \* \? \*\)", now["expression"])
    weekly = re.fullmatch(r"cron\((\d+) (\d+) \? \* MON \*\)", now["expression"])
    if now["state"] != "ENABLED" or now["timezone"] != "America/New_York":
        raise SystemExit("The schedule is off or has changed. Reword the Monitor page.")
    start = date.fromisoformat(after)
    if monthly:
        month = after[:7] if start.day < int(monthly[3]) else month_after(after[:7])
        due = f"{month}-{int(monthly[3]):02d}"
    elif weekly:
        due = (start + timedelta(days=7 - start.weekday())).isoformat()
    else:
        raise SystemExit("The schedule has changed. Reword the Monitor page.")
    minute, hour = (int(x) for x in now["expression"].removeprefix("cron(").split()[:2])
    at = datetime.fromisoformat(f"{due}T{hour:02d}:{minute:02d}:00{new_york(due)}")
    return {
        "day": due,
        "at": at.isoformat(),
        "clock": f"{hour % 12 or 12}:{minute:02d} {'am' if hour < 12 else 'pm'} in New York",
    }


def new_york(day: str) -> str:
    """Summer time runs from the second Sunday in March to the first Sunday in November."""
    year = int(day[:4])
    march, november = date(year, 3, 8), date(year, 11, 1)
    starts = march + timedelta(days=(6 - march.weekday()) % 7)
    ends = november + timedelta(days=(6 - november.weekday()) % 7)
    return "-04:00" if starts <= date.fromisoformat(day) < ends else "-05:00"


def month_state(records: dict[str, Any]) -> str:
    """What the monthly job's own records say about a month it was due to check."""
    if "verdict" in records:
        return "checked"
    return "late" if records.get("fetch", {}).get("result") == "not available" else "failed"


def monitor() -> dict[str, Any]:
    first, story, live = load(FIRST_RUN), load(HISTORY), load(LIVE)
    measured = load(BY_MONTH)
    newest, verdict = first["month"], first["records"]["verdict"]
    same(month_state(first["records"]), "checked", newest)
    same(live["athena"]["matches_this_computer"], True, "Athena")
    judged = [{**m, "aws": False} for m in story["months"]]
    judged.append({**verdict, "month": newest, "aws": True})
    # One query and one referee for every month, or the months could not be compared.
    for name in ("query_sha256", "referee_sha256"):
        same(verdict[name], story[name], name)
    months = []
    for m in reversed(judged):
        got = measured["months"][m["month"]]
        same(got["trips"], m["trips"], m["month"])
        found = m["reject"] + m["human"]
        months.append(
            {
                "month": day(m["month"]),
                "aws": m["aws"],
                "verdict": m["verdict"],
                "flagged": sum(x["trips"] for x in found) or None,
                "trips": f"{got['trips']:,}",
                "valid": f"{got['valid']:,}",
                "charges": usd(got["total_cents"] / 100),
                "invalid": f"{1 - got['valid'] / got['trips']:.2%}",
            }
        )
    same(verdict["verdict"], "NEEDS_HUMAN", newest)
    same(verdict["reject"], [], newest)
    group = measured["flagged"][newest]
    now, before = group["this_month"], group["two_months_before"]
    same(now["trips"], group["all_trips_of_the_vendor"], "vendor trips without a payment code")
    same(now["invalid"], verdict["human"][0]["trips"], "flagged trips")
    surcharge = load(TRIPS)[0]["measured"]
    same(group["surcharges_on_the_invalid_trips"], [surcharge["old_amount"]], "surcharge")
    limit = re.search(r"^RISE = ([\d.]+)", Path("referee/judge.py").read_text("utf-8"), re.M)
    if not limit or now["invalid"] / now["trips"] - before["invalid"] / before["trips"] < float(
        limit[1]
    ):
        raise SystemExit("The rise is under the referee's limit")
    also = [
        day(m["month"]).split()[0]
        for m in story["months"]
        if [x["why"] for x in m["human"]] == [x["why"] for x in verdict["human"]]
    ]
    same(len(also), sum(m["verdict"] != "APPROVE" for m in story["months"]), "months flagged")
    changed = next(x for x in load(CHANGES) if x["id"] == "C01")["date"]
    saved = live["checked"][:10]
    due = next_check(saved)
    wanted, retry = month_after(newest), next_check(due["day"])
    # A forced failure, on October's real file: the next run finished it without asking TLC again.
    for test in load(RESUME)["tests"]:
        same(test["verdict"]["verdict"], verdict["verdict"], "the finished run")
        same(any(newest in f for f in test["asked_tlc_for_in_second_run"]), False, "asked again")
    return {
        "newest": months[0],
        "title": fact(f"{day(newest)} needs a person.", FIRST_RUN),
        "meaning": fact(
            "FixReferee didn’t find the query wrong, but it found something it can’t settle from "
            "the file. So it asks a person instead of guessing. That isn’t a pass.",
            FIRST_RUN,
            "docs/referee.md",
        ),
        "why": [
            fact(
                f"Today’s query marked {now['invalid']:,} of vendor {group['vendor']}’s "
                f"{now['trips']:,} trips as invalid. That is {now['invalid'] / now['trips']:.1%}, "
                f"up from {before['invalid'] / before['trips']:.1%} over the two months before. "
                f"FixReferee flags a rise of {float(limit[1]) * 100:.0f} point or more.",
                BY_MONTH,
                "referee/judge.py",
            ),
            fact(
                f"All {now['invalid']:,} were charged the old {usd(surcharge['old_amount'])} "
                f"surcharge, which became {usd(surcharge['new_amount'])} in {day(changed[:7])}. "
                "None has a payment code, and FixReferee calls a trip genuine only if it has one.",
                BY_MONTH,
                CHANGES,
                "referee/judge.py",
            ),
            fact(
                f"A person has to decide whether to change the query for vendor {group['vendor']} "
                "or leave it. No decision is recorded yet. "
                f"{' and '.join(also)} were flagged for the same reason.",
                FIRST_RUN,
                HISTORY,
            ),
        ],
        "file": fact(
            f"Fetched and checked on {day(first['started'][:10])}. AWS and my computer gave the "
            "same verdict.",
            FIRST_RUN,
        ),
        "next": {
            "at": due["at"],
            "title": fact(f"Next check: {day(due['day'])}, {due['clock']}", SCHEDULE, LIVE),
            "body": fact(
                f"It will ask TLC for {day(wanted)}. The schedule is on but hasn’t started a run "
                "yet. I started October’s by hand.",
                LIVE,
                "docs/aws.md",
            ),
            "passed": fact(f"A check was due on {day(due['day'])}.", SCHEDULE),
            "passedBody": fact(
                f"This page was saved on {day(saved)}, before that check, so it can’t say how it "
                "went.",
                LIVE,
            ),
        },
        "months": months,
        "notes": [
            fact(
                "The nine earlier months were checked afterwards on my computer, with the same "
                "query and the same referee. They aren’t alerts the monthly job sent."
                if same(len(story["months"]), 9, "earlier months")
                else "",
                HISTORY,
                "docs/aws.md",
            ),
            fact(
                "APPROVE means today’s query still handles that month’s file. “Invalid” means the "
                "query found a problem with a trip’s codes, fees or total. It doesn’t mean fraud.",
                "docs/aws.md",
            ),
            fact(
                "Total charges cover every trip, valid or not, with refunds taken off. Athena, in "
                f"AWS, counts the same trips and the same invalid trips in all {len(months)} "
                "months.",
                BY_MONTH,
                LIVE,
            ),
        ],
        "examples": [
            {
                "state": month_state({"fetch": {"result": "not available"}}),
                "month": day(wanted),
                "name": "If the file is late",
                "title": fact(f"{day(wanted)} wasn’t available.", JOB),
                "body": fact(
                    "TLC gives the same answer for a file it hasn’t published and for a refusal, "
                    "so this could be either. The job stopped, emailed me and asked for nothing "
                    f"else. It will ask again on {day(retry['day'])}.",
                    JOB,
                    SCHEDULE,
                ),
            },
            {
                "state": month_state({"fetch": {"result": "fetched"}}),
                "month": day(wanted),
                "name": "If a run fails",
                "title": fact(f"{day(wanted)} has no verdict. The run failed.", JOB),
                "body": fact(
                    "The file was saved, but its check didn’t finish. The job emailed me. The next "
                    f"run, on {day(retry['day'])}, will finish this month first.",
                    JOB,
                    SCHEDULE,
                ),
            },
        ],
        "tested": fact(
            "I made October’s check fail in two ways on my computer. Both times no verdict was "
            "saved, and the next run finished it without asking TLC for the file again."
            if same(len(load(RESUME)["tests"]), 2, "failure tests")
            else "",
            RESUME,
        ),
    }


def data_view() -> dict[str, Any]:
    """What the data platform on this computer did with every published file."""
    found, tests, beside = load(PLATFORM), load(BROKEN)["tests"], load(BESIDE)["months"]
    months, newest = found["months"], found["months"][-1]
    file = next(f for f in load(MANIFEST)["files"] if f["file"] == newest["file"])
    dated = parsedate_to_datetime(file["last_modified"]).date()
    year, month = int(newest["month"][:4]), int(newest["month"][5:])
    ended = date(year + month // 12, month % 12 + 1, 1)
    name = MONTHS[month - 1]
    for m in months:
        same(m["in"], m["kept"] + m["set_aside"], m["month"])
        same(m["in_cents"], m["kept_cents"] + m["set_aside_cents"], m["month"])
    same([t["passed"] for t in tests], [True] * len(tests), "failure tests")
    same([m["different_answer"] for m in beside], [0] * len(beside), "today's job")
    same(all(t["met"] for t in found["status"]["targets"].values()), True, "targets")
    same(list(newest["reasons"]), ["outside the month"], newest["month"])
    total, aside = sum(m["in"] for m in months), sum(m["set_aside"] for m in months)
    most = max(months, key=lambda m: m["set_aside"])
    twice = [m for m in months if m["files_kept"] > 1]

    def step(title: str, rows: int, out: int, cents: int) -> dict[str, Any]:
        return {"name": title, "in": rows, "out": out, "aside": rows - out,
                "charges": usd(cents / 100)}  # fmt: skip

    return {
        "title": fact(f"Every trip in {name}’s file is accounted for.", PLATFORM),
        "intro": fact(
            f"{newest['kept']:,} of {newest['in']:,} trips reached the clean table. The other "
            f"{newest['set_aside']} are set aside with a reason. None were deleted.",
            PLATFORM,
        ),
        "steps": [
            step("Raw, as published", newest["in"], newest["in"], newest["in_cents"]),
            step("Clean", newest["in"], newest["kept"], newest["kept_cents"]),
            step(
                "Report", newest["kept"], newest["report"]["rows"], newest["report"]["total_cents"]
            ),
        ],  # fmt: skip
        "money": fact(
            f"The clean table and the {newest['set_aside']} trips set aside, worth "
            f"{usd(newest['set_aside_cents'] / 100)}, add up to TLC’s file to the cent.",
            PLATFORM,
        ),
        "asideWhy": fact(
            f"Each of these starts more than a day before or after {day(newest['month'])}.",
            PLATFORM,
            "datasets/yellow.toml",
        ),
        "aside": [
            {
                "row": f"{r['row']:,}",
                "when": f"{day(r['when'][:10])}, {r['when'][11:16]}",
                "total": usd(r["total"]),
            }
            for r in found["set_aside_in_newest"]
        ],  # fmt: skip
        "all": fact(
            f"From {day(months[0]['month'])} to {day(newest['month'])}, {total:,} trips came in "
            f"{len(months)} files. {aside:,} are set aside. {day(most['month'])} "
            f"has the most, {most['set_aside']}. Every month matches TLC’s file.",
            PLATFORM,
        ),
        "fresh": [
            {
                "name": "File dated by TLC",
                "value": fact(
                    f"{day(dated.isoformat())}, {(dated - ended).days} days after the month ended",
                    MANIFEST,
                ),
            },
            {"name": "Built here", "value": fact(day(found["made"]), PLATFORM)},
            {
                "name": "Replaced files",
                "value": fact(
                    f"{len(twice)} months have a second file."
                    if twice
                    else "None received. The live job doesn’t ask about old files yet.",
                    PLATFORM,
                ),
            },
        ],  # fmt: skip
        "number": fact(
            f"{name}’s total charges in the report: {usd(newest['report']['total_cents'] / 100)}",
            PLATFORM,
        ),
        "path": [
            {
                "name": "TLC’s file",
                "value": fact(f"{newest['file']} · checksum {newest['sha256'][:12]}…", PLATFORM),
            },
            {"name": "Raw", "value": fact("The same bytes, never changed", PLATFORM)},
            {
                "name": "Clean",
                "value": fact(f"{newest['kept']:,} trips, each marked valid or invalid", PLATFORM),
            },
            {
                "name": "Report",
                "value": fact(
                    "The sum of total_amount over every clean trip, in whole cents",
                    "warehouse/models/month_report.sql",
                ),
            },
        ],  # fmt: skip
        "real": fact(
            "No monthly run has failed in AWS. It has run once, started by hand.", FIRST_RUN, LIVE
        ),  # fmt: skip
        "testsIntro": fact(
            f"I put it through {len(tests)} problems, using copies of real files. In "
            f"{sum(t['damaged_copy'] for t in tests)} of them I damaged a copy on purpose. These "
            "are tests, not records, and count in no result.",
            BROKEN,
        ),
        "tests": [{"broken": t["broken"], "safe": t["safe_result"]} for t in tests],
        "tested": fact(
            f"On {len(beside)} months every clean trip gets the same answer as from the query the "
            "live job uses.",
            BESIDE,
        ),
        "fails": fact(
            "It runs on my computer, not in AWS. It can’t tell when a charge in TLC’s file is "
            "wrong but still adds up. TLC gives trips no number, so a trip listed twice can’t be "
            "proved.",
            "docs/runbook.md",
        ),
        "code": f"{REPO}/tree/main/src/fixreferee/intake",
    }


def common() -> dict[str, Any]:
    return {
        "ordinaryTests": ordinary_tests(),
        "site": load(LIVE)["site"],
        "labels": fact(
            "“Good” and “bad” come from comparing each scored trip with a reference fix.",
            "docs/reference-v2.md",
            LABELS,
        ),
        "picked": fact(
            "This is a game, not a measurement. I picked these five because their answers are "
            "settled and easy to show. The full results are less flattering.",
            LABELS,
            "docs/held-out.md",
        ),
    }


def build() -> dict[str, Any]:
    asked, answers = rounds()
    every = fixes()
    return {
        "common.json": common(),
        "home.json": home(),
        "rounds.json": asked,
        "answers.json": answers,
        "explore.json": explore(every),
        "monitor.json": monitor(),
        "data.json": data_view(),
        "fixes.json": every,
        "replies.json": [
            {"id": i, "text": reply(r["fix"])["text"]} for i, r in enumerate(ROUNDS, 1)
        ],
    }


def written(value: Any) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def main() -> None:
    for name, value in build().items():
        (OUT / name).write_text(written(value), "utf-8", newline="\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
