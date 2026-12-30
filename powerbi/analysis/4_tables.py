"""Step 4. Turn steps 1 to 3 into the small tables the Power BI report reads.

Run from the project folder, after steps 1 to 3:  python powerbi/analysis/4_tables.py [work folder]
Nothing here is typed in by hand except the six change dates and what each check looks for.
"""

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "powerbi/analysis/work")
OUT = Path("powerbi/data")
OUT.mkdir(exist_ok=True)


def read(folder, pattern="*.csv", **k):
    return pd.concat([pd.read_csv(f, **k) for f in sorted((WORK / folder).glob(pattern))])


def save(df, name):
    df.to_csv(OUT / name, index=False, lineterminator="\n")
    print(f"{name:24}{len(df):6} rows")


money = lambda c: (c.astype(float) / 100).round(2)

# ---- 1 groups: what kind of trip, by month and vendor
G = read("groups", "groups_*.csv")
G["trip_group"] = G.kind.map(
    {
        "Metered": "Metered trips",
        "Metered, code 99": "Records that stopped",
        "Lyft": "Lyft bookings",
    }
).fillna("Other app bookings")
g = (
    G.groupby(["month", "vendor_id", "trip_group"])[
        ["trips", "cents", "miles", "miles_cents", "negative_fare_trips"]
    ]
    .sum()
    .reset_index()
)
g["charges"], g["miles_charges"], g["miles"] = (
    money(g.cents),
    money(g.miles_cents),
    g.miles.round(2),
)
save(
    g[
        [
            "month",
            "vendor_id",
            "trip_group",
            "trips",
            "charges",
            "miles",
            "miles_charges",
            "negative_fare_trips",
        ]
    ],
    "fact_group.csv",
)

# ---- 2 where the charges that used a rule would go
E = read("groups", "exposed_*.csv")
E["trips"] = E.trips.astype(int)
E["charges"] = money(E.cents)
E["outcome"] = E.outcome.replace({"Rejected anyway": "Other"})
E = E.groupby(["month", "rule_id", "outcome"])[["trips", "charges"]].sum().round(2).reset_index()
save(E, "fact_outcome.csv")

# ---- 3 daily alarm test
d = read("daily", parse_dates=["day"])
d = d[d.day.dt.strftime("%Y-%m") == d.month]
D = d.groupby("day").sum(numeric_only=True)
v7 = (
    d[d.vendor_id == 7]
    .groupby("day")[["cents", "gross", "g_now", "r_now"]]
    .sum()
    .reindex(D.index)
    .fillna(0)
)
D["g_vendor_7"] = D.g_now + v7.gross - v7.g_now
D["r_vendor_7"] = D.r_now + v7.cents - v7.r_now
EV = {
    "surcharge_100": ("$1.00 surcharge", "2022-12-19", "improvement_surcharge", "1.0"),
    "airport_175": ("$1.75 airport fee", "2023-04-05", "airport_fee", "1.75"),
    "vendor_7": ("New vendor: Helix", "2024-12-16", "vendor", "7"),
    "congestion_075": ("$0.75 zone fee", "2025-01-05", "congestion_zone_fee", "0.75"),
    "airport_200": ("$2.00 airport fee", "2026-03-15", "airport_fee", "2.0"),
    "source_hv0005": ("Lyft code HV0005", "2026-08-10", "booking_code", "HV0005"),
}
normal = D.g_now / D.gross
END = D.index.max()
C = read("codes", parse_dates=["day"], dtype={"value": str})
seen = C[C.trips >= 10].groupby(["field", "value"]).day.min()
days, tests = [], []
for k, (r, (name, start, field, value)) in enumerate(EV.items(), 1):
    s = pd.Timestamp(start)
    share = D["g_" + r] / D.gross
    lost = (D["r_" + r] - D.r_now) / 100
    w = pd.date_range(s - pd.Timedelta(days=14), s + pd.Timedelta(days=30))
    w = w[w <= END]
    days.append(
        pd.DataFrame(
            {
                "change_order": k,
                "change": name,
                "day": w,
                "day_number": (w - s).days,
                "rejected_if_missed": [share[x] if x >= s else normal[x] for x in w],
                "rejected_today": normal[w].values,
                "lost": [round(lost[x], 2) if x >= s else 0 for x in w],
            }
        )
    )
    first_new = seen[(field, value)]
    for check, level in [
        (f"Rejected share above {int(t * 100)}%" if t >= 0.01 else "Rejected share above 0.5%", t)
        for t in (0.005, 0.01, 0.02, 0.03, 0.05, 0.10)
    ] + [("New code or amount", None)]:
        for often, order in (("Every day", 1), ("Every week", 2), ("Every month", 3)):
            x = share[s:]
            hit = s if level is None else (x[x > level].index.min() if (x > level).any() else None)
            if hit is None or pd.isna(hit):
                found, amount = None, lost[s:].sum()
            else:
                if order == 1:
                    run = hit + pd.Timedelta(days=1)
                elif order == 2:
                    run = hit + pd.Timedelta(days=(7 - hit.weekday()))
                else:
                    run = (hit + pd.offsets.MonthBegin(1)).normalize()
                found, amount = (run - s).days, lost[s : run - pd.Timedelta(days=1)].sum()
            tests.append(
                (
                    k,
                    name,
                    start,
                    check,
                    ([0.005, 0.01, 0.02, 0.03, 0.05, 0.10].index(level) if level else 6),
                    level,
                    often,
                    order,
                    int(found is not None),
                    found,
                    round(amount, 2),
                )
            )
