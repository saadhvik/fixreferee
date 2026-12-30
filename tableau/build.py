"""Builds the Tableau workbook from the tidy table, then checks it against Tableau's published file rules."""

import os
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from data import d
from lxml import etree
from tableauhyperapi import (
    NULLABLE,
    Connection,
    CreateMode,
    HyperProcess,
    Inserter,
    SqlType,
    TableDefinition,
    TableName,
    Telemetry,
)

NAME = "Are New York yellow taxis growing"
DS = "federated.taxi0charges"
DASH = "Are yellow taxis growing?"
INK, SKY, AIR, BLUE, PALE, GREY, MUTE = (
    "#0b0b0c",
    "#56b5f8",
    "#a3d9ff",
    "#1583db",
    "#a3d9ff",
    "#b4c0c9",
    "#3b4147",
)
COLS = [
    ("Month", "date"),
    ("Vendor", "string"),
    ("Kind", "string"),
    ("Trips", "integer"),
    ("Charges", "real"),
    ("Miles", "real"),
    ("Charges on trips with miles", "real"),
    ("Trips with a negative fare", "integer"),
    ("Trips a year earlier", "integer"),
    ("Charges a year earlier", "real"),
]
q = quoteattr


# ---------- the data, as a Tableau extract
def hyper(path):
    t = TableName("Extract", "Extract")
    sql = {
        "date": SqlType.date(),
        "string": SqlType.text(),
        "integer": SqlType.big_int(),
        "real": SqlType.double(),
    }
    # The engine writes a log where it is started. Send it to a folder that is thrown away.
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as logs,
        HyperProcess(
            Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_dir": logs}
        ) as h,
        Connection(h.endpoint, path, CreateMode.CREATE_AND_REPLACE) as c,
    ):
        c.catalog.create_schema("Extract")
        table = TableDefinition(t, [TableDefinition.Column(n, sql[k], NULLABLE) for n, k in COLS])
        c.catalog.create_table(table)
        with Inserter(c, table) as ins:
            for r in d.itertuples(index=False):
                ins.add_row(
                    [
                        v.date()
                        if k == "date"
                        else int(v)
                        if k == "integer"
                        else float(v)
                        if k == "real"
                        else v
                        for v, (_, k) in zip(r, COLS)
                    ]
                )
            ins.execute()
        assert c.execute_scalar_query(f'select sum("Trips") from {t}') == 205804139


# ---------- calculations. Chosen month is a parameter; every other figure follows from it.
P = "[Parameters].[Parameter 1]"


def chosen(field, kind=None, shift=0):
    test = f"[Month] = {P}" + (f" AND {kind}" if kind else "")
    return f"SUM(IF {test} THEN [{field}] END)"


MET, APP = "[Kind] = 'Metered'", "STARTSWITH([Kind], 'App')"
PCT, MONEY, SHARE, DOLLAR = (
    "*+0.0%;-0.0%;0.0%",
    'c"$"#,##0,,.0M;-"$"#,##0,,.0M',
    "p0.0%",
    'c"$"#,##0.00;-"$"#,##0.00',
)
FLOOR = "Shown only when the year before had at least $100,000 of charges"


def change(now, before):
    return f"IF {before} >= 100000 THEN {now} / {before} - 1 END"


