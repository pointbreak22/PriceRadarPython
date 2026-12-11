"""Forecasters with a common interface, plus a rolling-origin backtest."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

from priceradar.forecasting.features import FEATURES, make_features


class Forecaster(ABC):
    name: str

    @abstractmethod
    def fit(self, prices: pd.Series) -> Forecaster: ...

    @abstractmethod
    def predict(self, horizon: int) -> pd.Series:
        """Point forecast for the `horizon` days after the last fitted day."""


class SeasonalNaive(Forecaster):
    """Baseline: next week looks exactly like last week."""

    name = "seasonal_naive"

    def fit(self, prices: pd.Series) -> SeasonalNaive:
        self._history = prices.astype(float)
        return self

    def predict(self, horizon: int) -> pd.Series:
        last_week = self._history.iloc[-7:].to_numpy()
        values = np.resize(last_week, horizon)
        index = pd.date_range(self._history.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
        return pd.Series(values, index=index, name="price")


class GradientBoostingForecaster(Forecaster):
    """Recursive multi-step forecast with gradient-boosted trees over lag/calendar features."""

    name = "gradient_boosting"

    def __init__(self, random_state: int = 0) -> None:
        self.model = GradientBoostingRegressor(
            n_estimators=150, max_depth=3, learning_rate=0.06, subsample=0.8, random_state=random_state
        )

    def fit(self, prices: pd.Series) -> GradientBoostingForecaster:
        self._history = prices.astype(float).copy()
        frame = make_features(self._history).dropna()
        if len(frame) < 10:
            raise ValueError("Not enough history to fit the model")
        self.model.fit(frame[FEATURES], frame["target"])
        return self

    def predict(self, horizon: int) -> pd.Series:
        series = self._history.copy()
        for _ in range(horizon):
            next_day = series.index[-1] + pd.Timedelta(days=1)
            # features only look back 28 days, so the tail is enough (and much faster)
            extended = pd.concat([series.iloc[-60:], pd.Series([np.nan], index=[next_day])])
            row = make_features(extended).iloc[[-1]]
            rel = float(self.model.predict(row[FEATURES])[0])
            series.loc[next_day] = rel * float(row["base"].iloc[0])
        out = series.iloc[-horizon:]
        out.name = "price"
        return out


@dataclass
class BacktestResult:
    mae: float
    mape: float
    # relative absolute error by horizon step (1..h), used for prediction intervals
    rel_errors: np.ndarray


def backtest(
    factory: type[Forecaster], prices: pd.Series, horizon: int, folds: int = 4, step: int = 7
) -> BacktestResult | None:
    """Rolling-origin evaluation: refit at several past cut-offs and compare with what happened."""
    abs_err: list[np.ndarray] = []
    rel_err: list[np.ndarray] = []
    for k in range(folds, 0, -1):
        cut = len(prices) - horizon - (k - 1) * step
        if cut < 45:
            continue
        train, test = prices.iloc[:cut], prices.iloc[cut : cut + horizon]
        try:
            pred = factory().fit(train).predict(len(test))
        except ValueError:
            continue
        err = np.abs(pred.to_numpy() - test.to_numpy())
        abs_err.append(err)
        rel_err.append(err / test.to_numpy())
    if not abs_err:
        return None
    rel = np.vstack([np.pad(r, (0, horizon - len(r)), constant_values=np.nan) for r in rel_err])
    return BacktestResult(
        mae=float(np.mean(np.concatenate(abs_err))),
        mape=float(np.mean(np.concatenate(rel_err)) * 100),
        rel_errors=rel,
    )
