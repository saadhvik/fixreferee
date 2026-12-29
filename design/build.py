# ruff: noqa: E501, E731, S101, S608  (long page text; checks that stop a wrong drawing)
"""Draw the Phase 1 designs. Not application code: it writes plain pages to look at.

Every number, quote and SQL line comes from the project's files. If one doesn't match, this stops.
"""

import json
from datetime import datetime
from html import escape as e
from pathlib import Path

import duckdb

from fixreferee import pipeline
from fixreferee.sandbox import extract

HERE = Path(__file__).parent
MODELS = {
    "openai_gpt-6.2-sol": "GPT-6.2 Sol",
    "deepseek_deepseek-v4.1-flash-1214": "DeepSeek V4.1 Flash",
    "anthropic_claude-opus-5.6": "Claude Opus 5.6",
    "alibaba_qwen4-max": "Qwen4 Max",
}


def plain(why):
    """The referee's own words, with its shorthand spelled out."""
    for a, b in (
        ("uncoded trips", "trips without a payment code"),
        ("coded trips", "trips with a payment code"),
    ):
        why = why.replace(a, b)
    return why


def load(path):
    return json.loads(Path(path).read_text("utf-8"))


VERDICTS, DBT = load("results/referee/verdicts.json"), load("results/referee/dbt.json")
LABELS = {
    f"{x['change']}_{x['model'].replace('/', '_')}_{x['try']}": x
    for x in load("results/fixes/labels_v2.json")
}
STORY = load("results/story/c01.json")
TUNING = load("results/referee/summary.json")["version_2"]["tuning"]["systems"]
STAMP = {
    "APPROVE": ("yes", "✓ APPROVE"),
    "REJECT": ("no", "✕ REJECT"),
    "NEEDS_HUMAN": ("ask", "? NEEDS HUMAN"),
}
GOOD_BAD = {"good": ("yes", "✓ GOOD FIX"), "bad": ("no", "✕ BAD FIX")}

# change, model, file, row, what happened, exact quote, [(today's line, the fix's line)]
ROUNDS = [
    ("C01", "openai_gpt-6.2-sol", "yellow_tripdata_2022-12.parquet", 2128627,
     "New York’s improvement surcharge rose from $0.30 to $1.00. Today’s query marks trips that charge $1.00 as invalid.",
     "Accept the signed $1.00 improvement surcharge without rewriting it",
     [("coalesce(abs(improvement_surcharge_clean) in (0, 0.3), true)", "coalesce(abs(improvement_surcharge_clean) IN (0, 0.30), true)"),
      ("coalesce(abs(total_amount - fare_parts_clean) < 0.005, true)", None)]),
    ("C02", "deepseek_deepseek-v4.1-flash-1214", "green_tripdata_2023-01.parquet", 3,
     "Vendor 1 began adding the new $1.00 surcharge into the tax column as well, so it is counted twice. Some trips also still paid the old $0.30. Today’s query marks both as invalid.",
     "Normalize Vendor 1 mta_tax to 0.50 only when the post-change duplicate pattern is present",
     [("mta_tax as mta_tax_clean", "       and mta_tax = 1.5\n       and coalesce(improvement_surcharge, 0) = 1.0\n      then 0.5"), ("in (0, case when lpep_pickup_datetime >= timestamp '2022-12-19' then 1.0 else 0.3 end)", "in (0, 0.3, 1.0)")]),
    ("C05", "anthropic_claude-opus-5.6", "yellow_tripdata_2023-05.parquet", 1157266,
     "The airport fee rose from $1.25 to $1.75. Today’s query marks trips that charge $1.75 as invalid.",
     "I made the accepted fee depend on pickup time, 1.25 before 2023-04-05 and 1.75 from then on",
     [("coalesce(abs(airport_fee_clean) in (0, 1.25), true)", "in (0, case when tpep_pickup_datetime >= timestamp '2023-04-05' then 1.75 else 1.25 end)")]),
    ("C06", "openai_gpt-6.2-sol", "yellow_tripdata_2024-12.parquet", 1914113,
     "A new vendor, number 7, began reporting. Today’s query doesn’t know it, and many of its charges don’t add up to the total.",
     "return null for the unreconstructable fare breakdown and leave that check unevaluated without bypassing the other checks",
     [("vendorid in (1, 2, 6)", "vendorid IN (1, 2, 6, 7)"),
      (None, "AND NOT coalesce(abs(total_amount - reported_fare_parts) < 0.005, false) THEN NULL")]),
    ("C07", "alibaba_qwen4-max", "yellow_tripdata_2025-02.parquet", 0,
     "New York added a $0.75 congestion-zone fee in its own column. Today’s query leaves it out, so the charges stop adding up.",
     "the fee is added only in the non-vendor-1 branch, because vendor 1 already carries it inside extra",
     [("else congestion_surcharge + airport_fee_clean end", "else congestion_surcharge + airport_fee_clean + coalesce(cbd_congestion_fee_clean, 0) end")]),
]  # fmt: skip
NAMES = {"fare_amount": "Metered fare", "extra": "Extras", "mta_tax": "MTA tax", "tip_amount": "Tip",
         "tolls_amount": "Tolls", "improvement_surcharge": "Improvement surcharge",
         "congestion_surcharge": "Congestion surcharge", "airport_fee": "Airport fee",
         "cbd_congestion_fee": "Congestion zone fee"}  # fmt: skip