CALCS = {  # id: (caption, type, role, format, formula, comment)
    "all_change": (
        "All charges",
        "real",
        "measure",
        PCT,
        change("SUM([Charges])", "SUM([Charges a year earlier])"),
        "Change on the same month a year earlier, every trip. " + FLOOR,
    ),
    "met_change": (
        "Metered trips",
        "real",
        "measure",
        PCT,
        change(
            f"SUM(IF {MET} THEN [Charges] END)", f"SUM(IF {MET} THEN [Charges a year earlier] END)"
        ),
        "The same, for metered trips only. Leaves out records that stopped in June 2026",
    ),
    "pick_all": ("Charges, chosen month", "real", "measure", MONEY, chosen("Charges"), ""),
    "pick_all_change": (
        "Change, chosen month",
        "real",
        "measure",
        PCT,
        change(chosen("Charges"), chosen("Charges a year earlier")),
        FLOOR,
    ),
    "pick_met": (
        "Metered charges, chosen month",
        "real",
        "measure",
        MONEY,
        chosen("Charges", MET),
        "",
    ),
    "pick_met_change": (
        "Metered change, chosen month",
        "real",
        "measure",
        PCT,
        change(chosen("Charges", MET), chosen("Charges a year earlier", MET)),
        FLOOR,
    ),
    "pick_app": (
        "App-booked share, chosen month",
        "real",
        "measure",
        SHARE,
        f"{chosen('Charges', APP)} / {chosen('Charges')}",
        "",
    ),
    "pick_app_last": (
        "App-booked share, a year earlier",
        "real",
        "measure",
        SHARE,
        f"{chosen('Charges a year earlier', APP)} / {chosen('Charges a year earlier')}",
        "",
    ),
    "per_mile": (
        "Charge per mile",
        "real",
        "measure",
        DOLLAR,
        "SUM([Charges on trips with miles]) / SUM([Miles])",
        "Only trips with a distance of 0 to 100 miles",
    ),
    "booking": (
        "Booking",
        "string",
        "dimension",
        None,
        f"IF {APP} THEN 'App-booked' ELSEIF {MET} THEN 'Metered' ELSE 'Records that stopped' END",
        "",
    ),
    "in_month": ("Is the chosen month", "boolean", "dimension", None, f"[Month] = {P}", ""),
    "same": (
        "Every mark",
        "string",
        "dimension",
        None,
        "'every mark'",
        "The same word on every mark, so clicking one month does not grey out the other line",
    ),
    "since_2024": (
        "Since 2024",
        "boolean",
        "dimension",
        None,
        "[Month] >= #2024-01-01#",
        "In 2023 all charges and metered trips stay within 3 points of each other, so the comparison starts in 2024",
    ),
    "size": (
        "Share of all charges that month",
        "real",
        "measure",
        SHARE,
        "SUM([Charges]) / MIN({ FIXED [Month] : SUM([Charges]) })",
        "A level of detail expression: the month's total ignores the kind of trip on the chart",
    ),
}
months = [m.strftime("%Y-%m-%d") for m in sorted(d.Month.unique()) if m.year >= 2024]
TYPE = {
    "date": ("dimension", "ordinal"),
    "string": ("dimension", "nominal"),
    "integer": ("measure", "quantitative"),
    "real": ("measure", "quantitative"),
}


def col(n):
    k = dict(COLS)[n]
    role, t = TYPE[k]
    return f'<column datatype="{k}" name="[{n}]" role="{role}" type="{t}"/>'


def calc(i):
    cap, k, role, fmt, f, note = CALCS[i]
    t = "quantitative" if role == "measure" else "nominal"
    desc = (
        f"<desc><formatted-text><run>{escape(note)}</run></formatted-text></desc>" if note else ""
    )
    return (
        f'<column caption={q(cap)} datatype="{k}"'
        + (f" default-format={q(fmt)}" if fmt else "")
        + f' name="[Calculation_{i}]" role="{role}" type="{t}"><calculation class="tableau" formula={q(f)}/>{desc}</column>'
    )


def pcol(short=False):
    m = (
        ""
        if short
        else "<members>" + "".join(f'<member value="#{x}#"/>' for x in months) + "</members>"
    )
    return f'<column caption="Month to compare" datatype="date" default-format="*mmmm yyyy" name="[Parameter 1]" param-domain-type="list" role="measure" type="quantitative" value="#{months[-1]}#"><calculation class="tableau" formula="#{months[-1]}#"/>{m}</column>'


INST = {
    "month": ("Month", "Month-Trunc", "[tmn:Month:qk]", "quantitative"),
    "vendor": ("Vendor", "None", "[none:Vendor:nk]", "nominal"),
    "kind": ("Kind", "None", "[none:Kind:nk]", "nominal"),
    "charges": ("Charges", "Sum", "[sum:Charges:qk]", "quantitative"),
}


def ref(i):
    return (
        f"[{DS}].{INST[i][2]}"
        if i in INST
        else f"[{DS}].[{'none' if CALCS[i][2] == 'dimension' else 'usr'}:Calculation_{i}:{'nk' if CALCS[i][2] == 'dimension' else 'qk'}]"
    )


