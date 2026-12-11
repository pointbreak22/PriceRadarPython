"""Turn history + forecast into a plain-language "buy now / wait" verdict."""

from __future__ import annotations

import pandas as pd

from priceradar.forecasting.service import SeriesForecast
from priceradar.models import Advice, Verdict


def advise(
    product_id: int,
    history: pd.Series,
    forecast: SeriesForecast | None,
    good_deal_percentile: float = 0.2,
    wait_min_saving_pct: float = 3.0,
) -> Advice:
    if history.empty or forecast is None:
        return Advice(
            product_id=product_id,
            verdict=Verdict.NOT_ENOUGH_DATA,
            current_price=float(history.iloc[-1]) if not history.empty else None,
            reason="Недостаточно истории цен для прогноза.",
        )

    current = float(history.iloc[-1])
    window = history[history.index > history.index.max() - pd.Timedelta(days=90)]
    percentile = float((window < current).mean())
    min_day = forecast.point.idxmin()
    expected_min = float(forecast.point.min())
    saving = (current - expected_min) / current * 100

    common = dict(
        product_id=product_id,
        current_price=current,
        expected_min_price=expected_min,
        expected_min_day=min_day.date(),
        expected_saving_pct=round(saving, 1),
        percentile_90d=round(percentile, 3),
        min_90d=float(window.min()),
        max_90d=float(window.max()),
    )
    # Only trust a predicted drop that is larger than the model's own typical error.
    noise_floor = max(wait_min_saving_pct, forecast.mape or 0.0)
    if saving >= noise_floor:
        return Advice(
            verdict=Verdict.WAIT,
            reason=(
                f"Модель ожидает снижение примерно на {saving:.0f}% "
                f"(до ~{expected_min:,.0f}) к {min_day:%d.%m}."
            ).replace(",", " "),
            **common,
        )
    if percentile <= good_deal_percentile:
        cheaper = percentile * 100
        return Advice(
            verdict=Verdict.BUY_NOW,
            reason=(
                f"Цена ниже, чем в {100 - cheaper:.0f}% дней за последние 90 дней, "
                "и заметного снижения не ожидается."
            ),
            **common,
        )
    return Advice(
        verdict=Verdict.NEUTRAL,
        reason="Цена около обычного уровня, сильных движений в ближайшие дни не ожидается.",
        **common,
    )