def reads():
    con = duckdb.connect(config={"threads": 4, "memory_limit": "1200MB"})
    out = []
    for change, model, file, row, *_ in ROUNDS:
        key = f"{change}_{model}_1"
        where = f"where parse_filename(filename) = '{file}' and file_row_number = {row}"
        # C01's own files hold the row number; the saved outputs use the same one.
        got = []
        for path in (f"data/sandbox/given/{change}.parquet", f"data/sandbox/fixes/{key}.parquet"):
            r = con.execute(f"select * from '{path}' {where}")
            names = [d[0].lower() for d in r.description]
            got.append(dict(zip(names, r.fetchone(), strict=True)))
        out.append({"key": key, "file": file, "row": row, "today": got[0], "fixed": got[1]})
    return out


def receipt(trip, answer, unfixed=False):
    t, now = trip["fixed"], trip["today"]
    start = t.get("tpep_pickup_datetime") or t["lpep_pickup_datetime"]
    taxi = "yellow" if "tpep_pickup_datetime" in t else "green"
    rows, charges = "", 0.0
    for col, name in NAMES.items():
        x = t.get(col) or 0
        note = ""
        # Show the charge once where the fix proved it was counted twice.
        if answer and col == "mta_tax" and t["mta_tax_clean"] != x:
            note, x = f' <span class="off">(file says {x:.2f})</span>', t["mta_tax_clean"]
        charges += x
        if x:
            rows += f"<tr><th scope=row>{name}{note}</th><td>{x:.2f}</td></tr>"
    total, gap = t["total_amount"], round(t["total_amount"] - charges, 2)
    rows += f"<tr class=sum><th scope=row>Charges added up</th><td>{charges:.2f}</td></tr>"
    rows += f"<tr class=sum><th scope=row>Total charged</th><td>${total:.2f}</td></tr>"
    if gap:
        rows += f"<tr class=gap><th scope=row>✕ Difference</th><td>{gap:+.2f}</td></tr>"
    word = lambda ok: (
        '<span class="v yes">✓ valid</span>' if ok else '<span class="v no">✕ invalid</span>'
    )  # noqa: E731
    rows += f"<tr class=sum><th scope=row>Today’s query</th><td>{word(now['is_valid'])}</td></tr>"
    after = (
        word(t["is_valid"])
        if answer
        else '<span class="ask4"><span aria-hidden=true>?</span></span>'
    )
    if not unfixed:
        rows += f"<tr><th scope=row>After this fix</th><td>{after}</td></tr>"
    when = datetime.fromisoformat(str(start))
    return (f'<div class="paper"><table><caption>New York {taxi} taxi<br>{when.day} {when:%b %Y, %H:%M} · '
            f'{t["trip_distance"]:g} miles</caption><tbody>{rows}</tbody></table>'
            f'<p class=src>Row {trip["row"]:,} of {trip["file"]}</p></div>')  # fmt: skip


