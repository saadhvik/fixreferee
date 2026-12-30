# Analytics tables

Made by `python -m fixreferee.tables`. Don't edit this page by hand.

Yellow taxis only, 2022-01 to 2026-10, 58 months. Green taxis aren't in any table. Money is US dollars that riders were charged. No real report lost any of it.

The CSV files are in [results/analytics](../results/analytics), and the SQL is in [analytics/sql](../analytics/sql). The SQL runs in DuckDB. On 29 December 2026 I also ran it in Athena on all 58 months. All 11,732 values in the 7 tables made by SQL matched these files. It cost about $0.15, failed attempts included. `fact_bridge` ran in three spans of months, because one run would pass Athena's 5 GB limit. The copied data has been removed. [Result](../results/analytics/athena_check.json). **That check ran before one label changed:** step 8 of `fact_bridge` was called “Today's query still leaves these out” and is now “Left out by both queries”. No amount changed. `fact_what_if` was added later and **hasn't been run in Athena**. Every row of it was counted a second time, by running the approved query with those rules cut out on TLC's own files.

## Check your dashboard

Rebuild these ten totals in your dashboard. If they all match, it was loaded and joined correctly.

| | Total | Month | Must equal |
|---|---|---|---|
| 1 | Months | all | 58 months |
| 2 | Trips | all | 205,804,139 trips |
| 3 | Total charges | all | $5,563,971,171.56 |
| 4 | Refunds | all | 2,408,603 trips |
| 5 | Total charges | 2023-01 | $82,865,192.22 |
| 6 | Exposed to the $1.00 improvement surcharge | 2023-01 | $82,710,201.87 |
| 7 | Total charges | 2026-10 | $139,525,934.07 |
| 8 | Exposed to the $0.75 congestion-zone fee | 2026-10 | $106,753,839.31 |
| 9 | Correct charges, settled trips | 2023-01 | $82,827,497.52 |
| 10 | Missing charges, newest rule missed | 2025-02 | $41,850,608.53 |

## The 38 months without an approved answer

Only 20 months have one. A chart of reported and correct charges must mark these as missing:

2022-01, 2022-02, 2022-03, 2022-04, 2022-05, 2022-06, 2022-07, 2022-08, 2022-09, 2022-10, 2023-06, 2023-07, 2023-08, 2023-09, 2023-10, 2023-11, 2023-12, 2024-01, 2024-02, 2024-03, 2024-04, 2024-05, 2024-06, 2024-07, 2024-08, 2024-09, 2025-03, 2025-04, 2025-05, 2025-06, 2025-07, 2025-08, 2025-09, 2025-10, 2025-11, 2025-12, 2026-01, 2026-10.

## dim_month

One month of yellow taxi data. 58 rows. [CSV](../results/analytics/dim_month.csv) · [SQL](../analytics/sql/dim_month.sql)

- **Key:** month
- **Months:** 58, from 2022-01 to 2026-10
- **Left out:** Nothing

| Column | Meaning |
|---|---|
| `month` | The month of TLC's file, such as 2026-10. A few trips in a file start just outside its month |
| `month_start` | First day of the month. Use this for time charts |
| `year` | Year |
| `quarter` | Quarter, 1 to 4 |
| `month_number` | Month, 1 to 12 |
| `days_in_month` | Days in the month. Longer months have more trips |
| `has_approved_answer` | true if a settled answer exists. Mark the others as missing, never as zero |
| `newest_rule_id` | The last of the five rules to start in or before this month. Empty before December 2022 |

## dim_rule

One rule or code the query must know. 5 rows. [CSV](../results/analytics/dim_rule.csv) · [SQL](../analytics/sql/2_dim_rule.sql)

- **Key:** rule_id
- **Left out:** The December 2022 rush-hour surcharge, vendor 7's arrival and changes to file format. None is one of the five

