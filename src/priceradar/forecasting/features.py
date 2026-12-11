"""Feature engineering for the price forecaster.

The target is the price relative to its 28-day mean, which makes the model
scale-free and robust to slow trends (tree models cannot extrapolate levels).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LONG_WINDOW = 28
DIP_LEVEL = 0.9
FEATURES = [
    "rel_lag1",
    "rel_lag2",
    "rel_lag7",
    "rel_mean7",
    "rel_min14",
    "rel_max14",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "days_since_dip",
]


def make_features(prices: pd.Series) -> pd.DataFrame:
    """Features for predicting the price on each day from strictly earlier days."""
    s = prices.astype(float)
    base = s.shift(1).rolling(LONG_WINDOW, min_periods=7).mean()
    df = pd.DataFrame(index=s.index)
    df["base"] = base
    df["rel_lag1"] = s.shift(1) / base
    df["rel_lag2"] = s.shift(2) / base
    df["rel_lag7"] = s.shift(7) / base
    df["rel_mean7"] = s.shift(1).rolling(7).mean() / base
    df["rel_min14"] = s.shift(1).rolling(14).min() / base
    df["rel_max14"] = s.shift(1).rolling(14).max() / base
    dow = s.index.day_of_week
    df["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    df["dow_cos"] = np.cos(2 * np.pi * dow / 7)
    df["is_weekend"] = (dow >= 5).astype(float)
    # Promo campaigns recur: the time since the last dip below the norm hints at the next one.
    dip = (s / base) < DIP_LEVEL
    last_dip_pos = pd.Series(np.where(dip, np.arange(len(s)), np.nan), index=s.index).ffill()
    since = np.arange(len(s)) - last_dip_pos
    df["days_since_dip"] = since.shift(1).fillna(len(s)).clip(upper=90)
    df["target"] = s / base
    return df
