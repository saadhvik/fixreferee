# FixReferee: the Tableau dashboard

**Are New York's yellow taxis growing?** The files can't say yet. All charges were 16.8% higher in October 2026 than a year before, but metered trips were 5.8% lower. Last year's app-booked trips look under-recorded: at Curb, the largest company, their charge per mile went from $3.54 to $10.38 in one month, December 2025.

![The dashboard in Tableau: three headline figures, a line chart where all charges rise and metered trips fall, and three smaller charts](dashboard.png)

## Open it

1. Install [Tableau Desktop Public Edition](https://www.tableau.com/products/public/download) 2026.3 or newer. It is free.
2. Open `Are New York yellow taxis growing.twbx`. The data is inside the file.
3. Press F7 for full screen. Click a month to compare it, or a company to see only its trips.

## What is in it

- One table of 391 rows: month, company, kind of trip, trips, charges and miles. It adds up to the project's published 205,804,139 trips and $5,563,971,171.56.
- Every row also carries the same month a year earlier, so a filter keeps both sides of a comparison in step.
- A date parameter set by clicking the chart, a filter action, and a level of detail expression for each kind of trip's share of its month.
- A change is hidden when the year before had under $100,000 of charges. A company that had just started would otherwise show +30,671%.

## Build it again

```
pip install -r tableau/requirements.txt
python tableau/build.py
```

`data.py` makes the table from `powerbi/data/fact_group.csv` and `results/analytics/dim_vendor.csv`. `build.py` writes the workbook. Set `TABLEAU_SCHEMAS` to check it against [Tableau's published file rules](https://github.com/tableau/tableau-document-schemas).

Passing those rules wasn't enough: Tableau 2026.3 turned down the first version of this file. The figures, clicks and pop-ups were then checked in Tableau itself.

## Limits

- App-booked means payment code 0. Those trips have no itemised total, so they can't be checked one by one.
- Lyft first appears in August 2026. Its charges don't prove extra trips.
- From December 2026, Curb's app trips can be compared with a year earlier.

Source: NYC Taxi and Limousine Commission trip records, January 2022 to October 2026.
