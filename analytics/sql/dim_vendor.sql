-- Table dim_vendor: the companies that send trip records to TLC. Vendor 5 is not in TLC's dictionary.
select * from (values
  (1, 'Creative Mobile Technologies', 'TLC yellow dictionary'),
  (2, 'Curb Mobility', 'TLC yellow dictionary'),
  (5, 'Vendor 5 (not in the dictionary)', cast(null as varchar)),
  (6, 'Myle Technologies', 'TLC yellow dictionary'),
  (7, 'Helix', 'TLC yellow dictionary')
) as v (vendor_id, vendor_name, name_source)
