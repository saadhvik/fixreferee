"""Planning facts from saved files: what the repair test could cost, and when TLC's files arrive."""

import json
from collections import defaultdict
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text("utf-8"))


labels = {
    f"{x['change']}_{x['model'].replace('/', '_')}_{x['try']}": x["label"]
    for x in load("results/fixes/labels_v2.json")
}
cost: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
for key, x in load("results/referee/verdicts.json").items():
    if x["verdict"] == "APPROVE":
        continue
    change, rest = key.split("_", 1)
    usd = float(load(f"results/fixes/attempts/{change}/{rest}.json")["cost_usd"])
    for group in ("not approved", f"not approved, {labels[key]}", x["verdict"]):
        cost[group][0] += 1
        cost[group][1] += usd

# Three kinds of feedback, two retries each, at what each model's own first try cost.
repair = {
    k: {"first_tries": n, "retries": n * 6, "usd_at_first_try_price": round(usd * 6, 2)}
    for k, (n, usd) in cost.items()
}


def rows(x):
    if isinstance(x, dict):
        if str(x.get("file", "")).startswith("yellow_tripdata"):
            yield x
        for v in x.values():
            yield from rows(v)
    elif isinstance(x, list):
        for v in x:
            yield from rows(v)


late = {}
for x in rows(load("results/phase0/source_manifest.json")):
    y, m = int(x["file"][-15:-11]), int(x["file"][-10:-8])
    if y < 2024:
        continue
    end = date(y + (m == 12), m % 12 + 1, 1)
    check = date(end.year + (end.month == 12), end.month % 12 + 1, 15)
    late[f"{y}-{m:02}"] = parsedate_to_datetime(x["last_modified"]).date() > check
out = {
    "repair": repair,
    "arrival": {"yellow_files_since_2024": len(late), "dated_after_the_check": sum(late.values())},
}
text = json.dumps(out, indent=1)
Path("design/phase-a/facts.json").write_text(text + "\n", "utf-8", newline="\n")
print(text)
