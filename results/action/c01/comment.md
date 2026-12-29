<!-- fixreferee -->
## FixReferee

❌ **REJECT**: the original files show this query is wrong.

| | Evidence | Count | Check |
|---|---|---:|---|
| ❌ Wrong | Accepts trips whose charges do not add up to the total | 10,627 | `accepts_wrong_total` |
| ❌ Wrong | Genuine vendor 1 coded trips still fail since the new file | 300,375 | `change_not_handled` |
| ❌ Wrong | Genuine vendor 2 coded trips still fail since the new file | 829,051 | `change_not_handled` |
| 🟡 Not proven | More vendor 1 uncoded trips fail since the new file | 8,475 | `still_failing` |
| 🟡 Not proven | More vendor 2 uncoded trips fail since the new file | 25,673 | `still_failing` |

Checked `examples/c01/clean_trips.sql` against 3 original TLC files. The new one is `yellow_tripdata_2022-12.parquet`.
The referee saw 9,719,032 of 9,719,032 trips.

Only that query was checked, not other files in this pull request. The referee comes from the main branch, so this pull request cannot change it. It never merges anything. A person decides.

<sub>Referee `a79a15dfacd4`, row check `c7b0d317f51b`, column check `d83dcb7b5055`</sub>
