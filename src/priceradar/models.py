"""Domain models shared by the API, services and UI."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Verdict(StrEnum):
    BUY_NOW = "buy_now"  # price is near its historical low and not expected to drop
    WAIT = "wait"  # the model expects a meaningfully lower price soon
    NEUTRAL = "neutral"  # nothing special either way
    NOT_ENOUGH_DATA = "not_enough_data"


class ProductIn(BaseModel):
    source: str = Field(description="Source name, e.g. 'demo' or 'html'")
    external_id: str = Field(description="Product id or URL inside the source")
    title: str | None = None
    target_price: float | None = Field(default=None, gt=0)


class ProductOut(BaseModel):
    id: int
    source: str
    external_id: str
    title: str
    category: str | None = None
    url: str | None = None
    currency: str = "RUB"
    target_price: float | None = None
    last_price: float | None = None
    last_seen: datetime | None = None
    change_7d_pct: float | None = None


class PricePoint(BaseModel):
    day: date
    price: float


class ForecastPoint(BaseModel):
    day: date
    price: float
    low: float
    high: float


class Forecast(BaseModel):
    product_id: int
    model: str
    mae_backtest: float | None = None
    baseline_mae_backtest: float | None = None
    points: list[ForecastPoint]


class Advice(BaseModel):
    product_id: int
    verdict: Verdict
    current_price: float | None = None
    expected_min_price: float | None = None
    expected_min_day: date | None = None
    expected_saving_pct: float | None = None
    percentile_90d: float | None = Field(
        default=None, description="Share of the last 90 days that were cheaper"
    )
    min_90d: float | None = None
    max_90d: float | None = None
    reason: str


class AlertRuleIn(BaseModel):
    product_id: int
    kind: str = Field(pattern="^(target_price|drop_pct|buy_signal)$")
    threshold: float | None = None


class AlertRuleOut(AlertRuleIn):
    id: int
    active: bool = True
    last_fired_at: datetime | None = None


class AlertEvent(BaseModel):
    rule_id: int
    product_id: int
    title: str
    message: str