A = pd.concat(days)
A["rejected_if_missed"] = A.rejected_if_missed.round(6)
A["rejected_today"] = A.rejected_today.round(6)
save(A, "fact_change_day.csv")
T = pd.DataFrame(
    tests,
    columns=[
        "change_order",
        "change",
        "start_date",
        "check",
        "check_order",
        "alarm_level",
        "how_often",
        "often_order",
        "caught",
        "days_to_find",
        "lost_before_found",
    ],
)
both = (
    T[T.check.isin(["Rejected share above 3%", "New code or amount"])]
    .sort_values(["caught", "days_to_find"], ascending=[False, True])
    .groupby(["change", "how_often"], as_index=False)
    .first()
)
both["check"], both["check_order"], both["alarm_level"] = "Both checks", 7, 0.03
T = pd.concat([T, both[T.columns]]).sort_values(["check_order", "change_order", "often_order"])
T["days_to_find"] = T.days_to_find.astype("Int64")
save(T, "fact_check_test.csv")
# Alerts that were not one of the six changes: normal days above the level, or new values outside the six, since April 2022.
known = {(f, v) for _, _, f, v in EV.values()}
extra = sum(1 for k, v in seen.items() if v >= pd.Timestamp("2022-04-01") and k not in known)
K0 = T.drop_duplicates("check")[["check", "check_order", "alarm_level"]].copy()
K0["other_alerts"] = [
    extra
    if c == "New code or amount"
    else int((normal > 0.03).sum()) + extra
    if c == "Both checks"
    else int((normal > l).sum())
    for c, l in zip(K0.check, K0.alarm_level)
]
K0["days_tested"] = len(normal)
save(K0, "dim_check.csv")
print(K0.to_string())
# The 3% level was picked after seeing these changes. So also pick it fairly: from the other changes only, then test on the one left out.
first = {r: float((D["g_" + r] / D.gross)[pd.Timestamp(v[1])]) for r, v in EV.items()}
quiet = float(normal.drop([pd.Timestamp(v[1]) for v in EV.values()]).max())
H = []
for r, v in EV.items():
    level = (quiet * min(x for k, x in first.items() if k not in (r, "vendor_7"))) ** 0.5
    H.append((v[0], round(level, 4), round(first[r], 4), int(first[r] > level)))
H = pd.DataFrame(H, columns=["change", "level_from_the_others", "rejected_on_day_one", "caught"])
save(H, "holdout_test.csv")
print(H.to_string())
N = pd.DataFrame({"day": normal.index, "rejected_today": normal.round(6).values})
save(N, "fact_normal_day.csv")

# ---- 4 forecast of metered charges, tested on months it had not seen
y = G[G.kind == "Metered"].groupby("month").cents.sum() / 100
y.index = pd.PeriodIndex(y.index, freq="M")
perday = y / y.index.days_in_month
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX


def last(t, h):
    return np.repeat(t.iloc[-1], h)


def year(t, h):
    return t.iloc[-12:].values[:h]


def grown(t, h):
    return year(t, h) * (t.iloc[-3:].values / t.iloc[-15:-12].values).mean()


def smooth(t, h):
    return np.exp(
        ExponentialSmoothing(
            np.log(t.values),
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=12,
            initialization_method="estimated",
        )
        .fit()
        .forecast(h)
    )


def arima(t, h):
    return np.exp(
        SARIMAX(np.log(t.values), order=(0, 1, 1), seasonal_order=(0, 1, 1, 12))
        .fit(disp=0)
        .forecast(h)
    )


METHODS = {
    "Same month last year, adjusted for recent growth": grown,
    "Same month last year": year,
    "Seasonal ARIMA": arima,
    "Exponential smoothing": smooth,
    "Last month repeated": last,
}
B = []
for o in range(28, len(perday)):
    for n, f in METHODS.items():
        h = min(6, len(perday) - o)
        p = f(perday.iloc[:o], h)
        B += [
            (n, str(perday.index[o - 1]), k + 1, str(perday.index[o + k]), p[k], perday.iloc[o + k])
            for k in range(h)
        ]
B = pd.DataFrame(B, columns=["method", "made_after", "months_ahead", "month", "forecast", "actual"])
B["error"] = (B.forecast / B.actual - 1).abs()
S = (
    B.groupby("method")
    .agg(average_error=("error", "mean"), tests=("error", "size"))
    .round(4)
    .sort_values("average_error")
    .reset_index()
)
S.insert(0, "method_order", range(1, len(S) + 1))
save(S, "fact_forecast_test.csv")
best = S.method[0]
b = B[B.method == best]
ratio = b.actual / b.forecast
fut = pd.period_range(perday.index[-1] + 1, periods=6, freq="M")
p = METHODS[best](perday, 6) * fut.days_in_month
lo = [ratio[b.months_ahead == k + 1].quantile(0.1) for k in range(6)]
hi = [ratio[b.months_ahead == k + 1].quantile(0.9) for k in range(6)]
F = pd.concat(
    [
        pd.DataFrame({"month": y.index.astype(str), "actual": y.round(2).values}),
        pd.DataFrame(
            {
                "month": fut.astype(str),
                "forecast": p.round(0),
                "low": (p * lo).round(0),
                "high": (p * hi).round(0),
            }
        ),
    ]
)