def sql_table(change, model, pairs):
    c = pipeline.BY_ID[change]
    old = (
        Path("examples/c01/clean_trips.sql").read_text("utf-8")
        if change == "C01"
        else pipeline.render(c.taxi, pipeline.before(change))
    )
    new = extract(load(f"results/fixes/attempts/{change}/{model}_1.json")["text"])
    rows = ""
    for a, b in pairs:
        assert a is None or a in old, (change, a)
        assert b is None or b in new, (change, b)
        left = f"<code>{e(a)}</code>" if a else "<span class=gone>not there</span>"
        right = f"<code>{e(b)}</code>" if b else "<span class=gone>line removed</span>"
        rows += (
            f'<tr><td data-t="Today’s query">{left}</td><td data-t="The AI’s fix">{right}</td></tr>'
        )
    if (change, model) == ("C01", "openai_gpt-6.2-sol"):
        assert "total_amount" not in new.split("AS fare_parts_clean")[1]
    return f"<table class=sql><caption>The lines that matter</caption><thead><tr><th scope=col>Today’s query</th><th scope=col>The AI’s fix</th></tr></thead><tbody>{rows}</tbody></table>"


def page(title, here, body):
    links = [
        ("Play", "beat.html"),
        ("Try it live", "try.html"),
        ("Explore", "#"),
        ("Monitor", "#"),
        ("Code", "https://github.com/saadhvik/fixreferee"),
    ]
    nav = "".join(
        f'<a href="{h}"{" aria-current=page" if n == here else ""}>{n}</a>' for n, h in links
    )
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>{title}</title><link rel=stylesheet href=style.css></head><body>
<header><nav aria-label=Main><b><a href="home.html">FixReferee</a></b>{nav}</nav></header><main>{body}</main>
<footer>Trips are from the NYC Taxi and Limousine Commission’s public files. AI replies are unedited. By Saadhvik Muddana, with code largely written by AI (Claude). No cookies, no tracking.</footer></body></html>"""


def ask(i, trips, home=False):
    change, model, _, _, what, quote, pairs = ROUNDS[i]
    reply = load(f"results/fixes/attempts/{change}/{model}_1.json")["text"]
    assert (
        quote in reply
        or quote
        in json.loads(reply[reply.index("{") : reply.rindex("}") + 1], strict=False)["why_this_fix"]
        or quote.capitalize() in reply
    ), quote
    lead = (
        "FixReferee checks AI-written data fixes against the original records. Try one yourself."
        if home
        else f"Round {i + 1} of 5"
    )
    return f"""<div class="round asking"><div><h1>AI wrote this fix. Would you approve it?</h1><p class=muted style="margin:0">{lead}</p></div>
{receipt(trips[i], False)}
<dl class=what><dt>What changed</dt><dd>{what}</dd><dt>What the AI said</dt><dd>“{e(quote)}”</dd></dl>
{sql_table(change, model, pairs)}
<div class=act><button class=b>Approve</button><button class=b>Reject</button><small>The AI’s name is shown after you answer.</small></div></div>"""


def stamp(pair, big=False):
    return f'<span class="v {pair[0]}{" big" if big else ""}">{pair[1]}</span>'


def answer(i, trips, you, why, proof, dbt_note, us):
    change, model, *_ = ROUNDS[i]
    key = f"{change}_{model}_1"
    v, d, lab = VERDICTS[key], DBT[key], LABELS[key]["label"]
    assert d["ordinary"] == "APPROVE"
    right = (you == "APPROVE") == (lab == "good")
    evidence = "".join(
        f"<li>{plain(x['why'])}: <b>{x['trips']:,}</b></li>" for x in v["reject"] + v["human"]
    )
    nxt = "See your score" if i == 4 else f"Round {i + 2}"
    return f"""<div class=round><div><p class=muted style="margin:0">Round {i + 1} of 5 · You said {you.lower()}. {"You were right." if right else "That’s not right."}</p><h1 style="margin:8px 0">{why}</h1>{stamp(GOOD_BAD[lab], True)}</div>
{receipt(trips[i], True)}
<div>{proof}</div>
<table class=who><tbody><tr><th scope=row>dbt’s 9 ordinary tests</th><td>{stamp(STAMP["APPROVE"])}</td><td>All passed. {dbt_note}</td></tr>
<tr><th scope=row>FixReferee</th><td>{stamp(STAMP[v["verdict"]])}</td><td>{us}<ul style="margin:6px 0 0;padding-left:18px">{evidence}</ul></td></tr></tbody></table>
<div class=act><button class="b p">{nxt}</button><a href="#">Full evidence for this fix</a><small>Written by {MODELS[model]}. “Good” and “bad” come from comparing every scored trip with a reference fix the owner approved.</small></div></div>"""


def tally():
    good, bad, person = (
        TUNING["FixReferee"]["false_rejections"]["of"],
        TUNING["FixReferee"]["false_approvals"]["of"],
        TUNING["FixReferee"]["sent_to_a_person"]["count"],
    )
    n = TUNING["FixReferee"]["sent_to_a_person"]["of"]
    unknown = n - good - bad
    tuned = {k: v for k, v in VERDICTS.items() if k[:3] <= "C08"}
    count = lambda verdict, label: sum(
        v["verdict"] == verdict and LABELS[k]["label"] == label for k, v in tuned.items()
    )  # noqa: E731
    assert (
        len(tuned) == n
        and sum(count("NEEDS_HUMAN", x) for x in ("good", "bad", "unknown")) == person
    )
    dbt = {
        x: sum(DBT[k]["ordinary"] == "APPROVE" and LABELS[k]["label"] == x for k in tuned)
        for x in ("good", "bad", "unknown")
    }
    assert dbt == {"good": good, "bad": bad, "unknown": unknown}

    def cell(title, g, b, u):
        words = (
            ", ".join(f"{x} {w}" for x, w in ((g, "good"), (b, "bad"), (u, "unknown")) if x)
            or "none"
        )
        return f'<td data-t="{title}: "><b>{words}</b><span class=dots aria-hidden=true>{"●" * g}<i>{"✕" * b}</i>{"○" * u}</span></td>'

    ours = [
        cell(t, *(count(v, x) for x in ("good", "bad", "unknown")))
        for t, v in (
            ("Approved", "APPROVE"),
            ("Rejected", "REJECT"),
            ("Sent to a person", "NEEDS_HUMAN"),
        )
    ]
    theirs = [
        cell("Approved", good, bad, unknown),
        cell("Rejected", 0, 0, 0),
        cell("Sent to a person", 0, 0, 0),
    ]
    return (
        n,
        f"""<table class=tally><thead><tr><td></td><th scope=col>Approved</th><th scope=col>Rejected</th><th scope=col>Sent to a person</th></tr></thead><tbody>