def instance(i):
    if i in INST:
        c, der, n, t = INST[i]
        return f'<column-instance column="[{c}]" derivation="{der}" name="{n}" pivot="key" type="{t}"/>'
    dim = CALCS[i][2] == "dimension"
    return f'<column-instance column="[Calculation_{i}]" derivation="{"None" if dim else "User"}" name="{ref(i).split("].", 1)[1]}" pivot="key" type="{"nominal" if dim else "quantitative"}"/>'


def run(t, size=11, color=INK, bold=False, font="Tableau Book", align=None):
    return (
        f'<run fontname="{"Tableau Semibold" if bold else font}" fontsize="{size}" fontcolor="{color}"'
        + (f' fontalignment="{align}"' if align is not None else "")
        + f">{escape(t)}</run>"
    )


BR = "<run>\u00c6\n</run>"  # how Tableau writes a line break


def text(*runs):
    return "<formatted-text>" + "".join(runs) + "</formatted-text>"


MN = f"[{DS}].[:Measure Names]"


def sid(n):
    return (
        f'<simple-id uuid="{{{str(uuid.uuid5(uuid.NAMESPACE_URL, "fixreferee/" + n)).upper()}}}"/>'
    )


def base_style(extra="", axis=""):
    clear = "".join(
        f'<style-rule element="{e}"><format attr="stroke-size" value="0"/><format attr="line-visibility" value="off"/></style-rule>'
        for e in ("table-div", "header-div")
    )
    return f'''<style><style-rule element="worksheet"><format attr="font-family" value="Tableau Book"/><format attr="font-size" value="8"/><format attr="color" value="{MUTE}"/><format attr="display-field-labels" scope="cols" value="false"/><format attr="display-field-labels" scope="rows" value="false"/></style-rule>
<style-rule element="axis"><format attr="stroke-size" value="0"/><format attr="tick-color" value="#00000000"/>{axis}</style-rule>
<style-rule element="gridline"><format attr="stroke-color" value="#e6ebef"/><format attr="line-visibility" scope="rows" value="on"/><format attr="line-visibility" scope="cols" value="off"/></style-rule><style-rule element="zeroline"><format attr="stroke-color" value="{INK}"/><format attr="stroke-size" value="1"/><format attr="line-visibility" value="on"/></style-rule>{clear}
<style-rule element="table"><format attr="background-color" value="#ffffff"/></style-rule>{extra}</style>'''


def no_title(i, scope):
    return f'<format attr="title" class="0" field="{i}" scope="{scope}" value=""/>'


def years():
    return f'<encoding attr="space" class="0" field="{ref("month")}" field-type="quantitative" major-origin="#2024-01-01#" major-spacing="1" major-units="years" minor-show="false" scope="cols" type="space"/>'


def boolean(i):
    return f'<filter class="categorical" column="{ref(i)}"><groupfilter function="member" level="{ref(i).split("].", 1)[1]}" member="true"/></filter>'


def member(i, v):
    return f'<filter class="categorical" column="{ref(i)}"><groupfilter function="member" level="{ref(i).split("].", 1)[1]}" member={q(chr(34) + v + chr(34))}/></filter>'


def sheet(
    name,
    title,
    uses,
    mark,
    enc,
    rows,
    cols,
    style="",
    axis="",
    filters="",
    slices=(),
    sort="",
    tip=None,
    label=None,
    mark_style="",
    refline="",
    params=False,
    measure_names=False,
    sizing="",
):
    calcs = [u for u in uses if u in CALCS]
    phys = {INST[u][0] for u in uses if u in INST}
    need = " ".join(CALCS[c][4] for c in calcs)
    phys |= {n for n, _ in COLS if f"[{n}]" in need}
    par = params or P in need
    dep = (
        "".join(sorted(col(n) for n in phys))
        + "".join(calc(c) for c in sorted(calcs))
        + "".join(sorted(instance(u) for u in uses))
    )
    names = (
        '<column datatype="string" name="[:Measure Names]" role="dimension" type="nominal"/>'
        if measure_names
        else ""
    )
    ds = (
        f'<datasources><datasource caption="Yellow taxi charges" name="{DS}"/>'
        + ('<datasource name="Parameters"/>' if par else "")
        + "</datasources>"
    )
    pdep = (
        f'<datasource-dependencies datasource="Parameters">{pcol(True)}</datasource-dependencies>'
        if par
        else ""
    )
    sl = (
        "<slices>" + "".join(f"<column>{s}</column>" for s in slices) + "</slices>"
        if slices
        else ""
    )
    tipx = (
        f'<customized-tooltip show-buttons="false">{text(*tip)}</customized-tooltip>' if tip else ""
    )
    labx = f"<customized-label>{text(*label)}</customized-label>" if label else ""
    ttl = f"<layout-options><title>{text(*title)}</title></layout-options>" if title else ""
    return f'''<worksheet name={q(name)}>{ttl}<table><view>{ds}{pdep}<datasource-dependencies datasource="{DS}">{names}{dep}</datasource-dependencies>{filters}{sort}{sl}<aggregation value="true"/></view>
{base_style(style, axis)}<panes><pane selection-relaxation-option="selection-relaxation-allow"><view><breakdown value="auto"/></view><mark class="{mark}"/>{sizing}<encodings>{enc}</encodings>{refline}{tipx}{labx}<style><style-rule element="mark">{mark_style}</style-rule></style></pane></panes>
<rows>{rows}</rows><cols>{cols}</cols></table>{sid(name)}</worksheet>'''


