# Where to get more real changes

Checked on 2026-12-26. Nothing here is in the project yet.

**Older TLC files (2009 to 2021, plus for-hire vehicles).** Best first choice: same agency, same
documents. TLC's server began refusing our requests on 2026-12-26 after a fast scan of 607 files.
Wait, then fetch slowly, one file at a time. Do not work around the block.

**Official bike-share trip files.** Four systems publish monthly files: Citi Bike (New York), Capital
Bikeshare (Washington), Bluebikes (Boston) and Divvy (Chicago).

- Proof of a real change: the Citi Bike Jersey City file for 2021-01 has 15 columns, including
  `tripduration` and `birth year`. The 2021-02 file has 13, including `ride_id` and `member_casual`.
- Citi Bike's licence allows analysis but not republishing the data as a stand-alone dataset. The
  other three licences have not been checked.
- One company may run several of these systems. The same change in several cities may then be one
  change, not four.