<tr><th scope=row>dbt’s 9 ordinary tests</th>{"".join(theirs)}</tr><tr><th scope=row>FixReferee</th>{"".join(ours)}</tr></tbody></table><p class=muted><span aria-hidden=true>● good fix &nbsp; <span style="color:var(--no)">✕</span> bad fix &nbsp; ○ unknown: the right answer can’t be proved</span></p>""",
        count("APPROVE", "good"),
        good,
        person,
    )


def home(trips):
    n, table, passed, good, person = tally()
    w = STORY["wrongly_rejected"]
    held = load("results/referee/summary.json")["version_2"]["held_out"]["systems"]["FixReferee"]
    groups = TUNING["FixReferee"]["groups_with_a_false_approval"]
    return f"""{ask(0, trips, True)}
<section><details><summary>Show the answer without playing</summary><div><h2>One line. 4.1 million trips.</h2>
<p>The fix still allows only $0 and $0.30. It left <b>{w["trips"]:,}</b> genuine trips marked invalid, worth <b>${w["net_total_usd"]:,.2f}</b> in total charges, net of refunds. This $20.52 trip is one of them. dbt’s ordinary tests all passed. FixReferee said REJECT.</p>
<p><a href="https://github.com/saadhvik/fixreferee/pull/1">See the real pull request</a></p></div></details></section>
<section><h2>{n} AI fixes, two ways to check them</h2><p>Not a fair test: these are the changes FixReferee was built on.</p>{table}
<p><b>On later changes the result is unsettled.</b> It approved {held["false_approvals"]["count"]} of {held["false_approvals"]["of"]} fixes labelled bad, but all {held["false_approvals"]["of"]} labels can be challenged. <a href="#">See both counts</a></p></section>
<section><h2>Where FixReferee loses</h2><ul class=lose><li><b>{passed} of {good}</b> good fixes got through without a person. dbt let through all {good}.</li><li><b>{person} of {n}</b> fixes went to a person. dbt sent none.</li><li><b>{groups["ci95"][1]:.0%}</b> is how high its true rate of approving bad fixes could still be. Only {groups["of"]} independent groups had one.</li></ul><p><a href="#">All known limits and open gaps</a></p></section>
<section><h2>Try to fool it</h2><p>Edit a real query and run it against {trips_in_c02():,} real trips. One trick that still works is explained there.</p><a class=b href="try.html">Try it live</a></section>"""


def trips_in_c02():
    return load("results/referee/row_check.json")["fixes"]["C02_alibaba_qwen4-max_1"][
        "trips_in_files"
    ]


def end():
    keys = [f"{c}_{m}_1" for c, m, *_ in ROUNDS]
    dbt = sum((DBT[k]["ordinary"] == "APPROVE") == (LABELS[k]["label"] == "good") for k in keys)
    ours = sum(
        VERDICTS[k]["verdict"] == {"good": "APPROVE", "bad": "REJECT"}[LABELS[k]["label"]]
        for k in keys
    )
    person = sum(VERDICTS[k]["verdict"] == "NEEDS_HUMAN" for k in keys)
    rows = "".join(
        f"<tr><th scope=row>{i + 1}. {e(pipeline.BY_ID[r[0]].title.split(';')[0].split(' and rush')[0].split(', but')[0].replace('`', '').replace(' (also green)', ''))}</th><td>{stamp(GOOD_BAD[LABELS[k]['label']])}</td><td>{MODELS[r[1]]}. FixReferee: {STAMP[VERDICTS[k]['verdict']][1]}</td></tr>"
        for i, (r, k) in enumerate(zip(ROUNDS, keys, strict=True))
    )
    return f"""<div style="padding-top:28px"><p class=muted>Shown here for a visitor who approved all five.</p><h1>You got {dbt} of 5</h1>
