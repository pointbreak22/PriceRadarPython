"""Pick the better model by backtest and attach prediction intervals."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from priceradar.forecasting.models import GradientBoostingForecaster, SeasonalNaive, backtest


@dataclass
class SeriesForecast:
    model: str
    point: pd.Series
    low: pd.Series
    high: pd.Series
    mae: float | None
    baseline_mae: float | None
    mape: float | None = None


def forecast_series(prices: pd.Series, horizon: int, coverage: float = 0.8) -> SeriesForecast:
    """Forecast `horizon` days ahead.

    Both models are backtested; the ML model is used only if it beats the
    seasonal-naive baseline. Interval width per step comes from the empirical
    quantile of past relative errors (a simple split-conformal approach).
    """
    ml_bt = backtest(GradientBoostingForecaster, prices, horizon)
    base_bt = backtest(SeasonalNaive, prices, horizon)

    use_ml = ml_bt is not None and (base_bt is None or ml_bt.mae <= base_bt.mae)
    model = GradientBoostingForecaster() if use_ml else SeasonalNaive()
    chosen_bt = ml_bt if use_ml else base_bt
    point = model.fit(prices).predict(horizon)

    if chosen_bt is not None:
        q = np.nanquantile(chosen_bt.rel_errors, coverage, axis=0)
        q = np.where(np.isnan(q), np.nanmax(q) if np.any(~np.isnan(q)) else 0.05, q)
        # errors grow with the horizon; keep the band monotonic
        q = np.maximum.accumulate(q)
    else:
        q = 0.03 * np.sqrt(np.arange(1, horizon + 1))
    low = point * (1 - q)
    high = point * (1 + q)
    return SeriesForecast(
        model=model.name,
        point=point.round(0),
        low=low.round(0),
        high=high.round(0),
        mae=ml_bt.mae if use_ml and ml_bt else (base_bt.mae if base_bt else None),
        baseline_mae=base_bt.mae if base_bt else None,
        mape=chosen_bt.mape if chosen_bt else None,
    )
