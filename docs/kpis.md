# KPI dictionary

Made by `python -m fixreferee.kpis`. Don't edit this page by hand.

**The question:** Which charging rules does our revenue report depend on, and what happens if we miss a change?

Every KPI covers yellow taxis only, in US dollars that riders were charged. The table definitions are in [Analytics tables](analytics.md).

| KPI | Level | Now |
|---|---|---|
| Total charges | headline | $139,525,934.07, 2026-10 |
| Valid charges | supporting | $139,219,077.12, 2026-10. 34.5% of total charges have no payment code |
| Share of charges marked invalid | diagnostic | 0.22%, 2026-10 |
| Gap between reported and correct | headline | $17,157,989.39, 13.8% of correct charges, 2026-09, if the query had missed: Request source HV0005 (Lyft). 2026-10 has no approved answer |
| Exposed share by rule | headline | $1.00 improvement surcharge: 99.9%; $1.75 airport fee: 0.0%; $0.75 congestion-zone fee: 76.5%; $2.00 airport fee: 14.7%; Request source HV0005 (Lyft): 14.1%. All 2026-10 |
| Months since the last rule change | supporting | 2, up to 2026-10. The newest is: Request source HV0005 (Lyft) |
| Data freshness | diagnostic | 2026-10, which ended 59 days before 2026-12-29 |

**Headline** numbers answer the question, and a page shows at most three. **Supporting** numbers explain a headline. **Diagnostic** numbers tell you whether to trust the page.

## Total charges

Everything riders were charged on yellow taxi trips in the month. *Headline.*

- **Now:** $139,525,934.07, 2026-10
- **Formula:** Sum of `total_charges` in `fact_month_vendor`
- **Left out:** Cash tips, which TLC doesn't record. Refunds are subtracted, not left out
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** How big the month is, so how much a query mistake could matter
- **How it can mislead:** It isn't taxi revenue: it includes tips, tolls and taxes. A month is TLC's file, and months have different numbers of days

## Valid charges

The part of total charges on trips that today's query accepts. *Supporting.*

- **Now:** $139,219,077.12, 2026-10. 34.5% of total charges have no payment code
- **Formula:** Sum of `valid_charges` in `fact_month_vendor`
- **Left out:** Trips today's query marks invalid, and trips set aside for starting outside the month
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** Which figure to put in the monthly report
- **How it can mislead:** Valid doesn't mean checked. Trips with no payment code can't be added up, so the query lets them through

## Share of charges marked invalid

How much of the month's charges today's query leaves out. *Diagnostic.*

- **Now:** 0.22%, 2026-10
- **Formula:** (total charges − valid charges) ÷ total charges
- **Left out:** Nothing
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** Whether to look into the month before publishing it
- **How it can mislead:** Low doesn't mean right. A bad change can hide in one vendor, and refunds can cancel other charges out. A jump may be the query's fault, not the data's

## Gap between reported and correct

Charges a report would leave out if its query missed the newest rule, compared with the approved answer. *Headline.*

- **Now:** $17,157,989.39, 13.8% of correct charges, 2026-09, if the query had missed: Request source HV0005 (Lyft). 2026-10 has no approved answer
- **Formula:** Correct charges − reported charges, from `fact_reported_vs_correct`, for one version of the query. As a share: ÷ correct charges
- **Left out:** Undecided trips, and every month without an approved answer
- **Updates:** Only when a person approves an answer for a new month
- **Decision it supports:** Whether checking the query before each fee change is worth the effort
- **How it can mislead:** It's a what-if. No real report left this out and nobody lost money. Always name the version of the query, and never add months or rules together

## Exposed share by rule

The share of a month's charges on trips that use one rule. *Headline.*

- **Now:** $1.00 improvement surcharge: 99.9%; $1.75 airport fee: 0.0%; $0.75 congestion-zone fee: 76.5%; $2.00 airport fee: 14.7%; Request source HV0005 (Lyft): 14.1%. All 2026-10
- **Formula:** `exposed_charges` ÷ `month_charges` in `fact_exposure`, for one month and one rule
- **Left out:** Nothing. Invalid and undecided trips count too
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** Which rules to check first when a change is announced
- **How it can mislead:** Exposed doesn't mean lost, wrong or missing. One trip can use several rules, so the shares don't add up to 100%. The whole charge counts, not just the fee

## Months since the last rule change

Complete months of data since the newest of the five rules started. *Supporting.*

- **Now:** 2, up to 2026-10. The newest is: Request source HV0005 (Lyft)
- **Formula:** Months from the newest `start_date` in `dim_rule` to the newest month in `dim_month`
- **Left out:** Changes that aren't among the five rules, and changes nobody has found yet
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** Whether the query is due for a check
- **How it can mislead:** A long quiet spell isn't safety. The next airport fee rise is already scheduled for 15 March 2027

## Data freshness

The newest month in the tables, and how many days ago it ended. *Diagnostic.*

- **Now:** 2026-10, which ended 59 days before 2026-12-29
- **Formula:** The date you're reading it − the last day of the newest month in `dim_month`
- **Left out:** Nothing
- **Updates:** Once a month at most. TLC's file usually comes about 47 days after the month ends. Someone then has to rebuild the tables: the job in AWS doesn't
- **Decision it supports:** Whether to wait for the next file before deciding
- **How it can mislead:** TLC normally publishes weeks after a month ends, so an old date may be normal. Work it out on the day. A number typed into a page goes stale
