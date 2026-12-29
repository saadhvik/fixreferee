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
- **The scored results stand.** I judged all {bypass_scored} scored fixes again with the check in front. In every one the referee saw every trip, and no verdict or evidence changed.
- **Where it runs:** pull requests and scoring runs use it now. The monthly AWS job runs only my own approved query, so nobody could use this against it. It gets the check with its next container.
