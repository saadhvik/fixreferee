# All the limits

The README lists the three that matter most. This is the full list. Measured numbers are filled in from
`results/` by `python -m fixreferee.readme`.

- **The main chart is not a fair test.** Those fixes were used to build the referee. Only 3 independent groups of changes had a bad fix, so its true false-approval rate by group could still be as high as 71%.
- **The held-out test doesn't settle it.** On 17 later fixes it approved 0 of 6 bad ones (dbt: 6 of 6), rejected 0 of 9 good ones and sent 10 of 17 to a person. All 6 "bad" labels can be challenged. The second count, decided after scoring, leaves 0 bad fixes. [Both counts](held-out.md).
- **It relies on people.** It sent 22 of 40 fixes (55%) to a person on the changes it was built on.
- **One extra dbt test also catches the GPT fix.** It approves 9 of 10 bad fixes in the chart.
- **GPT's fix didn't break those trips.** The old query already marked them invalid. The fix claimed to accept them and didn't.
- **The labels and the referee share a rule,** that a trip whose total adds up is genuine. Against the older labels, set before that rule, it approved 3 of 25 bad fixes and rejected 1 of 14 good ones.
- **The builder is also a contestant.** Claude Opus 5.6 drafted the reference fixes and the referee, and is one of the six models tested. I approved the references.
- **It can reject a good fix.** One known case is described under "Known weakness" in [referee.md](referee.md).
- **It only knows NYC taxi files.** The idea carries over to any table that reports its own total. The rules would need rewriting for it.

## A bypass I found, and the fix

**A bad fix could get itself approved.** The referee pairs each trip with its original by the filename and row number in
the fix's own output, so it trusted the thing it was judging. If a fix changed the filenames, the referee found no
trips to compare, so it found nothing wrong and answered APPROVE.

I reproduced it with a real fix for C02, altered to set every tax to $999. The referee rejects it. With the
filenames changed as well, the referee alone approved it. The pull request check had this hole from the day it went live.

**The fix is a separate check that runs first.** The referee stays frozen. In the same container, `referee/check_rows.py`
requires every filename and row number to match the original files exactly once. If any doesn't, the verdict is
REJECT and the referee isn't asked. After the referee finishes, an approval counts only if it saw every trip.

- **Attacks tested:** changed, missing and swapped filenames, changed and missing row numbers, and an empty result. All are rejected. So is a careful swap that keeps every name and row in place once, because the trips' original values no longer match.
- **The scored results stand.** I judged all 57 scored fixes again with the check in front. In every one the referee saw every trip, and no verdict or evidence changed.
- **Where it runs:** pull requests and scoring runs use it now. The monthly AWS job runs only my own approved query, so nobody could use this against it. It gets the check with its next container.
