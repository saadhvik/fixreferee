from fixreferee.evaluate import interval


def test_exact_intervals_match_published_values() -> None:
    assert interval(0, 3) == [0.0, 0.708]
    assert interval(0, 8) == [0.0, 0.369]
    assert interval(5, 5) == [0.478, 1.0]
    assert interval(2, 10) == [0.025, 0.556]
    assert interval(0, 0) is None