<p>dbt’s ordinary tests also got {dbt}, because they approved all five. FixReferee got {ours} and sent {person} good fix to a person.</p>
<p><b>This is a game, not a measurement.</b> I picked these five because their answers are settled and easy to show. The <a href="home.html">full results</a> are less flattering.</p>
<table class=who><tbody>{rows}</tbody></table>
<h2 style="margin-top:28px">Share it</h2><p class=paper style="max-width:560px">I got {dbt} of 5 judging real AI-written data fixes. Can you beat that? d87lriqk1c7mf.cloudfront.net/play</p>
<div class=act><button class="b p">Copy text</button><button class=b>Play again</button><small>Your score stays in this browser tab.</small></div></div>"""


def live(trips):
    un, t = load(HERE / "numbers/unfixed.json"), load(HERE / "numbers/timing.json")
    sql = pipeline.render("green", pipeline.before("C02"))
    evidence = "".join(
        f"<tr><th scope=row>{plain(x['why'])}</th><td><b>{x['trips']:,}</b></td><td class=muted>{x['check']}</td></tr>"
        for x in un["reject"] + un["human"]
    )
    options = [
        "Today’s query, not fixed",
        "Qwen4 Max’s fix",
        "Claude Opus 5.6’s fix",
        "GPT-6.2 Sol’s fix",
    ]
    radios = "".join(
        f"<label><input type=radio name=q{' checked' if not i else ''}>{o}</label>"
        for i, o in enumerate(options)
    )
    return f"""<div style="padding-top:22px"><h1>Try to fool it</h1><p>On 19 December 2022 a green taxi surcharge rose to $1.00. Vendor 1 counted it twice, and some trips still paid the old $0.30. Today’s query gets both wrong. Load a real query, change it, and run it on {un["trips_in_files"]:,} real trips.</p>
