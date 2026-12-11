"""Alert rules: decide whether a fresh price reading deserves a notification."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from priceradar.models import Advice, Verdict

COOLDOWN = timedelta(hours=12)


def should_fire(
    kind: str,
    threshold: float | None,
    history: pd.Series,
    advice: Advice | None,
    last_fired_at: datetime | None,
    now: datetime,
) -> str | None:
    """Return the alert text, or None if the rule is quiet."""
    if history.empty:
        return None
    if last_fired_at is not None and now - last_fired_at < COOLDOWN:
        return None
    price = float(history.iloc[-1])

    if kind == "target_price":
        if threshold is not None and price <= threshold:
            return f"Цена {price:,.0f} опустилась до целевой ({threshold:,.0f}).".replace(",", " ")
        return None

    if kind == "drop_pct":
        pct = threshold if threshold is not None else 10.0
        week = history[history.index >= history.index.max() - pd.Timedelta(days=7)]
        peak = float(week.max())
        drop = (peak - price) / peak * 100
        if drop >= pct:
            return f"Цена упала на {drop:.0f}% за неделю: {peak:,.0f} → {price:,.0f}.".replace(",", " ")
        return None

    if kind == "buy_signal":
        if advice is not None and advice.verdict == Verdict.BUY_NOW:
            return f"Сигнал «Покупать»: {advice.reason}"
        return None

    raise ValueError(f"Unknown alert kind {kind!r}")