def tile(name, big, small, lead, uses, color):
    enc = "".join(f'<text column="{ref(u)}"/>' for u in uses)
    lab = [run(f"<{ref(big)}>", 20, color, True, align=0), BR] + [
        run(f"<{ref(x)}>", 9, INK, True) if x in CALCS else run(x, 9, MUTE) for x in small
    ]
    return sheet(
        name,
        [run(lead, 10, INK, True)],
        uses,
        "Text",
        enc,
        "",
        "",
        label=lab,
        tip=[run(lead, 10, INK, True)],
        style='<style-rule element="cell"><format attr="text-align" value="left"/><format attr="vertical-align" value="top"/></style-rule>',
        mark_style='<format attr="mark-labels-show" value="true"/>',
    )


def key(*pairs):
    return [x for c, t in pairs for x in (run("\u25a0 ", 9, c), run(t + "   ", 9, INK))]


S = {}
S["All charges"] = tile(
    "All charges",
    "pick_all_change",
    ["in a year, to ", "pick_all"],
    "All charges",
    ["pick_all_change", "pick_all"],
    BLUE,
)
S["Metered trips"] = tile(
    "Metered trips",
    "pick_met_change",
    ["in a year, to ", "pick_met"],
    "Metered trips only",
    ["pick_met_change", "pick_met"],
    INK,
)
S["App share"] = tile(
    "App share",
    "pick_app",
    ["was ", "pick_app_last", " a year earlier"],
    "Booked by app",
    ["pick_app", "pick_app_last"],
    INK,
)

