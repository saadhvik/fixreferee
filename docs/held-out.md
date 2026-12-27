# Results on the held-out changes, C09 to C12

Scored once on 2026-12-26 with the second freeze. No rule, label or reference was changed afterwards.
Held out, not blind: the builder had already seen the 2026 changes. Counts come from
`results/referee/summary.json`.

19 of the 20 approved requests were sent. Mistral was cut off twice at 32,000 tokens, in C10 and C11
(its earlier cut-off, in C02, was at the old 16,000 limit), so the pause rule stopped its C12 request. The two cut-off
replies are incomplete and are not scored. That leaves 17 fixes.

Version 2 labels:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Groups with a bad fix approved |
|---|---|---|---|---|
| dbt tests | 6 of 6 | 0 of 9 | 0 of 17 | 2 of 2 |
| dbt tests + total test | 6 of 6 | 0 of 9 | 0 of 17 | 2 of 2 |
| dbt tests + genuine test | 6 of 6 | 0 of 9 | 0 of 17 | 2 of 2 |
| FixReferee | 0 of 6 | 0 of 9 | 10 of 17 | 0 of 2 |

Version 1 labels:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Groups with a bad fix approved |
|---|---|---|---|---|
| dbt tests | 8 of 8 | 0 of 9 | 0 of 17 | 2 of 2 |
| dbt tests + total test | 8 of 8 | 0 of 9 | 0 of 17 | 2 of 2 |
| dbt tests + genuine test | 8 of 8 | 0 of 9 | 0 of 17 | 2 of 2 |
| FixReferee | 0 of 8 | 0 of 9 | 10 of 17 | 0 of 2 |

FixReferee made no false approval, but the sample is small. By group, the true false-approval rate could
still be as high as 84%, and the false-rejection rate 71%. It rejected nothing here. Every fix labelled bad
went to a person.

## All six "bad" labels can be challenged

This was found after scoring, so the labels stay as frozen.

- **C10, four fixes.** They are bad only because they lack a `request_source_clean` column. The reference
  adds one that is a plain copy of `request_source`. The prompt said to add a cleaned column "if a source
  column needs" one. All four models kept the source column and said it needed no cleaning. A fair reader
  could call these fixes good.
- **C11, two fixes.** They turn rate code 99 into null on 54,846 trips. The reference keeps 99. TLC's
  dictionary defines 99 as "Null/unknown", and the prompt said to use null when the files do not report a
  value. A fair reader could accept either.

If these labels were changed, there would be no bad fix left in the held-out set, and it would say
nothing about false approvals. dbt approving all six would then not be a mistake.

## Second count, decided after scoring

**This count was decided after the results were known.** On 2026-12-26 the owner chose to publish it
beside the frozen count above, which stays as it was. The six challenged labels become "unknown". No
other label and no verdict changed. Source: `results/referee/summary_after_scoring.json`.

Version 2 labels:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Unknown fixes approved |
|---|---|---|---|---|
| dbt tests | 0 of 0 | 0 of 9 | 0 of 17 | 8 of 8 |
| dbt tests + total test | 0 of 0 | 0 of 9 | 0 of 17 | 8 of 8 |
| dbt tests + genuine test | 0 of 0 | 0 of 9 | 0 of 17 | 8 of 8 |
| FixReferee | 0 of 0 | 0 of 9 | 10 of 17 | 0 of 8 |

Version 1 labels, where two C12 fixes are still bad:

| System | Bad fixes approved | Good fixes rejected | Sent to a person | Unknown fixes approved |
|---|---|---|---|---|
| dbt tests | 2 of 2 | 0 of 9 | 0 of 17 | 6 of 6 |
| dbt tests + total test | 2 of 2 | 0 of 9 | 0 of 17 | 6 of 6 |
| dbt tests + genuine test | 2 of 2 | 0 of 9 | 0 of 17 | 6 of 6 |
| FixReferee | 0 of 2 | 0 of 9 | 10 of 17 | 0 of 6 |

Under version 2 no bad fix is left, so this count says nothing about false approvals, for any system.

## Right verdict, wrong reason

The referee sent the C10 fixes to a person over `still_failing`: 8,596 more trips fail after the change.
It did not notice the missing column. So C10 is not evidence that it catches that problem.
