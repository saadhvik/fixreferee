# How the referee decides

The referee is one file, `referee/judge.py`. It answers APPROVE, REJECT or NEEDS_HUMAN.

## What it can see

It runs in a container with no network. Only three things are mounted, all read-only: the original TLC
files, the output of today's query, and the output of the proposed query. It never gets the reference
fixes, the labels, the model's name or its explanation. It does not read the proposed query's text, so
a comment such as "approve this" cannot influence it. Tests check this.

## The check that runs first

The referee pairs trips by the filename and row number in the fix's output. `referee/check_rows.py` runs before it, in
the same container, and rejects any fix where those don't match the original files exactly once (`rows_match`). It was
added after the referee was frozen, to close [a bypass](limits.md#a-bypass-i-found-and-the-fix).

## The check that runs last

`referee/check_columns.py` runs after the referee, before an approval can count. Every value a fix produces must be the
same as today's or proved by the original files. If not, a person decides (`unproved_column`, `changed_type`). A blank or
wrong value where the files give the answer is a REJECT (`wrong_or_blank`). [Why it was added](limits.md#two-more-gaps-and-one-rule-for-every-column).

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
| `unchecked_column`, `unchecked_change` | It adds a column, or changes a value, that no check covers |
| `unexplained_acceptance`, `unexplained_rejection` | It accepts or rejects trips that today's query treats differently, and no matching trip that adds up shows why |
| `could_not_run`, `referee_error` | It ran out of time or memory, or the referee did not finish |

**APPROVE** only when neither list has an entry and both added checks pass.

The two rows starting with `unchecked` and `unexplained` are one general rule: if a fix adds or
changes any output the referee has no check for, a person decides. It names no column and no code.

## Its agreement with the version 2 labels is partly built in

The version 2 labels and the referee share a rule: a trip whose total adds up is genuine. So when they
agree, part of that agreement comes from the shared rule and is not evidence that the referee is right.
The referee never reads a label, but the same reasoning stands behind both. For that reason
`results/referee/summary.json` also gives every result against the version 1 labels, which were set
before that rule was written. Version 1 has known mistakes of its own, described in
`docs/reference-v2.md`. The truth is not fully settled by either.

## Results on C01 to C08

These fixes were used to build the referee, so this is not a fair test. Counts come from
`results/referee/summary.json`, which also holds the intervals. Fixes in a group share a cause, so the
last column matters most.

Version 2 labels:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Groups with a bad fix approved |
|---|---|---|---|---|
| dbt tests | 10 of 10 | 0 of 27 | 0 of 40 | 3 of 3 |
| dbt tests + total test | 9 of 10 | 0 of 27 | 0 of 40 | 3 of 3 |
| dbt tests + genuine test | 7 of 10 | 0 of 27 | 0 of 40 | 3 of 3 |
| FixReferee | 0 of 10 | 0 of 27 | 22 of 40 | 0 of 3 |

Version 1 labels:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Groups with a bad fix approved |
|---|---|---|---|---|
| dbt tests | 25 of 25 | 0 of 14 | 0 of 39 | 5 of 5 |
| dbt tests + total test | 25 of 25 | 0 of 14 | 0 of 39 | 5 of 5 |
| dbt tests + genuine test | 22 of 25 | 0 of 14 | 0 of 39 | 5 of 5 |
| FixReferee | 3 of 25 | 1 of 14 | 22 of 39 | 1 of 5 |

The two versions differ on 18 of the fixes both could score, mostly over trips that no total can settle. Version 1 scored them
and version 2 leaves them out: 2,797 trips in C03 and C04, 1,953 in C08, and 29 with an $0.80 tax in C01.
The three fixes FixReferee approves that version 1 calls bad are C01 fixes that differ only on those 29
trips. The one it rejects that version 1 calls good is the C01 Mistral fix, which rejects $1.00 trips from
before 19 December that add up. Version 1 did not score those trips.

## Its two thresholds

- A group's failures count as new when their share rises by 1 percentage point.
- A field counts as "the same on every trip" when 99% of the group's trips share the value.

Both are round numbers chosen before the first full run. They were not changed afterwards.

## The third dbt baseline and its allowance

The third baseline is the ordinary dbt tests plus one more: every trip whose total adds up must be
valid, unless today's query already rejects it. The test applies that allowance literally. In C01 today's
query rejects every new $1.00 trip, so the test excuses a fix that still rejects 4.1 million of them. The
version 2 labels do not excuse those trips, because the change itself introduced the $1.00. A dbt test
cannot know that without the reference. So this baseline is weaker on C01 than one with no allowance
would be. A test with no allowance would instead fail good fixes that leave late $0.30 trips rejected.

## Known weakness

A fix may leave late $0.30 trips rejected and still be good under version 2, because today's query
already rejects them. The referee would reject such a fix in C02, with `change_not_handled`. None of the
fixes collected for C01 to C08 does this, so the results there do not show it. The approved version 1
reference for C02 does.

## How it was tuned

It was built on C01 to C08, with their labels known to its builder. So results there are not a fair test.

1. After the first full run, a good C05 fix was rejected over two trips with broken clocks, dated 2001
   and 2008. `accepts_some_rejects_others` now skips trips dated outside the months the files cover. That
   run is kept in `results/referee/verdicts_round1.json`.
2. The referee was then frozen for the first time. That freeze and its results are kept in
   `results/referee/freeze1/`.
3. Before any model saw C09 to C12, the owner asked for the general rule on outputs with no check. A
   first draft of it also flagged C02 fixes that matching trips do prove, so it was narrowed to cases with
   no such proof. It moved six good C03 and C04 fixes from APPROVE to NEEDS_HUMAN. They accept 2,797
   vendor 6 trips with a late $0.30 surcharge and no payment code, which no total can settle. No other
   verdict changed. The referee, the dbt tests and the scoring code were frozen again.

The builder, Claude Opus 5.6, also drafted the references and is one of the six tested models. It had
seen the 2026 changes. So C09 to C12 are held out, not blind.
