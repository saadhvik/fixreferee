"""Runs in the container after the frozen referee, before an approval can count.

One rule for every column a fix produces that is not an original column. On every trip its value is
either the same as today's, or proved by the original files, or a person must look at it. A blank or
a wrong number where the files give the answer is a REJECT.

What counts as proof:
- the sum of the charges: the fix's own charges, added up
- trip minutes: the original pickup and dropoff times
- a charge: the trip's total, but only if the charge is part of that vendor's total and is the only
  charge changed on the trip, because one total cannot prove two changes
- a blank: the referee's own proof that the vendor never really reports that field
- a column today's output does not have: the original value, copied
Whether a trip is valid is judged by the referee. Here it only has to be true or false.
"""

from __future__ import annotations

from typing import Any

KEYS = {"filename", "file_row_number"}
SUM, MINUTES, VALID = "fare_parts_clean", "trip_minutes_clean", "is_valid"
SAME = 0.000001  # Adding in another order moves a sum by less than this.


def differs(a: str, b: str, kind: str) -> str:
    if kind in ("DOUBLE", "FLOAT") or kind.startswith("DECIMAL"):
        return f"({a} is distinct from {b} and coalesce(not abs({a} - {b}) < {SAME}, true))"
    return f"({a} is distinct from {b})"


def check(case: Any, module: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Findings that reject, and findings for a person. `case` is the referee after it decided."""
    made = sorted(case.f.keys() - set(case.source) - KEYS)
    retyped = [c for c in made if c in case.g and case.f[c] != case.g[c]]
    human = []
    if retyped:
        human.append({"check": "changed_type", "trips": len(retyped),
                      "why": "Changes the type of: " + ", ".join(retyped)})  # fmt: skip
    pickup = next(c for c in case.source if c.endswith("pickup_datetime"))
    dropoff = next(c for c in case.source if c.endswith("dropoff_datetime"))

    new, same_as_file, wrong, unproved = {}, {}, {}, {}
    for i, c in enumerate(made):
        a = f"a{i}"
        new[c] = differs(a, f"b{i}", case.f[c]) if c in case.g else f"({a} is not null)"
        source = c.removesuffix("_clean")
        copied = c != source and source in case.f and c not in case.g
        same_as_file[c] = f"not {differs(a, source, case.f[c])}" if copied else "false"
        if copied:
            new[c] = "true"
    charges = [c for c in made if c.removesuffix("_clean") in case.now]
    moved = " + ".join(f"({new[c]} and not ({same_as_file[c]}))::int" for c in charges) or "0"
    for i, c in enumerate(made):
        a, source = f"a{i}", c.removesuffix("_clean")
        proof = same_as_file[c]
        if c == SUM:
            wrong[c] = f"own is not null and {differs(f'coalesce({a}, 1e300)', 'own', 'DOUBLE')}"
            wrong[c] += f" and (coded or {a} is not null)"
            proof = f"(coded and not {differs(a, 'own', 'DOUBLE')})"
        elif c == MINUTES:
            gone = case.not_reported("g_minutes", "trip_distance > 0")
            took = f"(date_diff('second', {pickup}, {dropoff}) / 60.0)"
            wrong[c] = f"{a} is null and {took} is not null and not coalesce({gone}, false)"
            proof = f"(not {differs(a, took, 'DOUBLE')} or ({a} is null and {gone}))"
        elif c == VALID:
            wrong[c], proof = f"{a} is null", f"{a} is not null"
        elif c in charges:
            counted = "vendorid <> 1" if source in module.FEES else "true"
            proof += f" or ({a} is not null and coded and adds and {counted} and moved = 1)"
            if source in case.edited:
                gone = case.not_reported(source, "coded and not genuine")
                proof += f" or ({a} is null and {gone})"
        unproved[c] = f"{new[c]} and not coalesce({proof}, false)"
        if c in wrong:
            wrong[c] = f"{new[c]} and coalesce({wrong[c]}, false)"
            unproved[c] += f" and not ({wrong[c]})"

    counts = [f"count(*) filter (where {x})" for x in [*wrong.values(), *unproved.values()]]
    found = [0] * len(counts)
    mine = ", ".join(f"{c} as a{i}" for i, c in enumerate(made))
    today = ", ".join(f"{c} as b{i}" for i, c in enumerate(made) if c in case.g)
    own = module.total(case.now)
    for f in case.files:
        row = case.one(f"""
            select {", ".join(counts)} from (
              select *, {moved} as moved from (
                select *, {module.CODED} as coded, {own} as own,
                  coalesce(abs(total_amount - {own}) < 0.005, false) as adds,
                  file_row_number as n, {mine}
                from read_parquet('{case.fix}') where filename = '{f}') a
              join (select file_row_number as n, {today}
                from read_parquet('{case.given}') where filename = '{f}') b using (n))""")
        found = [x + int(y) for x, y in zip(found, row, strict=True)]
    totals = dict(zip([*(("wrong", c) for c in wrong), *(("open", c) for c in unproved)],
                      found, strict=True))  # fmt: skip
    reject = [{"check": "wrong_or_blank", "trips": n,
               "why": f"{c} is blank or wrong where the files give the answer"}
              for (kind, c), n in totals.items() if kind == "wrong" and n]  # fmt: skip
    human += [{"check": "unproved_column", "trips": n,
               "why": f"{c} differs from today and nothing in the files proves it"}
              for (kind, c), n in totals.items() if kind == "open" and n]  # fmt: skip
    return reject, human
