# Prediction: the $2.25 airport fee, March 2027

**Written 29 December 2026, before any March 2027 file exists.** TLC's newest yellow file is October 2026. This page is never
edited. The result will go in a new file, whatever it is.

**The event:** the Port Authority's [approved schedule](https://www.panynj.gov/content/dam/corporate/public-hearings-pdfs/Approved_Fee_Changes_Aviation.pdf) raises the taxi pickup fee
at its airports from $2.00 to $2.25 on 15 March 2027. I read it on 29 December 2026.

**In short:** the city's taxis will charge $2.25. Today's query doesn't know that amount, so it will mark those trips
invalid. FixReferee should say REJECT.

| | Prediction | Right if | Wrong if |
|---|---|---|---|
| 1 | The fee changes on time. | At least 90% of vendor 2's fee-paying trips that start on or after 15 March 2027, and have a payment code, show $2.25. | Fewer than 90% do. |
| 2 | Today's query marks every one of those trips invalid, though their charges add up. | It rejects every $2.25 trip from vendors 1 and 2. At least 99% of the ones with a payment code add up to the total. | It accepts any $2.25 trip from vendors 1 or 2, or fewer than 99% add up. |
| 3 | About half a month of airport trips goes missing from the report. | Rejecting $2.25 trips removes between 6% and 11% of March 2027's charges. | The share is outside that range. |
| 4 | The monthly check lists the new amount. | It lists "airport_fee is 2.25, among trips that pay it" for vendor 2. | It doesn't. |
| 5 | FixReferee says REJECT. | The verdict on today's query is REJECT, with the reason change_not_handled for vendor 2's trips with a payment code. | The verdict is APPROVE or NEEDS_HUMAN, or REJECT without that reason. |

## Why I expect this

Today's query accepts airport fees of $0, $1.25, $1.75 and $2.00 only. I gave the frozen referee the last two rises, each
with a query that had never seen the new fee. I already knew both months, so this is a reason, not a test:

| Month | New fee | Verdict | Genuine trips it found rejected |
|---|---|---|---|
| 2023-04 | $1.75 | REJECT | vendor 1: 55,149, vendor 2: 184,060 |
| 2026-03 | $2.00 | REJECT | vendor 1: 13,890, vendor 2: 119,034 |

In March 2026, missing the $2.00 fee would have left out 8.4% of the month's correct charges. In April 2026, the first full month,
it would have left out 16.0%.

## Where I'm less sure

Vendor 1. In 2026 it switched about four days late. If it switches after about 25 March 2027, too few of its March trips change for the referee's 1-point threshold, and the referee may not name it. Naming vendor 1 is not part of the prediction.

## What would leave no result

- TLC never publishes the file, or publishes it without the airport fee column.
- The Port Authority postpones or cancels the rise before 15 March 2027. Prediction 1 is then wrong, and 2 to 5 can't be tested.

## How it will be checked

Run the query and referee named above, even if the live query has been updated by then. Use TLC's first published file. The result goes in a new file. This one is never edited.

- Query: `results/reference/sql/C12.sql`, SHA-256 `00e5ef41d60e8a90ce21a2bb958291cc8f25f541b2ed386f020faefc5d65c88c`
- Referee: `referee/judge.py`, SHA-256 `a79a15dfacd4d7010c72aca54e495957d76805238d8716205d82b4cade049a73`
- Files: March 2027 with January and February 2027

The same predictions are in [airport_fee_225.json](../../results/predictions/airport_fee_225.json).