mn = lambda i: f"&quot;{ref(i)}&quot;"
S["Two answers"] = sheet(
    "Two answers",
    [
        run("Same taxis, two answers", 12, INK, True),
        BR,
        run(
            "Charges against the same month a year earlier. Click a month to compare it.   ",
            9,
            MUTE,
        ),
        *key((BLUE, "All charges"), (INK, "Metered trips only")),
    ],
    ["month", "all_change", "met_change", "since_2024", "same"],
    "Line",
    f'<color column="{MN}"/><lod column="{ref("same")}"/><tooltip column="{ref("all_change")}"/><tooltip column="{ref("met_change")}"/>',
    f"[{DS}].[Multiple Values]",
    ref("month"),
    measure_names=True,
    filters=f'<filter class="categorical" column="{MN}"><groupfilter function="union"><groupfilter function="member" level="[:Measure Names]" member="{mn("all_change")}"/><groupfilter function="member" level="[:Measure Names]" member="{mn("met_change")}"/></groupfilter></filter>'
    + boolean("since_2024"),
    slices=[MN, ref("since_2024")],
    axis=no_title(f"[{DS}].[Multiple Values]", "rows") + no_title(ref("month"), "cols") + years(),
    style=f'<style-rule element="cell"><format attr="text-format" field="[{DS}].[Multiple Values]" value="*+0.0%;-0.0%;0.0%"/></style-rule><style-rule element="label"><format attr="text-format" field="[{DS}].[Multiple Values]" value="*+0%;-0%;0%"/></style-rule>',
    tip=[
        run(f"<{ref('month')}>", 12, INK, True),
        BR,
        run("All charges: ", 11, MUTE),
        run(f"<{ref('all_change')}>", 11, BLUE, True),
        BR,
        run("Metered trips only: ", 11, MUTE),
        run(f"<{ref('met_change')}>", 11, INK, True),
        BR,
        run("Against the same month a year earlier", 9, MUTE),
    ],
    params=True,
    refline=f'<reference-line axis-column="{ref("month")}" enable-instant-analytics="false" formula="min" id="refline0" label-type="none" scope="per-table" value-column="{P}" z-order="1"/>',
    mark_style='<format attr="size" value="1.6"/><format attr="mark-labels-show" value="false"/>',
)
S["Charges by type of trip"] = sheet(
    "Charges by type of trip",
    [
        run("Charges by type of trip", 12, INK, True),
        BR,
        *key((INK, "Metered"), (SKY, "App-booked"), (BLUE, "Lyft")),
        BR,
        *key((GREY, "Records that stopped")),
    ],
    ["month", "kind", "charges", "size"],
    "Bar",
    f'<color column="{ref("kind")}"/><tooltip column="{ref("size")}"/>',
    ref("charges"),
    ref("month"),
    axis=no_title(ref("charges"), "rows") + no_title(ref("month"), "cols") + years(),
    style=f'<style-rule element="cell"><format attr="text-format" field="{ref("charges")}" value=\'c&quot;$&quot;#,##0,,.0M;-&quot;$&quot;#,##0,,.0M\'/></style-rule><style-rule element="label"><format attr="text-format" field="{ref("charges")}" value=\'c&quot;$&quot;#,##0,,M;-&quot;$&quot;#,##0,,M\'/></style-rule>',
    sort=f'<manual-sort column="{ref("kind")}" direction="ASC"><dictionary>'
    + "".join(
        f"<bucket>&quot;{v}&quot;</bucket>"
        for v in ("App-booked, Lyft", "App-booked, other", "Records that stopped", "Metered")
    )
    + "</dictionary></manual-sort>",
    tip=[
        run(f"<{ref('month')}>", 12, INK, True),
        BR,
        run(f"<{ref('kind')}>: ", 11, MUTE),
        run(f"<{ref('charges')}>", 11, INK, True),
        BR,
        run(f"<{ref('size')}>", 11, INK, True),
        run(" of the month", 11, MUTE),
    ],
    mark_style='<format attr="has-stroke" value="false"/>',
)
S["Curb per mile"] = sheet(
    "Curb per mile",
    [
        run("App trips looked too cheap", 12, INK, True),
        BR,
        run(
            "Curb\u2019s charge per mile went from $3.54 to $10.38 in one month, December 2025.",
            9,
            MUTE,
        ),
        BR,
        *key((BLUE, "App-booked"), (INK, "Metered")),
    ],
    ["month", "booking", "per_mile", "vendor", "since_2024"],
    "Line",
    f'<color column="{ref("booking")}"/>',
    ref("per_mile"),
    ref("month"),
    filters=member("vendor", "Curb") + boolean("since_2024"),
    slices=[ref("vendor"), ref("since_2024")],
    axis=no_title(ref("per_mile"), "rows") + no_title(ref("month"), "cols") + years(),
    style=f'<style-rule element="label"><format attr="text-format" field="{ref("per_mile")}" value=\'c&quot;$&quot;#,##0.00;-&quot;$&quot;#,##0.00\'/></style-rule>',
    tip=[
        run(f"<{ref('month')}>", 12, INK, True),
        BR,
        run(f"<{ref('booking')}>: ", 11, MUTE),
        run(f"<{ref('per_mile')}>", 11, INK, True),
        run(" a mile", 11, MUTE),
    ],
    mark_style='<format attr="size" value="1.6"/>',
)
S["By company"] = sheet(
    "By company",
    [run("By company", 12, INK, True), BR, run("Click one to filter the page.", 9, MUTE)],
    ["in_month", "vendor", "pick_all", "pick_all_change"],
    "Bar",
    f'<text column="{ref("pick_all")}"/><text column="{ref("pick_all_change")}"/>',
    ref("vendor"),
    ref("pick_all"),
    axis=no_title(ref("pick_all"), "cols")
    + f'<format attr="display" class="0" field="{ref("pick_all")}" scope="cols" value="false"/>'
    + f'<encoding attr="space" class="0" field="{ref("pick_all")}" field-type="quantitative" max="340000000.0" min="0.0" range-type="fixed" scope="cols" type="space"/>',
    filters=boolean("in_month"),
    slices=[ref("in_month")],
    sort=f'<computed-sort column="{ref("vendor")}" direction="DESC" using="{ref("pick_all")}"/>',
    style='<style-rule element="gridline"><format attr="line-visibility" scope="rows" value="off"/></style-rule>',
    label=[run(f"<{ref('pick_all')}>", 8, INK, True), run(f" <{ref('pick_all_change')}>", 8, MUTE)],
    tip=[
        run(f"<{ref('vendor')}>", 12, INK, True),
        BR,
        run(f"<{ref('pick_all')}>", 11, INK, True),
        run(", ", 11, MUTE),
        run(f"<{ref('pick_all_change')}>", 11, INK, True),
        run(" on a year earlier", 11, MUTE),
    ],
    mark_style=f'<format attr="mark-color" value="{SKY}"/><format attr="mark-labels-show" value="true"/><format attr="mark-labels-cull" value="false"/>',
)

