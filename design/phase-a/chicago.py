# ruff: noqa
"""One 15-minute slot of Chicago taxi trips on each of 11 dates, one request at a time."""

import json, urllib.request, urllib.parse, collections, time

t0 = time.time()
for d in (
    "2024-01-16",
    "2024-03-12",
    "2024-06-11",
    "2024-11-12",
    "2025-03-11",
    "2025-08-12",
    "2025-12-09",
    "2026-03-10",
    "2026-06-09",
    "2026-08-11",
    "2026-11-10",
):
    q = urllib.parse.urlencode(
        {
            "$select": "fare,tips,tolls,extras,trip_total,payment_type,trip_miles",
            "$where": f"trip_start_timestamp='{d}T09:00:00'",
            "$limit": "1000",
        }
    )
    try:
        r = json.load(
            urllib.request.urlopen(
                urllib.request.Request(
                    "https://data.cityofchicago.org/resource/ajtu-isnz.json?" + q,
                    headers={"User-Agent": "python"},
                ),
                timeout=45,
            )
        )
    except Exception as e:
        print(d, type(e).__name__, e)
        break
    f = lambda x: round(float(x or 0) * 100)
    g = collections.Counter(
        f(x.get("trip_total")) - sum(f(x.get(k)) for k in ("fare", "tips", "tolls", "extras"))
        for x in r
    )
    m = min((f(x.get("fare")) for x in r if f(x.get("fare")) > 0), default=0)
    print(
        d,
        len(r),
        "gap cents",
        g.most_common(4),
        "min fare",
        m,
        "extras",
        collections.Counter(f(x.get("extras")) for x in r).most_common(4),
        flush=True,
    )
    if time.time() - t0 > 100:
        break
    time.sleep(2)
