# All the limits

The README lists the three that matter most. This is the full list. Measured numbers are filled in from
`results/` by `python -m fixreferee.readme`.

- **The main chart is not a fair test.** Those fixes were used to build the referee. Only {bad_groups} independent groups of changes had a bad fix, so its true false-approval rate by group could still be as high as {groups_upper}.
- **The held-out test doesn't settle it.** On {held_fixes} later fixes it approved {held_false_approvals} bad ones (dbt: {held_dbt}), rejected {held_false_rejections} good ones and sent {held_human} to a person. All {challenged} "bad" labels can be challenged. The second count, decided after scoring, leaves {after_bad} bad fixes. [Both counts](held-out.md).
- **It relies on people.** It sent {built_on_human} fixes ({built_on_human_share}) to a person on the changes it was built on.
- **One extra dbt test also catches the GPT fix.** It approves {total_test_misses} bad fixes in the chart.
- **GPT's fix didn't break those trips.** The old query already marked them invalid. The fix claimed to accept them and didn't.
- **The labels and the referee share a rule,** that a trip whose total adds up is genuine. Against the older labels, set before that rule, it approved {v1_false_approvals} bad fixes and rejected {v1_false_rejections} good ones.
- **The builder is also a contestant.** Claude Opus 5.6 drafted the reference fixes and the referee, and is one of the six models tested. I approved the references.
- **It can reject a good fix.** One known case is described under "Known weakness" in [referee.md](referee.md).
- **It only knows NYC taxi files.** The idea carries over to any table that reports its own total. The rules would need rewriting for it.

## A bypass I found, and the fix

**A bad fix could get itself approved.** The referee pairs each trip with its original by the filename and row number in
the fix's own output, so it trusted the thing it was judging. If a fix changed the filenames, the referee found no
trips to compare, so it found nothing wrong and answered APPROVE.

I reproduced it with a real fix for {bypass_change}, altered to set every tax to {bypass_tax}. The referee rejects it. With the
filenames changed as well, the referee alone approved it. The pull request check had this hole from the day it went live.

**The fix is a separate check that runs first.** The referee stays frozen. In the same container, `referee/check_rows.py`
requires every filename and row number to match the original files exactly once. If any doesn't, the verdict is
REJECT and the referee isn't asked. After the referee finishes, an approval counts only if it saw every trip.

- **Attacks tested:** changed, missing and swapped filenames, changed and missing row numbers, and an empty result. All are rejected. So is a careful swap that keeps every name and row in place once, because the trips' original values no longer match.
- **The scored results stand.** I judged all {bypass_scored} scored fixes again with this check in front. In every one the referee saw every trip, and this check changed no verdict.
- **Where it runs:** pull requests, scoring runs and the monthly AWS job. That job runs only my own approved query, so nobody could have used this against it.

## Two more gaps, and one rule for every column

**A fix could return a blank or made-up sum and still be approved.** Starting from a good fix for {bypass_change}, the referee alone
approved it with `fare_parts_clean` blank on every trip, blank only in December, or set to a made-up number on trips with
no payment code. It checked that sum only where there was one, and only on trips with a payment code.

**The fix is one rule, not two patches.** `referee/check_columns.py` runs after the referee, before an approval can count.
In every column the fix produces, each value must be the same as today's or proved by the original files. Anything else
goes to a person, and a blank or wrong value where the files give the answer is a REJECT. A trip's total now proves
a changed charge only if it is the only one changed on that trip and is part of that vendor's total.

**How I tested it.** I damaged good fixes one column at a time: blank, zero, an invalid number and a wrong constant, on all trips,
one month, trips with and without a payment code, and one vendor. That covers all {damage_columns} output columns of a {bypass_change} fix, and the
fee and request-source columns that only yellow taxis have. Of {damage_cases} damaged results, {damage_reject} were rejected,
{damage_human} went to a person and {damage_approved} were approved.

**Two scored verdicts would change.** The frozen results stay as published. This is the new answer beside them:

| Fix | Frozen verdict | With the new rule | Trips with blank minutes |
|---|---|---|---:|
{changed_rows}

Both blank the trip minutes where the drop-off time equals the pickup time. The files give both times, so the rule calls that a
REJECT. A fair reader could disagree, because zero minutes is impossible for a trip that covered a distance. Their version 2 labels are
"unknown", so no count of good or bad fixes changes. I didn't adjust the rule after seeing this. The other {unchanged} are the same.

Security tests use real trips with deliberately damaged fix outputs. They are not in any score.

## Gaps I know are still open

- **The right total, but the wrong charge.** If a fix corrects the wrong charge by the right amount, the total adds up again and it is approved. I tested this on {bypass_change}, by taking the extra dollar off `extra` when it belonged to `mta_tax`. A total shows that the charges fit together, not which one was wrong.
- **Trips with no payment code have no total to check.** A fix can newly accept them if they look like trips that do add up. That is resemblance, not proof.
- **Small problems left behind.** If a new file makes less than one percentage point more of a group's trips fail, the referee doesn't mention it.
- **It trusts today's output.** A value that was already wrong and stays the same isn't flagged.
- **It judges results, not the query.** A fix written to fit only these files can pass. It would have to be judged again on the next file.
- **Tiny changes to original values.** Those are compared to four decimal places.
- **The damage tests change one column at a time.** Damage spread over several columns is tested only for the tricks named on this page.
- **It checks one query.** Other files in the pull request aren't looked at.
