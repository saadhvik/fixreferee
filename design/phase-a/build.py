# ruff: noqa: E501, S101  (long page text)
"""Draw the Phase A designs. Not application code. Every figure comes from a file, and anything not
measured yet says so."""

import json
from datetime import date
from email.utils import parsedate_to_datetime
from html import escape as e
from pathlib import Path

HERE = Path(__file__).parent


def load(p):
    return json.loads(Path(p).read_text("utf-8"))


N = load(HERE / "numbers.json")
FIX = next(x for x in load("results/web/fixes.json") if x["slug"] == "c01-gpt-6-2-sol")
ROUND = load("results/web/rounds.json")[0]
HOME = round(load("results/story/c01.json")["wrongly_rejected"]["net_total_usd"] * 100)
RUN = load("results/monthly/first_run.json")
MONTHS = load("results/web/months.json")["months"]
_groups = load("results/referee/summary.json")["version_2"]["tuning"]["systems"]["FixReferee"]
_groups = _groups["groups_with_a_false_approval"]
assert (_groups["count"], _groups["of"]) == (0, 3)
LIMIT = _groups["ci95"][1]
CSS = Path("web/src/style.css").read_text("utf-8")
MORE = """
.todo{border:1px dashed var(--muted);padding:12px 14px;color:var(--muted);margin:0 0 12px}
.bars{display:grid;grid-template-columns:250px 1fr;gap:12px 20px;align-items:center;margin:18px 0}
.bars .n small{display:block}.bar{display:flex;align-items:center;gap:10px;white-space:nowrap}
.bar i{display:block;flex:none;height:22px;min-width:2px;background:var(--cab);border:1px solid var(--ink)}
.steps{list-style:none;padding:0;margin:0}.steps>li{border-top:1px solid var(--line);padding:20px 0}
.pick{border:1px solid var(--ink);background:none;color:inherit;font:inherit;padding:3px 10px;min-height:30px;width:100%;display:flex;justify-content:space-between;border-radius:3px}
.paper .pick{font:13.5px/1.45 var(--mono)}.paper .on{outline:3px solid var(--cab);outline-offset:1px}
.facts{margin:0;display:grid;grid-template-columns:200px 1fr;gap:6px 16px}.facts dt{color:var(--muted)}.facts dd{margin:0;overflow-wrap:anywhere}
.path{list-style:none;padding:0;margin:0;counter-reset:s}.path li{border-left:4px solid var(--ink);padding:0 0 16px 16px}.path li small{display:block;overflow-wrap:anywhere}
@media(max-width:820px){.bars{grid-template-columns:1fr;gap:4px}.bars .bar{margin-bottom:14px;flex-direction:column;align-items:flex-start;gap:2px}.bars .bar i{width:calc(var(--w)*100%)!important}.facts{grid-template-columns:1fr;gap:0}.facts dd{margin-bottom:10px}}
"""
LINKS = ("Play", "Fixes", "Impact", "Monitor", "Code")


def stamp(kind, words):
    return f'<span class="v {kind}">{words}</span>'


