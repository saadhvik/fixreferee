-- Table dim_rule: one row for each rule or code the query must know. Written by hand from
-- results/phase0/real_changes.json and the official documents it names.
select * from (values
  (1, 'surcharge_100', '$1.00 improvement surcharge', 'charge', '2022-12-19', cast(null as varchar),
    'official date', 0.30, 1.00, 'TLC taxi fare page', 'The page gives the $1.00 amount. The old $0.30 is from the files.'),
  (2, 'airport_175', '$1.75 airport fee', 'charge', '2023-04-05', '2026-03-15',
    'worked out from the official resolutions, and first seen in the files that day', 1.25, 1.75,
    'Port Authority airport access fee resolutions',
    'The fee began on 5 April 2021 and the resolutions raise it two years later. They give no exact date for the rise.'),
  (3, 'congestion_075', '$0.75 congestion-zone fee', 'charge', '2025-01-05', cast(null as varchar),
    'official date', cast(null as double), 0.75, 'TLC trip record data page and dictionary', 'A new column. There was no fee before.'),
  (4, 'airport_200', '$2.00 airport fee', 'charge', '2026-03-15', cast(null as varchar),
    'official date', 1.75, 2.00, 'Port Authority approved fee schedule', 'Vendor 1 switched about four days late.'),
  (5, 'source_hv0005', 'Request source HV0005 (Lyft)', 'code', '2026-08-10', cast(null as varchar),
    'first seen in the files', cast(null as double), cast(null as double), 'TLC yellow dictionary and TLC user guide', 'A code for where the trip was requested, not a charge.')
) as r (rule_order, rule_id, rule_name, kind, start_date, replaced_on, start_date_is,
  old_amount, new_amount, official_source, note)
