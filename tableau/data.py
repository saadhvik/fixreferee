"""Makes one tidy table for Tableau from the project's own files. Nothing is estimated or typed in."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
g = pd.read_csv(ROOT / "powerbi/data/fact_group.csv")
v = pd.read_csv(ROOT / "results/analytics/dim_vendor.csv")
kind = {
    "Metered trips": "Metered",
    "Records that stopped": "Records that stopped",
    "Lyft bookings": "App-booked, Lyft",
    "Other app bookings": "App-booked, other",
}
g["Kind"] = g.trip_group.map(kind)
assert g.Kind.notna().all()
g = g.merge(v[["vendor_id", "vendor_name"]], on="vendor_id")
g["Vendor"] = g.vendor_name.str.replace(" (not in the dictionary)", "", regex=False)
g["Vendor"] = g.Vendor.replace(
    {
        "Creative Mobile Technologies": "Creative Mobile",
        "Curb Mobility": "Curb",
        "Myle Technologies": "Myle",
    }
)  # short names, so they fit beside a bar
g["Month"] = pd.to_datetime(g.month + "-01")
base = g[
    ["Month", "Vendor", "Kind", "trips", "charges", "miles", "miles_charges", "negative_fare_trips"]
].copy()
# The same rows moved one year forward, so every month carries its own "a year earlier" figure and filters keep both sides in step.
last = base[["Month", "Vendor", "Kind", "trips", "charges"]].copy()
last["Month"] = last.Month + pd.DateOffset(years=1)
last = last[last.Month <= base.Month.max()].rename(
    columns={"trips": "trips_ly", "charges": "charges_ly"}
)
d = (
    base.merge(last, on=["Month", "Vendor", "Kind"], how="outer")
    .sort_values(["Month", "Vendor", "Kind"])
    .reset_index(drop=True)
)
num = [
    "trips",
    "charges",
    "miles",
    "miles_charges",
    "negative_fare_trips",
    "trips_ly",
    "charges_ly",
]
d[num] = d[num].fillna(0)
assert int(d.trips.sum()) == 205804139 and round(d.charges.sum(), 2) == 5563971171.56
d.columns = [
    "Month",
    "Vendor",
    "Kind",
    "Trips",
    "Charges",
    "Miles",
    "Charges on trips with miles",
    "Trips with a negative fare",
    "Trips a year earlier",
    "Charges a year earlier",
]
if __name__ == "__main__":
    d.to_csv("taxi_charges.csv", index=False)
    print(len(d))
    m = d.groupby("Month")[["Charges", "Charges a year earlier"]].sum()
    a = m.Charges / m["Charges a year earlier"] - 1
    k = d[d.Kind == "Metered"].groupby("Month")[["Charges", "Charges a year earlier"]].sum()
    b = k.Charges / k["Charges a year earlier"] - 1
    t = pd.DataFrame({"all": a, "metered": b}).loc["2023-01":] * 100
    print(t.round(1).to_string())
