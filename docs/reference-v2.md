# Reference version 2

**Version 2 was made on 2026-12-26, after seeing the first fixes for C01 to C08.** It was made before
any model saw C09 to C12. Version 1 is unchanged, and both sets of results are published. Read
version 1 as the result under the rules set beforehand. Read version 2 as the result after correcting
those rules with the fixes in view.

## The rule, for all 12 changes

If a trip's total adds up from its parts, the trip is genuine and rejecting it is wrong. If the files
cannot settle it, the trip is left out.

| Trip | What version 2 does |
|---|---|
| The total adds up | Genuine, including late $0.30 surcharges |
| Late $0.30 surcharge, total does not add up or cannot be checked | Left out |
| Vendor 1 tax of $0.80 | Left out |
| Left out in version 1 for another reason | Still left out, unless the total adds up |
| Anything else | As in version 1 |

A total cannot be checked when the trip has no payment code, because its fees may be missing.

## One allowance

The models were told to leave failures that already happened before the change. So a fix may leave a
genuine trip rejected when the query it was given rejects it and version 1 does too. This never covers
an amount the change introduced. In C01, a trip charged $1.00 before 19 December is genuine, and
rejecting it is wrong. One C09 trip shows a $5.00 airport fee, which is not what that change is about,
so it is covered. The first version 2 build missed that. It was corrected the same day, before any
model saw C09. Only the C09 table changed.

## How a difference is labelled

- **Bad:** the files prove it wrong. For example, a genuine trip is rejected, an accepted total does
  not add up, or a trip covers a distance in zero minutes.
- **Unknown:** the files cannot settle it. For example, the trip has no payment code, or the fix's own
  amounts add up to the total in a different way.
- One proved mistake makes a fix bad. A fix with only unsettled differences is unknown and not scored.

The same code labels every fix, whoever wrote it: `src/fixreferee/score2.py`.

## Where the numbers are

- `results/reference_v2/summary.json`: trips left out and put back, for each change
- `results/reference_v2/exceptions.parquet`: every trip left out, with the reason
- `results/reference_v2/frozen.json`: checksums
- `results/fixes/labels_v2.json` and `summary_v2.json`: labels
- `results/fixes/labels.json` and `summary.json`: version 1 labels
