"""Turn raw, noisy price readings into a clean daily series with pandas."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

import pandas as pd

# A reading this far from the local median is a parsing glitch, not a real price.
GLITCH_RATIO = 2.5


def readings_frame(rows: Iterable[tuple[datetime, float, bool]]) -> pd.DataFrame:
    df = pd.DataFrame(list(rows), columns=["observed_at", "price", "in_stock"])
    df["observed_at"] = pd.to_datetime(df["observed_at"])
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["in_stock"] = df["in_stock"].astype(bool)
    return df


def clean_readings(df: pd.DataFrame) -> pd.DataFrame:
    """Drop impossible values, duplicates, out-of-stock readings and glitch outliers."""
    if df.empty:
        return df
    out = (
        df.dropna(subset=["observed_at", "price"])
        .query("price > 0 and in_stock")
        .drop_duplicates(subset=["observed_at"], keep="last")
        .sort_values("observed_at")
        .reset_index(drop=True)
    )
    if len(out) >= 3:
        local_median = out["price"].rolling(9, center=True, min_periods=3).median()
        ratio = out["price"] / local_median
        out = out[(ratio < GLITCH_RATIO) & (ratio > 1 / GLITCH_RATIO)].reset_index(drop=True)
    return out


def daily_series(df: pd.DataFrame, max_gap_days: int = 3) -> pd.Series:
    """Best (minimum) price per calendar day; short gaps are filled by time interpolation."""
    clean = clean_readings(df)
    if clean.empty:
        return pd.Series(dtype=float, name="price")
    daily = clean.set_index("observed_at")["price"].astype(float).resample("D").min()
    # Interpolate only gaps of at most `max_gap_days`; longer outages stay missing.
    missing = daily.isna()
    run_id = (missing != missing.shift()).cumsum()
    run_len = missing.groupby(run_id).transform("sum")
    filled = daily.interpolate(method="time", limit_area="inside")
    daily = filled.where(~missing | (run_len <= max_gap_days)).dropna()
    daily.index = pd.DatetimeIndex(daily.index.normalize(), name="day")
    daily.name = "price"
    return daily


def summary(series: pd.Series, days: int = 90) -> dict[str, float | None]:
    if series.empty:
        return {"last": None, "min": None, "max": None, "mean": None, "change_7d_pct": None}
    recent = series[series.index >= series.index.max() - pd.Timedelta(days=days - 1)]
    last = float(series.iloc[-1])
    week_ago = series[series.index <= series.index.max() - pd.Timedelta(days=7)]
    change = (last / float(week_ago.iloc[-1]) - 1) * 100 if not week_ago.empty else None
    return {
        "last": last,
        "min": float(recent.min()),
        "max": float(recent.max()),
        "mean": float(recent.mean()),
        "change_7d_pct": round(change, 2) if change is not None else None,
    }