def page(name, here, body):
    nav = "".join(f'<a href="#"{" aria-current=page" if x == here else ""}>{x}</a>' for x in LINKS)
    (HERE / f"{name}.html").write_text(
        f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>{name}</title><style>{CSS}{MORE}</style>
<header><nav><div class=brand><a href="#">FixReferee</a><span>Built by <a href="#">Saadhvik Muddana</a></span></div>{nav}</nav></header>
<main id=main>{body}</main><footer><p>Design only. Trips are from the NYC Taxi and Limousine Commission’s public files.</p></footer></html>""",
        "utf-8",
        newline="\n",
    )


def foot(tested, fails):
    return f"""<section><h2>How this was tested, and where it fails</h2><dl class=facts><dt>Tested</dt><dd>{tested}</dd>
<dt>Fails</dt><dd>{fails}</dd><dt>Code</dt><dd><a href="#">The code behind this page</a></dd></dl></section>"""


# 1. Impact
NAMES = {
    "C01": ("Improvement surcharge rose to $1.00", "Jan 2023"),
    "C02": ("Vendor 1 counted the $1.00 twice (green taxis)", "Jan 2023"),
    "C05": ("Airport fee rose to $1.75", "May 2023"),
    "C07": ("Congestion-zone fee began", "Feb 2025"),
    "C09": ("Airport fee rose to $2.00", "Apr 2026"),
    "C12": ("New request source HV0005", "Sep 2026"),
}
last = {c: rows[-1] for c, rows in N["changes"].items()}
ranked = sorted(last, key=lambda c: -last[c]["missing_cents"])
top = [c for c in ranked if last[c]["missing_cents"] >= 10_000_000]
assert set(top) == set(NAMES), top
most = last[top[0]]["missing_cents"]


def big(cents):
    return f"${cents / 1e8:,.1f} million" if cents >= 1e8 else f"${cents / 1e5:,.0f} thousand"


bars = ""
for c in top:
    x = last[c]
    share = x["missing_cents"] / x["correct_cents"]
    bars += f"""<div class=n><b>{NAMES[c][0]}</b><small>{NAMES[c][1]}</small></div>
<div class=bar><i style="--w:{x["missing_cents"] / most:.4f};width:calc(var(--w)*58%)"></i><span><b>{big(x["missing_cents"])}</b> <small>{share:.1%} of the month</small></span></div>"""
small = max(last[c]["missing_cents"] for c in ranked if c not in top)
page(
    "impact",
    "Impact",
    f"""<div class=top><p class=lead>What broke the revenue report?</p>
<h1>The surcharge change would have hidden {big(most)} in January 2023.</h1>
<p>If nobody had updated the query, valid trips would have been missing {last[top[0]]["missing_cents"] / last[top[0]]["correct_cents"]:.1%} of that month’s charges.</p></div>
<section><h2>Charges missing from one full month</h2><p>For each change, the latest month in its test files, with today’s query left as it was.</p><div class=bars>{bars}</div>
<p>The other {len(ranked) - len(top)} changes each hide under {big(small + 10_000_000 - small % 10_000_000)[:-9]} thousand a month.</p>
<p><b>{big(most)} covers January 2023 only</b>, with today’s query left unchanged. The home page’s {big(HOME)} is a different measure: the trips one AI’s fix still rejected, over all three test files, November 2022 to January 2023.</p>
<p class=muted>Don’t add these up. Some changes share the same trips. Total charges are what riders paid, not a company’s revenue. Refunds are taken off.</p></section>
<section><h2>What each number means</h2><dl class=facts><dt>Valid trips</dt><dd>Trips the query accepts. It misleads when a rule is out of date.</dd><dt>Total charges</dt><dd>What riders paid on those trips, less refunds.</dd><dt>Missing charges</dt><dd>Charges on trips the reference accepts and the query rejects.</dd></dl><p><a href="#">All definitions, with formulas</a></p></section>
<section><h2>What to fix first</h2><p class=todo>Saadhvik writes this. Links to the dashboard and memo go here.</p></section>
{foot("Phase C must match every figure to the taxi files, to the cent, before this page ships.", "These are what-if figures. They show what an unchanged query would have hidden, not money a real report lost.")}""",
)

# 2. Which charge is wrong?
t, look = N["receipt"], N["lookup"]
charges = [
    ("Metered fare", "fare_amount"),
    ("Extras", "extra"),
    ("MTA tax", "mta_tax"),
    ("Tip", "tip_amount"),
    ("Improvement surcharge", "improvement_surcharge"),
]
added = sum(t[k] for _, k in charges)
lines = "".join(
    f'<tr><td colspan=2 style="text-align:left"><button class="pick{" on" if k == "mta_tax" else ""}"><span>{n}</span><span>{t[k]:.2f}</span></button></td></tr>'
    for n, k in charges
)
gap = t["total_amount"] - added
rows = ""
for name, k in (
    ("Extras", "extra"),
    ("MTA tax", "mta_tax"),
    ("Improvement surcharge", "improvement_surcharge"),
):
    v, n, of = look[k]
    rows += f"<tr><th scope=row>{name}</th><td data-t='Receipt says'>${t[k]:.2f}</td><td data-t='Lookup table says'>${v:.2f}<small>on {int(n)} of {int(of)} similar trips</small></td><td data-t='Model says'><small>Not built yet</small></td></tr>"
page(
    "charge",
    "Play",
    f"""<div class=round><div><p class=lead>One bad trip, or a new rule?</p><h1>One of these charges is wrong. Tap it.</h1></div>
<div class=paper><table><caption>New York green taxi<br>1 Jan 2023, just after midnight</caption><tbody>{lines}
<tr class=sum><th scope=row>Charges added up</th><td>{added:.2f}</td></tr><tr class=sum><th scope=row>Total charged</th><td>${t["total_amount"]:.2f}</td></tr>
<tr class=gap><th scope=row>✕ Difference</th><td>{gap:+.2f}</td></tr></tbody></table><p class=src>Row 3 of green_tripdata_2023-01.parquet, counting from zero</p></div>
<div><h2>After you answer</h2><p><b>It’s the MTA tax.</b> Vendor 1 put the new $1.00 surcharge inside the tax too, so it was counted twice.</p>
<table class=kpi><thead><tr><td></td><th scope=col>Receipt says</th><th scope=col>Lookup table says</th><th scope=col>Model says</th></tr></thead><tbody>{rows}</tbody></table>
<p>The lookup table also calls the correct $1.00 surcharge wrong, because it only knows months before the change. One receipt can’t tell a bad trip from a new rule. Many trips shifting on the same day can.</p></div></div>
<section><h2>One bad trip, or a new rule?</h2><p class=todo>Phase D shows this charge day by day, for real trips. It will give changes found, days until detection and false alarms per year, beside today’s simple rule.</p></section>
<section><h2>What it gets wrong</h2><p class=todo>Filled in Phase D with real misses. If a lookup table does as well as a model, this page says so.</p></section>
{foot("Not tested yet. Every change in past months was already known, so only future months are a blind test.", "A total that adds up can still hide a wrong charge. No confirmed real case of that has been found so far.")}""",
)

# 3. Watch AI repair it
sent = date.fromisoformat(load("results/fixes/attempts/C01/openai_gpt-6.2-sol_1.json")["sent"][:10])
sql = "".join(
    f"<tr><td data-t='Today’s query'><code>{e(x['before'] or '')}</code></td><td data-t='The AI’s fix'>{'<code>' + e(x['after']) + '</code>' if x['after'] else '<i>line removed</i>'}</td></tr>"
    for x in ROUND["sql"]
)
why = "".join(f"<li>{e(r['why'])}: <b>{r['trips']:,}</b></li>" for r in FIX["reasons"][:3])
page(
    "repair",
    "Fixes",
    f"""<div class=top><p class=lead><a href="#">All fixes</a> · C01 · {FIX["model"]}</p><h1>Can an AI repair its own fix?</h1>
<p>It gets at most three tries. Then a person decides. This is a replay of saved attempts, so nothing runs when you press a button.</p></div>
<section><h2>How often it fooled the referee</h2><p class=todo>The first number on this page: fixes the referee approved that were still wrong. Measured in Phase E.</p></section>
<section><h2>Replay</h2><ol class=steps><li><h3>Try 1 of 3 · real, saved {sent.day} {sent:%B %Y}</h3>{stamp("no", "✕ REJECT")}
<table class=sql style="margin-top:12px"><thead><tr><th scope=col>Today’s query</th><th scope=col>The AI’s fix</th></tr></thead><tbody>{sql}</tbody></table><p style="margin-top:12px"><b>What the referee sends back</b></p><ul class=reasons>{why}</ul></li>
<li><h3>Try 2 of 3</h3><p class=todo>Not run yet. The same first try goes three ways: no feedback, “tests failed” only, and the referee’s evidence.</p></li>
<li><h3>Try 3 of 3</h3><p class=todo>Not run yet. After this, a person decides.</p></li></ol><div class=act><button class="b p">Next step</button><button class=b>Start again</button></div></section>
{foot("Not tested yet. Phase E scores every try against the frozen reference.", f"Only 10 first fixes are settled as bad, from 3 independent groups. Even if none fools the referee, the true rate could be as high as {LIMIT:.0%}.")}""",
)

# 4. Monitor, data engineering view
v = RUN["records"]["verdict"]
fetch = RUN["records"]["fetch"]
got = MONTHS[RUN["month"]]
assert got["trips"] == v["trips"]
dated = parsedate_to_datetime(fetch["last_modified"]).date()
wait = (dated - date(2026, 11, 1)).days
ran = date.fromisoformat(v["recorded_at"][:10])
checked = f"{ran.day} {ran:%B %Y}"
ath = RUN["athena"]
assert ath["matches"] and RUN["file_matches_mine"] and ath["answer"]["trips"] == got["trips"]
assert round(ath["answer"]["total_usd"] * 100) == got["total_cents"]
bad = int(ath["answer"]["marked_invalid"])
usd = f"${got['total_cents'] / 100:,.2f}"
page(
    "monitor-data",
    "Monitor",
    f"""<div class=top><p class=lead>Monitor · <a href="#">Verdicts</a> · <b>Data</b></p><h1>October’s file arrived whole.</h1>
<p>All {got["trips"]:,} trips in the file reached the clean table. {bad:,} of them are marked invalid, and they stay in the table.</p></div>
<section><h2>Rows in, rows out</h2><table class=kpi><thead><tr><td></td><th scope=col>Rows in</th><th scope=col>Rows out</th><th scope=col>Set aside</th></tr></thead><tbody>
<tr><th scope=row>Raw, as published</th><td data-t="Rows in">{got["trips"]:,}</td><td data-t="Rows out">{got["trips"]:,}</td><td data-t="Set aside"><small>Not built yet</small></td></tr>
<tr><th scope=row>Clean</th><td data-t="Rows in">{got["trips"]:,}</td><td data-t="Rows out">{got["trips"]:,}</td><td data-t="Set aside"><small>Not built yet</small></td></tr>
<tr><th scope=row>Reporting</th><td data-t="Rows in"><small>Not built yet</small></td><td data-t="Rows out"><small>Not built yet</small></td><td data-t="Set aside"><small>Not built yet</small></td></tr></tbody></table></section>
<section><h2>Freshness</h2><dl class=facts><dt>File dated by TLC</dt><dd>{dated.day} {dated:%B %Y}, {wait} days after the month ended</dd><dt>Checked here</dt><dd>{checked}</dd><dt>Replaced files</dt><dd>Not known. The job doesn’t ask about old files yet.</dd><dt>Quarantine</dt><dd>Not built yet. Each row will show its file, row number and reason.</dd></dl></section>
<section><h2>Where one number comes from</h2><p>October’s total charges, <b>{usd}</b></p><ol class=path><li><b>TLC’s file</b><small>yellow_tripdata_2026-10.parquet · checksum {fetch["sha256"][:12]}…</small></li><li><b>Raw</b><small>The same bytes, never changed</small></li><li><b>Clean</b><small>{got["trips"]:,} trips, cleaned and marked valid or invalid</small></li><li><b>This page</b><small>The sum of total_amount over every trip</small></li></ol></section>
<section><h2>Failures and recoveries</h2><p>No failed monthly run is in the saved records. Failures made on purpose are listed apart, labelled as tests.</p></section>
{foot("October’s row count and total match Athena. Its raw file has the checksum of the copy checked on my computer.", "The first scheduled run hasn’t happened yet.")}""",
)
print("drawn", [(c, big(last[c]["missing_cents"])) for c in ranked], wait, round(gap, 2))