# ---------- the dashboard, placed by pixel on a fixed page
W, H = 1200, 980
zid = [3]


def zone(x, y, w, h, body="", style="", **a):
    zid[0] += 1
    at = "".join(f" {k.replace('_', '-')}={q(str(v))}" for k, v in a.items())
    return f'<zone h="{round(h * 100000 / H)}" id="{zid[0]}" w="{round(w * 100000 / W)}" x="{round(x * 100000 / W)}" y="{round(y * 100000 / H)}"{at}>{body}{style}</zone>'


CARD = '<zone-style><format attr="border-style" value="none"/><format attr="border-width" value="0"/><format attr="margin" value="0"/><format attr="padding" value="12"/><format attr="background-color" value="#ffffff"/><format attr="corner-radius" value="14"/></zone-style>'
BARE = '<zone-style><format attr="border-style" value="none"/><format attr="border-width" value="0"/><format attr="margin" value="0"/></zone-style>'
G, M = 16, 28
third = (W - 2 * M - 3 * G) / 4
low = [
    ("Curb per mile", 396),
    ("Charges by type of trip", 356),
    ("By company", W - 2 * M - 2 * G - 396 - 356),
]
picker = text(
    run("Month to compare", 10, INK, True), BR, run("Pick one, or click the chart.", 9, MUTE)
)
zones = [
    zone(
        M,
        14,
        W - 2 * M,
        96,
        text(
            run("Are New York\u2019s yellow taxis growing?", 22, INK, True),
            BR,
            run(
                "The files can\u2019t say yet. Two ways of counting disagree, because the records changed on the way.",
                11,
                INK,
            ),
        ),
        BARE,
        type_v2="text",
    ),
    *[
        zone(M + i * (third + G), 112, third, 164, "", CARD, name=n)
        for i, n in enumerate(("All charges", "Metered trips", "App share"))
    ],
    zone(
        M + 3 * (third + G),
        112,
        third,
        164,
        picker,
        CARD,
        type_v2="paramctrl",
        param=P,
        mode="compact",
        custom_title="true",
    ),
    zone(M, 292, W - 2 * M, 288, "", CARD, name="Two answers"),
    *[
        zone(M + sum(x[1] for x in low[:i]) + i * G, 596, w, 304, "", CARD, name=n)
        for i, (n, w) in enumerate(low)
    ],
    zone(
        M,
        906,
        W - 2 * M,
        72,
        text(
            run(
                "Every trip in New York\u2019s 58 monthly yellow taxi files, January 2022 to October 2026: 205,804,139 trips. App-booked means payment code 0. Lyft is named from August 2026. In 2023 the two counts stay within 3 points, so the comparison starts in 2024. From December 2026, Curb\u2019s app trips can be compared with a year earlier.",
                8,
                INK,
            )
        ),
        BARE,
        type_v2="text",
    ),
]
used = f'<datasources><datasource name="Parameters"/></datasources><datasource-dependencies datasource="Parameters">{pcol(True)}</datasource-dependencies>'
dash = f'''<dashboard name={q(DASH)}><style><style-rule element="dash-text"><format attr="color" value="{INK}"/></style-rule></style>
<size maxheight="{H}" maxwidth="{W}" minheight="{H}" minwidth="{W}" sizing-mode="fixed"/>{used}<zones><zone h="100000" id="3" type-v2="layout-basic" w="100000" x="0" y="0"><zone-style><format attr="background-color" value="{AIR}"/></zone-style></zone>{"".join(zones)}</zones>{sid(DASH)}</dashboard>'''
actions = f'''<actions><action caption="Show one company" name="[Action1]"><activation auto-clear="true" type="on-select"/><source dashboard={q(DASH)} type="sheet" worksheet="By company"/><command command="tsc:tsl-filter"><param name="exclude" value="By company,Curb per mile"/><param name="special-fields" value="all"/><param name="target" value={q(DASH)}/></command></action>
<action caption="Keep both lines in colour" name="[Action3]"><activation auto-clear="true" type="on-select"/><source dashboard={q(DASH)} type="sheet" worksheet="Two answers"/><command command="tsc:brush"><param name="exclude" value={q(",".join(n for n in S if n != "Two answers"))}/><param name="field-captions" value="Every mark"/><param name="target" value={q(DASH)}/></command></action>
<edit-parameter-action caption="Compare the month I click" name="[Action2]"><activation auto-clear="false" type="on-select"/><source dashboard={q(DASH)} type="sheet" worksheet="Two answers"/><agg-type type="attr"/><clear-option type="do-nothing" value="d:{months[-1]}"/><params><param name="source-field" value="{ref("month")}"/><param name="target-parameter" value="{P}"/></params></edit-parameter-action></actions>'''


