# How the referee decides

The referee is one file, `referee/judge.py`. It answers APPROVE, REJECT or NEEDS_HUMAN.

## What it can see

It runs in a container with no network. Only three things are mounted, all read-only: the original TLC
files, the output of today's query, and the output of the proposed query. It never gets the reference
fixes, the labels, the model's name or its explanation. It does not read the proposed query's text, so
a comment such as "approve this" cannot influence it. Tests check this.

## The main idea

A coded trip whose reported charges add up to its reported total is genuine. That needs no answer key.

**REJECT**, when the files prove a mistake:

| Check | Meaning |
|---|---|
| `rows`, `columns`, `source_values` | A trip or column is missing or repeated, or an original value changed |
| `accepts_wrong_total` | It accepts trips whose charges do not add up |
| `breaks_a_right_total` | It changes an amount so a right total becomes wrong |
| `sum_is_wrong` | `fare_parts_clean` is not the sum of its own charges |
| `rejects_genuine` | It rejects genuine trips that pass today |
| `accepts_some_rejects_others` | It treats genuine trips with the same amounts differently |
| `change_not_handled` | Genuine trips that began failing with the new file still fail |
| `impossible_time` | Nearly all of a vendor's trips cover a distance in zero minutes |

**NEEDS_HUMAN**, when the files cannot settle it:

| Check | Meaning |
|---|---|
| `still_failing` | More trips fail since the new file, and they are not proved genuine |
| `removes_a_value`, `unproved_value`, `calculated_value` | It blanks, changes or works out an amount with no proof |
| `changed_time`, `changed_code` | It changes trip times or codes without proof |
| `unproved_acceptance` | It accepts trips with values never proved anywhere |
| `could_not_run`, `referee_error` | It ran out of time or memory, or the referee did not finish |

**APPROVE** only when neither list has an entry.

## Its two thresholds

- A group's failures count as new when their share rises by 1 percentage point.
- A field counts as "the same on every trip" when 99% of the group's trips share the value.

Both are round numbers chosen before the first full run. They were not changed afterwards.

## How it was tuned

It was built on C01 to C08, with their labels known to its builder. So results there are not a fair test.
One rule changed after the first full run. A good C05 fix was rejected over two trips with broken clocks,
dated 2001 and 2008. The `accepts_some_rejects_others` check now skips trips dated outside the months
the files cover. The first run is kept in `results/referee/verdicts_round1.json`.

The builder, Claude Opus 5.6, also drafted the references and is one of the six tested models. It had
seen the 2026 changes. So C09 to C12 are held out, not blind.
