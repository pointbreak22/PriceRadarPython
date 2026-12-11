"""Honest offline evaluation: forecast vs what really happened next.

For every demo product and several cut-off dates, the model sees 180 days of
history and forecasts 14 days; the simulator then reveals the real prices.
Compares the chosen model with the seasonal-naive baseline (MAPE, %).

    python eval/backtest.py
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from priceradar.cleaning import daily_series, readings_frame
from priceradar.forecasting import forecast_series
from priceradar.sources import DemoSource

HORIZON = 14
CUTOFFS = [date(2026, 8, 1), date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]


def _series(src: DemoSource, sku: str, days: int, end: date):
    offers = src.history(sku, days, end)
    return daily_series(readings_frame((o.observed_at, o.price, o.in_stock) for o in offers))


def main() -> None:
    src = DemoSource(glitch_rate=0.01)
    model_err, base_err = [], []
    print(f"{'product':<18}{'cutoff':<12}{'model':<20}{'MAPE model':>11}{'MAPE naive':>11}")
    for item in src.catalog():
        for cut in CUTOFFS:
            history = _series(src, item.sku, 180, cut)
            truth = _series(DemoSource(glitch_rate=0), item.sku, HORIZON, cut + timedelta(days=HORIZON))
            fc = forecast_series(history, HORIZON)
            m = float(np.mean(np.abs(fc.point.to_numpy() - truth.to_numpy()) / truth.to_numpy()) * 100)
            naive = np.resize(history.to_numpy()[-7:], HORIZON)
            b = float(np.mean(np.abs(naive - truth.to_numpy()) / truth.to_numpy()) * 100)
            model_err.append(m)
            base_err.append(b)
            print(f"{item.sku:<18}{cut!s:<12}{fc.model:<20}{m:>10.1f}%{b:>10.1f}%")
    m, b = np.mean(model_err), np.mean(base_err)
    print(f"\nMean MAPE: model {m:.1f}% vs seasonal naive {b:.1f}% ({(1 - m / b) * 100:.0f}% better)")


if __name__ == "__main__":
    main()