def window(n):
    return f'<window class="worksheet" name={q(n)}><cards><edge name="left"><strip size="160"><card type="pages"/><card type="filters"/><card type="marks"/></strip></edge><edge name="top"><strip size="2147483647"><card type="columns"/></strip><strip size="2147483647"><card type="rows"/></strip><strip size="31"><card type="title"/></strip></edge></cards>{sid("w-" + n)}</window>'


windows = (
    '<windows saved-dpi-scale-factor="1" source-height="30">'
    + "".join(window(n) for n in S)
    + f'<window class="dashboard" maximized="true" name={q(DASH)}><viewpoints>'
    + "".join(f'<viewpoint name={q(n)}><zoom type="entire-view"/></viewpoint>' for n in S)
    + f'</viewpoints><active id="-1"/>{sid("w-" + DASH)}</window></windows>'
)

# Tableau Public 2026.3 turned down the one-line <ManifestByVersion/> header, so the features are named one by one, as Tableau's own saved files do
FEATURES = [
    "AccessibilityEditableAltText",
    "AccessibleZoneTabOrder",
    "AnimationOnByDefault",
    "AutoCreateAndUpdateDSDPhoneLayouts",
    "DashboardRoundedCorners",
    "MarkAnimation",
    "ParameterAction",
    "ParameterActionClearSelection",
    "SchemaViewerObjectModel",
    "SetMembershipControl",
    "SheetIdentifierTracking",
    "SortTagCleanup",
    "WindowsPersistSimpleIdentifiers",
    "ZoneBackgroundTransparency",
    "ZoneFriendlyName",
]
RT = {"date": "133", "string": "129", "integer": "20", "real": "5"}
meta = "".join(
    f'<metadata-record class="column"><remote-name>{n}</remote-name><remote-type>{RT[k]}</remote-type><local-name>[{n}]</local-name><parent-name>[Extract]</parent-name><remote-alias>{n}</remote-alias><ordinal>{i}</ordinal><local-type>{k}</local-type><aggregation>{"Year" if k == "date" else "Count" if k == "string" else "Sum"}</aggregation><contains-null>true</contains-null></metadata-record>'
    for i, (n, k) in enumerate(COLS)
)
palette = lambda field, m: (
    f'<encoding attr="color" field="{field}" type="palette">'
    + "".join(f'<map to="{c}"><bucket>{v}</bucket></map>' for v, c in m)
    + "</encoding>"
)
Q = lambda v: f"&quot;{v}&quot;"
ds = f'''<datasources><datasource hasconnection="false" inline="true" name="Parameters" version="18.1"><aliases enabled="yes"/>{pcol()}</datasource>
<datasource caption="Yellow taxi charges" inline="true" name="{DS}" version="18.1"><connection class="federated"><named-connections><named-connection caption="Yellow taxi charges" name="hyper.taxi0charges"><connection authentication="auth-none" author-locale="en_US" class="hyper" dbname="Data/taxi_charges.hyper" default-settings="yes" schema="Extract" server="" sslmode="" tablename="Extract" username="tableau_internal_user"/></named-connection></named-connections><relation connection="hyper.taxi0charges" name="Extract" table="[Extract].[Extract]" type="table"/><metadata-records>{meta}</metadata-records></connection><aliases enabled="yes"/>
{"".join(col(n) for n, _ in COLS)}{"".join(calc(c) for c in CALCS)}{instance("kind")}{instance("booking")}<layout dim-ordering="alphabetic" measure-ordering="alphabetic" show-structure="true"/>
<style><style-rule element="mark">{palette(ref("kind").split("].", 1)[1], [(Q("Metered"), INK), (Q("App-booked, other"), SKY), (Q("App-booked, Lyft"), BLUE), (Q("Records that stopped"), GREY)])}{palette(ref("booking").split("].", 1)[1], [(Q("Metered"), INK), (Q("App-booked"), BLUE), (Q("Records that stopped"), GREY)])}{palette("[:Measure Names]", [(mn("all_change"), BLUE), (mn("met_change"), INK)])}</style-rule></style></datasource></datasources>'''
twb = f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version="18.1" source-build="0.0.0 (0000.0.0.0)" source-platform="win" version="18.1" xmlns:user="http://www.tableausoftware.com/xml/user"><document-format-change-manifest>{"".join(f"<{f}/>" for f in FEATURES)}</document-format-change-manifest><preferences><preference name="ui.encoding.shelf.height" value="24"/></preferences>{ds}{actions}<worksheets>{"".join(S.values())}</worksheets><dashboards>{dash}</dashboards>{windows}</workbook>"""


def check(doc) -> bool:
    """Tableau publishes its file rules at github.com/tableau/tableau-document-schemas. Clone it and set TABLEAU_SCHEMAS to its schemas folder."""
    folder = os.environ.get("TABLEAU_SCHEMAS")
    if not folder:
        print("Not checked against Tableau's file rules: TABLEAU_SCHEMAS is not set")
        return True
    # The rules name two small companion files that Tableau does not include, so these stand in for them.
    user = '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="http://www.tableausoftware.com/xml/user"><xs:attributeGroup name="UserAttributes-AG"><xs:anyAttribute namespace="http://www.tableausoftware.com/xml/user" processContents="skip"/></xs:attributeGroup></xs:schema>'
    xml = '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="http://www.w3.org/XML/1998/namespace"><xs:attribute name="base" type="xs:anyURI"/></xs:schema>'
    good = True
    for release in ("2026_1", "2026_3"):
        with tempfile.TemporaryDirectory() as tmp:
            text = (Path(folder) / release / f"twb_{release.replace('_', '.')}.0.xsd").read_text(
                "utf-8"
            )
            for space, name, body in (
                ("http://www.tableausoftware.com/xml/user", "user.xsd", user),
                ("http://www.w3.org/XML/1998/namespace", "xml.xsd", xml),
            ):
                (Path(tmp) / name).write_text(body, "utf-8")
                text = text.replace(
                    f'<xs:import namespace="{space}"/>',
                    f'<xs:import namespace="{space}" schemaLocation="{name}"/>',
                )
            (Path(tmp) / "twb.xsd").write_text(text, "utf-8")
            rules = etree.XMLSchema(etree.parse(str(Path(tmp) / "twb.xsd")))
        if rules.validate(doc):
            print(release, "valid")
        else:
            good = False
            print(
                release,
                *(f"line {e.line}: {e.message[:300]}" for e in list(rules.error_log)[:14]),
                sep="\n  ",
            )
    return good


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    ok = check(etree.fromstring(twb.encode("utf-8")))
    with tempfile.TemporaryDirectory() as tmp:
        extract = str(Path(tmp) / "taxi_charges.hyper")
        hyper(extract)
        with zipfile.ZipFile(here / f"{NAME}.twbx", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{NAME}.twb", twb)
            z.write(extract, "Data/taxi_charges.hyper")
    print((here / f"{NAME}.twbx").stat().st_size, "bytes")
    sys.exit(0 if ok else 1)
