"""A deterministic marketplace simulator so the whole project runs offline.

Prices follow patterns seen on real marketplaces: a slow trend, a weekly cycle
(cheaper mid-week, pricier at weekends), short promo campaigns with deep
discounts, a big seasonal sale in late November, and occasional data glitches
(zero prices or x10 typos) that the cleaning step has to remove.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

import numpy as np

from priceradar.sources.base import Offer, PriceSource, SourceError


@dataclass(frozen=True)
class DemoProduct:
    sku: str
    title: str
    category: str
    base_price: float
    trend_per_year: float  # e.g. -0.15 = gets 15% cheaper over a year
    weekly_amp: float  # relative amplitude of the weekly cycle
    promo_every_days: int  # average gap between promo campaigns
    promo_depth: float  # relative discount during a promo


CATALOG: tuple[DemoProduct, ...] = (
    DemoProduct(
        "demo-headphones", "Беспроводные наушники Sonic Pro", "Электроника", 8990, -0.18, 0.03, 30, 0.22
    ),
    DemoProduct(
        "demo-coffee", "Кофемашина Barista Home 1500", "Бытовая техника", 32990, -0.08, 0.02, 45, 0.18
    ),
    DemoProduct("demo-sneakers", "Кроссовки Urban Run", "Одежда и обувь", 6490, 0.04, 0.05, 21, 0.30),
    DemoProduct("demo-vacuum", "Робот-пылесос CleanBot X2", "Бытовая техника", 21990, -0.12, 0.025, 35, 0.20),
    DemoProduct("demo-ssd", "SSD-накопитель 1 ТБ NVMe", "Электроника", 7490, -0.25, 0.02, 25, 0.15),
    DemoProduct("demo-lego", "Конструктор City Space Station", "Детские товары", 5990, 0.06, 0.04, 40, 0.25),
)

_BY_SKU = {p.sku: p for p in CATALOG}


def _seed(*parts: object) -> int:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "little")


class DemoSource(PriceSource):
    """Generates the price of a demo product for any moment, reproducibly."""

    name = "demo"

    def __init__(self, glitch_rate: float = 0.01, now: datetime | None = None) -> None:
        self.glitch_rate = glitch_rate
        self._now = now

    # -- public API -------------------------------------------------------
    def fetch(self, external_id: str) -> Offer:
        return self.offer_at(external_id, self._now or datetime.now(UTC).replace(tzinfo=None))

    def offer_at(self, external_id: str, moment: datetime) -> Offer:
        product = _BY_SKU.get(external_id)
        if product is None:
            raise SourceError(f"Unknown demo product {external_id!r}. Known: {', '.join(_BY_SKU)}")
        price = self._price(product, moment)
        rng = np.random.default_rng(_seed(product.sku, moment.isoformat(), "glitch"))
        in_stock = rng.random() > 0.02
        if rng.random() < self.glitch_rate:
            price = 0.0 if rng.random() < 0.5 else price * 10  # parsing glitches seen in the wild
        return Offer(
            external_id=product.sku,
            title=product.title,
            price=round(price),
            observed_at=moment,
            in_stock=in_stock,
            url=f"https://demo.priceradar.local/p/{product.sku}",
            category=product.category,
        )

    def history(self, external_id: str, days: int, end: date, readings_per_day: int = 2) -> list[Offer]:
        """Readings for the last `days` days, as if a scheduler had been running."""
        hours = [9 + i * (12 // max(readings_per_day, 1)) for i in range(readings_per_day)]
        out = []
        for d in range(days, 0, -1):
            day = end - timedelta(days=d - 1)
            for h in hours:
                out.append(self.offer_at(external_id, datetime.combine(day, time(hour=h))))
        return out

    @staticmethod
    def catalog() -> tuple[DemoProduct, ...]:
        return CATALOG

    # -- price model ------------------------------------------------------
    def _price(self, p: DemoProduct, moment: datetime) -> float:
        day = moment.date()
        t_years = (day - date(2025, 1, 1)).days / 365.0
        trend = (1 + p.trend_per_year) ** t_years
        weekly = 1 + p.weekly_amp * math.sin(2 * math.pi * (day.weekday() - 1.5) / 7)
        promo = 1 - p.promo_depth if self._in_promo(p, day) else 1.0
        sale = 1 - self._seasonal_sale(day)
        rng = np.random.default_rng(_seed(p.sku, day.isoformat()))
        noise = 1 + rng.normal(0, 0.008)
        return p.base_price * trend * weekly * promo * sale * noise

    @staticmethod
    def _in_promo(p: DemoProduct, day: date) -> bool:
        # Promos last 3-5 days and start at pseudo-random points of each period.
        epoch = day.toordinal()
        period = epoch // p.promo_every_days
        for k in (period - 1, period):
            rng = np.random.default_rng(_seed(p.sku, "promo", k))
            start = k * p.promo_every_days + int(rng.integers(0, p.promo_every_days - 5))
            length = int(rng.integers(3, 6))
            if start <= epoch < start + length:
                return True
        return False

    @staticmethod
    def _seasonal_sale(day: date) -> float:
        """Extra discount around "11.11" and Black Friday; prices creep up right before."""
        bf = date(day.year, 11, 28)
        delta = (day - bf).days
        if -3 <= delta <= 2:
            return 0.12
        if -14 <= delta < -3:
            return -0.04  # pre-sale markup
        if day.month == 11 and day.day in (11, 12):
            return 0.08
        return 0.0