| Column | Meaning |
|---|---|
| `rule_order` | Order to show the rules in, on every page |
| `rule_id` | Short name used to join tables |
| `rule_name` | Name to show people |
| `kind` | charge, or code for HV0005, which has no amount |
| `start_date` | When it started |
| `replaced_on` | When a newer amount replaced it |
| `start_date_is` | How the start date is known: official, worked out from an official document, or only first seen in the files |
| `old_amount` | US dollars before. Empty if there was no charge before |
| `new_amount` | US dollars after |
| `official_source` | The document the project used |
| `note` | Anything a reader should know |

## dim_vendor

One company that sends trip records. 5 rows. [CSV](../results/analytics/dim_vendor.csv) · [SQL](../analytics/sql/dim_vendor.sql)

- **Key:** vendor_id
- **Left out:** Nothing

| Column | Meaning |
|---|---|
| `vendor_id` | TLC's number for the company |
| `vendor_name` | Company name |
| `name_source` | Where the name is from. Empty means TLC doesn't list the vendor |

## fact_month_vendor

One month and vendor. 201 rows. [CSV](../results/analytics/fact_month_vendor.csv) · [SQL](../analytics/sql/fact_month_vendor.sql)

- **Key:** month, vendor_id
- **Months:** 58, from 2022-01 to 2026-10
- **Left out:** Nothing. Trips set aside as unusable are counted in trips and total_charges

| Column | Meaning |
|---|---|
| `month` | Joins to dim_month |
| `vendor_id` | Joins to dim_vendor |
| `trips` | Every trip in the file: valid, invalid and set aside |
| `valid_trips` | Trips today's query accepts |
| `invalid_trips` | Trips today's query marks invalid |
| `set_aside_trips` | Trips that start more than a day outside their file's month |
| `refund_trips` | Trips with a negative total |
| `no_payment_code_trips` | Trips with no payment code. Their charges can't be checked |
| `total_charges` | Sum of total_amount, less refunds. Leaves out cash tips |
| `valid_charges` | The same, for valid trips only |
| `refund_charges` | Sum of the negative totals. Already inside total_charges |
| `no_payment_code_charges` | total_charges for trips with no payment code |
| `fare` | Metered fares |
| `extra` | Rush-hour and overnight extras. Vendor 1 also puts other fees here, so never add the fee columns together |
| `mta_tax` | MTA tax |
| `card_tips` | Card tips. Cash tips aren't recorded |
| `tolls` | Tolls |
| `improvement_surcharge` | Improvement surcharge |
| `state_congestion_surcharge` | New York State congestion surcharge. Not the $0.75 fee |
| `airport_fee` | Airport pickup fee. Vendor 7 puts other charges in this column too |
| `congestion_zone_fee` | The $0.75 congestion-zone fee. Empty before 2025, when the column didn't exist |

## fact_exposure

One month and rule. 290 rows. [CSV](../results/analytics/fact_exposure.csv) · [SQL](../analytics/sql/fact_exposure.sql)

- **Key:** month, rule_id
- **Months:** 58, from 2022-01 to 2026-10
- **Left out:** Nothing. Invalid, set-aside and undecided trips are included

| Column | Meaning |
|---|---|
| `month` | Joins to dim_month |
| `rule_id` | Joins to dim_rule |
| `rule_status` | full month, started this month, replaced this month, before it started, after it was replaced, or not recorded |
| `exposed_trips` | Trips that use the rule. Refunds count as trips |
| `exposed_charges` | The whole charge of those trips, less refunds. It doesn't mean lost, wrong or missing. A trip can use several rules, so never add rules together |
| `month_trips` | Every trip in the month. Repeats for each rule, so never sum it |
| `month_charges` | Every charge in the month. Repeats for each rule, so never sum it |
| `share_of_month` | exposed_charges divided by month_charges |

## fact_reported_vs_correct

One month and version of the query. 59 rows. [CSV](../results/analytics/fact_reported_vs_correct.csv) · [SQL](../analytics/sql/fact_reported_vs_correct.sql)

- **Key:** month, scenario
- **Months:** 20, from 2022-11 to 2026-09
- **Left out:** Months without an approved answer. dim_month lists them