# ---- 5 the next known change: $2.25 airport fee on 15 March 2027, using what the $2.00 change did a year earlier
lost = (D.r_airport_200 - D.r_now) / 100
M26, A26 = lost["2026-03-15":"2026-03-31"].sum(), lost["2026-04-01":"2026-04-30"].sum()
sm, sa = M26 / y["2026-03"], A26 / y["2026-04"]
f27 = F.set_index("month")
F["month_start"] = F.month + "-01"
save(F, "fact_forecast.csv")
risk = {
    "march_share": sm,
    "april_share": sa,
    **{
        f"{m}_{c}": f27.loc[k, c] * s
        for m, k, s in (("march", "2027-03", sm), ("april", "2027-04", sa))
        for c in ("forecast", "low", "high")
    },
    "same_change_2026_march": M26,
    "same_change_2026_april": A26,
    "first_day_2026": lost["2026-03-15"],
}
R = pd.DataFrame(
    [
        (
            "2027-03",
            *(round(risk[f"march_{c}"], -3) for c in ("forecast", "low", "high")),
            round(M26, 2),
        ),
        (
            "2027-04",
            *(round(risk[f"april_{c}"], -3) for c in ("forecast", "low", "high")),
            round(A26, 2),
        ),
    ],
    columns=["month", "at_risk", "at_risk_low", "at_risk_high", "same_change_2026"],
)
save(R, "fact_next_change.csv")

# ---- how late the warning comes with TLC's public files, which TLC says come about two months after the month ends
P = pd.DataFrame(
    [
        (v[0], v[1], str((pd.Timestamp(v[1]).replace(day=1) + pd.DateOffset(months=3)).date()))
        for v in EV.values()
    ],
    columns=["change", "start_date", "file_due"],
)
P["days_to_warning"] = (pd.to_datetime(P.file_due) - pd.to_datetime(P.start_date)).dt.days
save(P, "public_file_delay.csv")
print(P.to_string())

# ---- who sent the app-booked trips, since the files began to say (June 2026)
U = G[(G.month >= "2026-06") & ~G.kind.str.startswith("Metered")].copy()
U["sender"] = U.kind.replace({"App, sender not recorded": "Other", "Other app": "Other"})
save(U.groupby(["month", "sender"]).trips.sum().reset_index(), "app_trips_by_sender.csv")

# ---- checks
v = pd.read_csv("results/analytics/fact_month_vendor.csv")
x = pd.read_csv("results/analytics/fact_exposure.csv")
w = pd.read_csv("results/analytics/fact_what_if.csv")
sept = A[(A.change == "Lyft code HV0005")]
e9 = E[(E.month == "2026-09") & (E.outcome == "Would be lost")].set_index("rule_id").charges
K = [
    ("Trips in the new tables", g.trips.sum(), v.trips.sum()),
    ("Charges in the new tables", round(g.charges.sum(), 2), round(v.total_charges.sum(), 2)),
    (
        "Charges using a rule, all months",
        round(E.charges.sum(), 2),
        round(x.exposed_charges.sum(), 2),
    ),
    (
        "Lyft code missed, September 2026",
        round(lost_sum := ((D.r_source_hv0005 - D.r_now)["2026-09"].sum() / 100), 2),
        round(
            float(
                w[(w.month == "2026-09") & (w.rules_off == "source_hv0005")].missing_charges.iloc[0]
            ),
            2,
        ),
    ),
]
K = pd.DataFrame(K, columns=["check", "new_tables", "published_tables"])
K["difference"] = (K.new_tables - K.published_tables).round(2)
save(K, "check_new_tables.csv")
print(K.to_string())
print(json.dumps({k: round(float(v), 4) for k, v in risk.items()}, indent=1))
print(S.to_string())
print(F.tail(6).to_string())
print(
    T[
        (T.how_often.isin(["Every day", "Every week", "Every month"]))
        & T.check.isin(["Rejected share above 3%", "New code or amount"])
    ]
    .pivot_table(
        index=["check", "change_order", "change"],
        columns="often_order",
        values=["lost_before_found", "days_to_find"],
        dropna=False,
    )
    .round(0)
    .to_string()
)
print(
    {
        c: int((normal > l).sum())
        for c, l in (
            ("0.5%", 0.005),
            ("1%", 0.01),
            ("2%", 0.02),
            ("3%", 0.03),
            ("5%", 0.05),
            ("10%", 0.1),
        )
    },
    len(normal),
)
n10 = seen[seen >= "2022-04-01"].sort_values()
print(len(n10))
print(n10.to_string())