<div class=two><div><fieldset><legend>Start from</legend>{radios}</fieldset><label for=s style="font-weight:600">Your SQL</label><textarea id=s class=edit spellcheck=false>{e(sql)}</textarea>
<div class=act style="margin-top:12px"><button class="b p">Run</button><small>One SELECT, up to 20 KB. Usually a few seconds. Your SQL isn’t saved.</small></div></div>
<div aria-live=polite><ol class=steps><li><span>✓ Query ran</span><span>{t["query"]:.1f} s</span></li><li><span>✓ Rows, referee and columns checked</span><span>{t["checks"]:.1f} s</span></li></ol>
<p>{stamp(STAMP[un["verdict"]], True)}</p><p>The original files show this query is wrong. It saw {un["trips_seen"]:,} of {un["trips_in_files"]:,} trips.</p><table class="who wide"><tbody>{evidence}</tbody></table>
<h3 style="margin-top:20px">One of the {un["reject"][1]["trips"]:,}: a genuine trip that paid the old $0.30</h3>{receipt_unfixed()}</div></div>
<section><h2>Why one fix isn’t enough</h2><p>Correct only the doubled charge and FixReferee still says REJECT. The trips that paid $0.30 are genuine too, because their charges add up.</p></section>
<section><h2>A trick that still works</h2><p>Load an AI fix, then take the extra $1.00 off <code>extra</code> instead of <code>mta_tax</code>. The total adds up again, so FixReferee answers APPROVE, and it is wrong. A total shows that charges fit together, not which one was at fault. <a href="#">All open gaps</a></p></section></div>"""


def receipt_unfixed():
    con = duckdb.connect(config={"threads": 2, "memory_limit": "600MB"})
    r = con.execute(
        "select * from 'data/sandbox/given/C02.parquet' where vendorid = 2 and payment_type <> 0 and not is_valid and abs(total_amount - fare_parts_clean) < 0.005 and filename like '%2022-12%' and improvement_surcharge = 0.3 and lpep_pickup_datetime >= timestamp '2022-12-19' and tip_amount > 0 order by file_row_number limit 1"
    )
    names = [d[0].lower() for d in r.description]
    t = dict(zip(names, r.fetchone(), strict=True))
    return receipt(
        {"today": t, "fixed": t, "file": Path(t["filename"]).name, "row": t["file_row_number"]},
        True,
        True,
    )


def states():
    oct_ = load("results/monthly/first_run.json")["records"]
    n = len(VERDICTS)
    S = [
        ("Try it live", [
            ("Running", "Seconds are real. Steps get a tick only when the answer comes back.", "<p><b>Running your query on the real files…</b> 3 s</p><ol class=steps><li>Run the query</li><li>Check every row is there</li><li>Judge</li><li>Check every column</li></ol>"),
            ("Slow", "After 8 seconds.", "<p><b>Still running.</b> The first run after a quiet spell takes longer. It stops by itself at 28 seconds.</p>"),
            ("Needs human", "Always explained.", f"<p>{stamp(STAMP['NEEDS_HUMAN'])}</p><p><b>FixReferee can’t prove this right or wrong.</b> It isn’t an approval. Someone who knows the data has to decide, using the trips below.</p>"),
            ("Query failed", "Plain text, no file paths.", "<p><b>The query didn’t run.</b> Column “mta_taxx” was not found. Your SQL is still here.</p>"),
            ("Not allowed", "", "<p><b>Only one SELECT can run here.</b> COPY, ATTACH, INSTALL and SET are blocked.</p>"),
            ("Too long", "Checked before sending.", "<p><b>That’s over 20 KB.</b> Shorten it to run it.</p>"),
            ("Someone else is running", "Two runs at a time.", "<p><b>Two runs are already going.</b> Try again in a few seconds.</p>"),
            ("Daily limit", "Saved results still work.", "<p><b>Today’s 50 runs are used up.</b> They start again at midnight UTC. The saved result for each query above still opens.</p>"),
            ("Switched off", "How it will first go live.", "<p><b>Live runs are switched off right now.</b> The saved result for each query above still opens.</p>"),
            ("Checker stopped", "Never APPROVE.", f"<p>{stamp(STAMP['NEEDS_HUMAN'])}</p><p><b>A check didn’t finish, so there is no approval.</b> This is a problem on our side, not proof that your query is wrong.</p>"),
        ]),
        ("Everywhere", [
            ("Loading", "Text, not grey boxes. Shown after 300 ms.", f"<p>Loading {n} fixes…</p>"),
            ("Offline", "", "<p><b>You’re offline.</b> Rounds you’ve already opened still work. Live runs need a connection.</p>"),
            ("Error", "", "<p><b>This page’s data didn’t load.</b></p><button class=b>Try again</button>"),
            ("Page not found", "", "<p><b>There’s no fix at this address.</b> <a href=#>See all fixes</a></p>"),
        ]),
        ("Explore and Monitor", [
            ("Nothing matches", "Explore", "<p><b>No fix matches all four filters.</b></p><button class=b>Clear filters</button>"),
            ("No new month", "Monitor, on real records", f"<p><b>No new month yet.</b> The newest one checked is October 2026, fetched on 29 December 2026. The verdict was {STAMP[oct_['verdict']['verdict']][1]}, for {oct_['verdict']['human'][0]['trips']:,} trips. The next check runs on 15 January 2027.</p>"),
            ("Records unavailable", "Monitor", "<p><b>The live records didn’t load.</b> This is the copy saved with the site, from 29 December 2026.</p>"),
        ]),
    ]  # fmt: skip
    out = "<div style='padding-top:22px'><h1>Every state</h1><p class=muted>For review only. This page won’t be on the site.</p>"
    for title, items in S:
        out += f"<h2 style='margin-top:36px'>{title}</h2>" + "".join(
            f"<div class=state><div><h3>{a}</h3><small>{b}</small></div><div class=msg>{c}</div></div>"
            for a, b, c in items
        )
    return out + "</div>"


if __name__ == "__main__":
    trips = reads()
    lab = LABELS["C07_alibaba_qwen4-max_1"]
    claude = VERDICTS["C05_anthropic_claude-opus-5.6_1"]["reject"][0]["trips"]
    w = STORY["wrongly_rejected"]
    pages = {
        "home": ("FixReferee", "", home(trips)),
        "beat": ("Round 1", "Play", ask(0, trips)),
        "beat-3": ("Round 3", "Play", ask(2, trips)),
        "answer-1": ("Answer 1", "Play", answer(0, trips, "APPROVE", "It said $1.00. The code still says $0.30.", f"<p><code>abs(improvement_surcharge_clean) IN (0, <mark>0.30</mark>)</code></p><p>{w['trips']:,} genuine trips stayed invalid, worth ${w['net_total_usd']:,.2f} in total charges, net of refunds. It also dropped the check that charges must add up.</p>", "One extra test, “accepted totals must add up”, does catch it.", "Rejected it, for these reasons:")),
        "answer-3": ("Answer 3", "Play", answer(2, trips, "APPROVE", "The old fee was still being charged after the change.", f"<p>The date rule looks sensible, but {claude} trips that passed before now fail. Their charges add up, so they are genuine.</p>", "One extra test, “trips that add up must be valid”, does catch it.", "Rejected it, for these reasons:")),
        "answer-5": ("Answer 5", "Play", answer(4, trips, "APPROVE", "This fix is good. FixReferee wasn’t sure.", f"<p>It matches the approved answer on all {lab['scored_trips']:,} scored trips. This is a cost of FixReferee: a person has to look at a fix that was fine.</p>", "Here they were right.", "Asked for a person, because of this:")),
        "end": ("Your score", "Play", end()),
        "try": ("Try it live", "Try it live", live(trips)),
        "states": ("States", "", states()),
    }  # fmt: skip
    for name, (title, here, body) in pages.items():
        (HERE / f"{name}.html").write_text(page(title, here, body), "utf-8", newline="\n")
    keep = [{k: t[k] for k in ("key", "file", "row")} for t in trips]
    (HERE / "numbers/receipts.json").write_text(
        json.dumps(keep, indent=1) + "\n", "utf-8", newline="\n"
    )
    print("drawn", list(pages))