| Column | Meaning |
|---|---|
| `month` | Joins to dim_month |
| `scenario` | never updated: the 2022 query. newest rule missed: today's query without the month's newest rule. up to date: today's query |
| `missed_rule_id` | The rule missed. Only for newest rule missed |
| `trips_in_file` | Every trip in the file |
| `charges_in_file` | Every charge in the file. Equals correct_charges + not_valid_charges + undecided_charges |
| `undecided_trips` | Trips the files can't settle. Left out of reported, correct and missing |
| `undecided_charges` | Their charges, less refunds, so this can be negative |
| `not_valid_trips` | Trips the approved answer rejects |
| `not_valid_charges` | Their charges |
| `correct_trips` | Trips the approved answer accepts |
| `correct_charges` | Their charges: the correct figure |
| `reported_trips` | Settled trips this version of the query accepts |
| `reported_charges` | Their charges: the figure a report would show. No real report did |
| `missing_trips` | Correct trips this version leaves out |
| `missing_charges` | Their charges: the gap |
| `wrongly_counted_trips` | Trips this version accepts and the answer rejects. None in these months |
| `wrongly_counted_charges` | Their charges |

## fact_bridge

One month, version of the query, step and vendor. A step with no trips has no row. 406 rows. [CSV](../results/analytics/fact_bridge.csv) · [SQL](../analytics/sql/fact_bridge.sql)

- **Key:** month, scenario, step_order, vendor_id
- **Months:** 20, from 2022-11 to 2026-09
- **Left out:** Undecided trips, and months without an approved answer

| Column | Meaning |
|---|---|
| `month` | Joins to dim_month |
| `scenario` | never updated or newest rule missed |
| `vendor_id` | Joins to dim_vendor |
| `step_order` | Order of the steps, 0 to 10 |
| `step_name` | Name to show people. Left out by both queries means neither this version nor today's query counts the trip. It isn't the total today's query leaves out: fact_what_if has that, with rules_off = none |
| `kind` | start, step or end. The start plus every step equals the end, so never sum all three |
| `rule_id` | Joins to dim_rule. Empty for steps that aren't one of the five rules |
| `trips` | Trips in the step. Each trip is in one step at most: the last rule it needed |
| `charges` | Their charges |

## fact_what_if

One month and combination of rules switched off in today's query. 197 rows. [CSV](../results/analytics/fact_what_if.csv) · [SQL](../analytics/sql/fact_what_if.sql)

- **Key:** month, rules_off
- **Months:** 20, from 2022-11 to 2026-09
- **Left out:** Undecided trips, months without an approved answer, and combinations with a rule that hadn't started by that month

| Column | Meaning |
|---|---|
| `month` | Joins to dim_month |
| `rules_off` | The rules switched off, as dim_rule ids with commas, or none. All off isn't the 2022 query, which also lacks other changes |
| `surcharge_100_off` | true if today's query doesn't know this rule. false if it does, or if the rule hadn't started |
| `airport_175_off` | The same, for this rule |
| `congestion_075_off` | The same, for this rule |
| `airport_200_off` | The same, for this rule |
| `source_hv0005_off` | The same, for this rule |
| `correct_trips` | Settled trips the approved answer accepts |
| `correct_charges` | Their charges: the correct figure. The same in every row of a month |
| `reported_trips` | Settled trips this version of the query accepts |
| `reported_charges` | Their charges: the figure a report would show. No real report did |
| `missing_trips` | Correct trips this version leaves out |
| `missing_charges` | Their charges. Counted for this combination, so never add rows together |
| `wrongly_counted_trips` | Trips this version accepts and the answer rejects. None in these months |
| `wrongly_counted_charges` | Their charges |

## check_totals

One total. 10 rows. [CSV](../results/analytics/check_totals.csv)

- **Key:** check_no
- **Left out:** Nothing

| Column | Meaning |
|---|---|
| `check_no` | 1 to 10 |
| `total` | What to show in the dashboard |
| `month` | The month to filter to, or all |
| `unit` | trips, months or US dollars |
| `from_the_tables` | The answer from these tables. Your dashboard must match it |
| `from_the_tlc_files` | The answer counted separately from TLC's own files |
| `difference` | Always 0, or the tables aren't written |
