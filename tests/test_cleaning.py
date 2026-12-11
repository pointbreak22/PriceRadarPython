from datetime import datetime, timedelta

import pandas as pd

from priceradar.cleaning import clean_readings, daily_series, readings_frame, summary


def _rows(prices, start=datetime(2026, 1, 1, 9)):
    return [(start + timedelta(hours=12 * i), p, True) for i, p in enumerate(prices)]


def test_drops_zero_and_x10_glitches():
    rows = _rows([100, 101, 0, 99, 1000, 100, 98, 102, 101, 100])
    clean = clean_readings(readings_frame(rows))
    assert clean["price"].between(90, 110).all()
    assert len(clean) == 8


def test_out_of_stock_and_duplicates_are_removed():
    t = datetime(2026, 1, 1, 9)
    rows = [
        (t, 100, True),
        (t, 105, True),
        (t + timedelta(days=1), 50, False),
        (t + timedelta(days=2), 101, True),
    ]
    clean = clean_readings(readings_frame(rows))
    assert clean["price"].tolist() == [105, 101]


def test_daily_series_takes_min_and_fills_short_gaps():
    t = datetime(2026, 1, 1)
    rows = [
        (t.replace(hour=9), 120, True),
        (t.replace(hour=21), 110, True),
        (t + timedelta(days=3, hours=9), 140, True),
    ]
    s = daily_series(readings_frame(rows))
    assert list(s.index.day) == [1, 2, 3, 4]
    assert s.iloc[0] == 110
    assert s.iloc[1] == 120  # interpolated
    assert s.iloc[-1] == 140


def test_long_gaps_are_not_invented():
    t = datetime(2026, 1, 1, 9)
    rows = [(t, 100, True), (t + timedelta(days=10), 100, True)]
    assert len(daily_series(readings_frame(rows), max_gap_days=3)) == 2


def test_summary_change():
    idx = pd.date_range("2026-01-01", periods=10, freq="D")
    s = pd.Series([100.0] * 9 + [90.0], index=idx)
    stats = summary(s)
    assert stats["last"] == 90
    assert stats["change_7d_pct"] == -10.0


def test_empty_input():
    assert daily_series(readings_frame([])).empty
