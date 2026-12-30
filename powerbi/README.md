# FixReferee: the Power BI report

What 205.8 million New York yellow taxi trips say about one question: **what does a report lose when its query misses a rule change, and how fast could anyone have noticed?**

## The answer

- Six real changes happened between December 2022 and August 2026: four fee amounts, one new vendor and one new booking code.
- If a query had missed all six, checking once a month would leave $105.9M out of the report before anyone was warned. Checking every day would leave out $5.3M.
- **A daily check needs your own daily data.** TLC publishes its files monthly, typically about two months late. With those files, the monthly figure is the best possible, and the warning comes 10 to 12 weeks after a change (`data/public_file_delay.csv`).
- One check is not enough. An alarm when the query rejects over 3% of a day's charges finds five of the six. The sixth, a new vendor, never passed 3%. Listing each new code and amount every day finds it.
- Is the business growing? The files cannot say yet. All charges look 16.8% higher in October 2026 than a year before, but last year's app-booked trips were recorded too low. Metered trips were 5.8% lower, but they miss anyone who moved to an app.

These amounts are what would have been missing from a report. They are not lost money, and no real report is known to have missed them.

## Open it

1. Install Power BI Desktop (free, Windows).
2. Open `FixReferee.pbip`.
3. Transform data > Edit parameters > set `ProjectFolder` to your copy of this repository, ending in `\`.
4. Refresh.

## What is here

| Path | What it is |
|---|---|
| `FixReferee.Report`, `FixReferee.SemanticModel` | The report pages and the data model, as text files |
| `data` | The small tables behind the daily, forecast and comparison pages |
| `analysis` | The four scripts that make them from the trip files |

The other tables come from `results/analytics`. To rebuild `data`, run the four scripts in order from the project folder. They need the cleaned trip files and `duckdb`, `pandas`, `scipy` and `statsmodels`. They take about six minutes.

## How it was checked

- Trips, charges and rule exposure in the new tables match `results/analytics` exactly.
- The 3% alarm level was chosen after seeing the changes. Choosing it only from the other changes each time gives 3.2% to 4.9% and finds the same five (`data/holdout_test.csv`).
- Five forecast methods were tested on 165 forecasts of months they had not seen. The best was 3.5% off on average (`data/fact_forecast_test.csv`).

## Limits

- Lyft bookings brought in $19.7M in October 2026. That does not prove they are extra trips. The files only name the app from June 2026 (`data/app_trips_by_sender.csv`).
- Six changes is a small test.
- App-booked trips (payment code 0, which TLC calls Flex Fare) have no itemised total, so they cannot be checked one by one. They were 34.5% of charges in October 2026.
- The daily tests assume that trips today's query accepts are right.
- "Correct" is an approved answer for 20 of the 58 months, using one rule: a trip's charges must add up to its total. TLC does not publish one.

Source: NYC Taxi and Limousine Commission trip records, January 2022 to October 2026.
