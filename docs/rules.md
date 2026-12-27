# Project rules

Set by the project owner on 2026-12-26. These override the original build prompt where they differ.

1. **Real data only.** Use original NYC TLC files and official TLC documents. Record the source URL,
   download date and checksum of every file.
2. Never create, simulate, edit or inject data. Cleaned tables must trace back to original files.
3. Test only on changes that really happened. Show the months before and after as proof.
4. Fixes come from giving each real change to several AI models and asking for a genuine fix. Never
   ask for a wrong one. Keep every attempt, with the model name and prompt.
5. The owner approves one reference fix per change, checked against the TLC data dictionary and the
   original files. Labels come from comparing outputs with it. No AI model decides a label.
6. If the right answer cannot be proven, the case is "unknown" and is left out of the scores.
7. Label odd vendor behaviour as a real-world change, a reporting problem or unknown. Keep unknown
   months out of the "normal" baseline.
8. Tune on earlier changes. Test once on later changes not used before.
9. Report the number of real changes and the number of fixes separately.
10. Report false approvals, false rejections and cases sent to a person, with 95% confidence
    intervals. Say so if there are too few cases.
11. If there are too few real changes, add another official public dataset with real schema changes.
    Never fill the gap with made-up cases.

Still in force: the security rules, the $75 budget, and "never invent a result".

Stop only for: reference fix approval, a model run above $5, creating or deleting cloud resources,
or a decision that cannot be undone.

## Added on 2026-12-26, when the reference fixes were approved

12. Every reference table keeps the original column beside the cleaned one. Trips that break a rule
    are listed in `results/reference/exceptions.parquet` and left out of the scores.
13. Changes with the same cause or release count as one group. Intervals use groups.
14. False approvals count only groups with at least one bad fix. False rejections count only groups
    with at least one good fix. A group is one failure if any of its fixes is judged wrongly.
15. The 2026 changes are "held out", not "blind". Freeze the referee, then use TLC months published
    after that date as the blind test.
16. Leave TLC's server alone for now. Later, fetch one file at a time with pauses. Stop at the first
    refusal.
17. Prefer official datasets from different publishers. Show proof of each change. Spend two days at
    most, then publish the real number with its interval.

How a fix is labelled: run it on the same files as the reference and compare every trip that is not
left out. It is good only if it returns every source row once, leaves the source columns alone, and
gives the same cleaned values, `fare_parts_clean` and `is_valid`. Whole numbers stored as decimals
count as equal. A query that fails to run is bad. No AI model takes part.

## Added on 2026-12-26, for collecting the fixes

18. Fixes are sent in stages. First: one try per model on C01 and C03 to C08, at most two requests at
    a time, stopping at $9.00 in total. C09 to C12 first tries were
    approved on 2026-12-26 with a $3.00 limit. Every second try waits for approval.
19. The reply limit is 32,000 tokens for all six models. The C02 test used 16,000. Its two cut-off
    replies stay on record and are not sent again.
20. A cut-off, empty or refused reply is "incomplete", not a bad fix. A model with two incomplete
    replies at 32,000 is paused.
21. A fix that returns an error in the sandbox is reported as "could not run", apart from bad fixes.
    This replaces "a query that fails to run is bad" above.
22. Numbers count as equal when they differ by less than half a cent.

## Found while labelling the first tries, 2026-12-26

- All four completed C02 fixes accept $0.30 surcharges charged after 2022-12-19. The reference does
  not. These trips are left out of the C02 scores, and the counts are in
  `results/fixes/c02_late_surcharge.json`. The frozen reference was not changed.
- The references are not consistent. Late $0.30 trips are left out of the scores in C01 and C02, but
  still scored in C03 to C08. C01 also keeps `mta_tax` at $0.80 on 29 scored trips whose total only
  adds up with $0.50. `results/fixes/label_review.json` shows which labels depend on this.
- The owner approved reference version 2, which fixes both with one rule for all 12 changes. Version 1
  is kept and both results are published. See `docs/reference-v2.md`.
- GPT-6.2 Sol's C01 fix ran out of memory at 3 GB. With 6 GB it runs and is bad: its explanation says it
  accepts the new $1.00, but its query does not. No new request was sent.
