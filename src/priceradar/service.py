"""Application service: the only place that ties storage, sources, ML and alerts together."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from priceradar.advisor import advise
from priceradar.alerts import Notifier, format_alert, should_fire
from priceradar.cleaning import daily_series, readings_frame, summary
from priceradar.config import Settings
from priceradar.db import AlertRule, Observation, Product, utcnow
from priceradar.forecasting import forecast_series
from priceradar.forecasting.service import SeriesForecast
from priceradar.models import (
    Advice,
    AlertEvent,
    AlertRuleIn,
    AlertRuleOut,
    Forecast,
    ForecastPoint,
    PricePoint,
    ProductIn,
    ProductOut,
)
from priceradar.sources import DemoSource, Offer, PriceSource, SourceError

log = logging.getLogger(__name__)


class NotFoundError(LookupError):
    pass


class PriceRadarService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        sources: dict[str, PriceSource],
        notifier: Notifier,
        settings: Settings,
    ) -> None:
        self.sessions = sessions
        self.sources = sources
        self.notifier = notifier
        self.settings = settings
        self._forecast_cache: dict[tuple[int, date, int], SeriesForecast | None] = {}

    # ------------------------------------------------------------ products
    def add_product(self, data: ProductIn) -> ProductOut:
        source = self._source(data.source)
        offer = source.fetch(data.external_id)
        with self.sessions.begin() as s:
            existing = s.scalar(
                select(Product).where(Product.source == data.source, Product.external_id == offer.external_id)
            )
            if existing:
                return self._product_out(s, existing)
            product = Product(
                source=data.source,
                external_id=offer.external_id,
                title=data.title or offer.title,
                category=offer.category,
                url=offer.url,
                currency=offer.currency,
                target_price=data.target_price,
            )
            s.add(product)
            s.flush()
            self._store(s, product, offer)
            if data.target_price:
                s.add(AlertRule(product_id=product.id, kind="target_price", threshold=data.target_price))
            return self._product_out(s, product)

    def list_products(self) -> list[ProductOut]:
        with self.sessions() as s:
            return [self._product_out(s, p) for p in s.scalars(select(Product).order_by(Product.id))]

    def get_product(self, product_id: int) -> ProductOut:
        with self.sessions() as s:
            return self._product_out(s, self._get(s, product_id))

    def delete_product(self, product_id: int) -> None:
        with self.sessions.begin() as s:
            s.delete(self._get(s, product_id))

    # ------------------------------------------------------------ prices
    def series(self, product_id: int, days: int | None = None) -> pd.Series:
        with self.sessions() as s:
            self._get(s, product_id)
            stmt = select(Observation.observed_at, Observation.price, Observation.in_stock).where(
                Observation.product_id == product_id
            )
            if days:
                stmt = stmt.where(Observation.observed_at >= utcnow() - timedelta(days=days))
            rows = s.execute(stmt.order_by(Observation.observed_at)).all()
        return daily_series(readings_frame((r[0], r[1], r[2]) for r in rows))

    def history(self, product_id: int, days: int = 180) -> list[PricePoint]:
        s = self.series(product_id, days)
        return [PricePoint(day=d.date(), price=round(float(v), 2)) for d, v in s.items()]

    def collect(self, now: datetime | None = None) -> tuple[int, int, list[AlertEvent]]:
        """Fetch a fresh price for every product, then evaluate alert rules."""
        ok = failed = 0
        with self.sessions.begin() as s:
            for product in s.scalars(select(Product)):
                try:
                    source = self._source(product.source)
                    offer = (
                        source.offer_at(product.external_id, now)
                        if now and isinstance(source, DemoSource)
                        else source.fetch(product.external_id)
                    )
                    self._store(s, product, offer)
                    ok += 1
                except SourceError as exc:
                    log.warning("Failed to collect %s: %s", product.external_id, exc)
                    failed += 1
        self._forecast_cache.clear()
        events = self.check_alerts(now or utcnow())
        return ok, failed, events

    # ------------------------------------------------------------ ML
    def forecast(self, product_id: int) -> Forecast:
        fc = self._series_forecast(product_id)
        if fc is None:
            return Forecast(product_id=product_id, model="none", points=[])
        return Forecast(
            product_id=product_id,
            model=fc.model,
            mae_backtest=round(fc.mae, 2) if fc.mae is not None else None,
            baseline_mae_backtest=round(fc.baseline_mae, 2) if fc.baseline_mae is not None else None,
            points=[
                ForecastPoint(
                    day=d.date(), price=float(fc.point[d]), low=float(fc.low[d]), high=float(fc.high[d])
                )
                for d in fc.point.index
            ],
        )

    def advice(self, product_id: int) -> Advice:
        history = self.series(product_id, self.settings.history_window_days)
        return advise(
            product_id,
            history,
            self._series_forecast(product_id, history),
            good_deal_percentile=self.settings.good_deal_percentile,
            wait_min_saving_pct=self.settings.wait_min_saving_pct,
        )

    def _series_forecast(self, product_id: int, history: pd.Series | None = None) -> SeriesForecast | None:
        if history is None:
            history = self.series(product_id, self.settings.history_window_days)
        if len(history) < self.settings.min_history_days:
            return None
        key = (product_id, history.index[-1].date(), len(history))
        if key not in self._forecast_cache:
            self._forecast_cache[key] = forecast_series(history, self.settings.forecast_horizon_days)
        return self._forecast_cache[key]

    # ------------------------------------------------------------ alerts
    def add_rule(self, data: AlertRuleIn) -> AlertRuleOut:
        with self.sessions.begin() as s:
            self._get(s, data.product_id)
            rule = AlertRule(product_id=data.product_id, kind=data.kind, threshold=data.threshold)
            s.add(rule)
            s.flush()
            return self._rule_out(rule)

    def list_rules(self) -> list[AlertRuleOut]:
        with self.sessions() as s:
            return [self._rule_out(r) for r in s.scalars(select(AlertRule).order_by(AlertRule.id))]

    def delete_rule(self, rule_id: int) -> None:
        with self.sessions.begin() as s:
            rule = s.get(AlertRule, rule_id)
            if rule is None:
                raise NotFoundError(f"Alert rule {rule_id} not found")
            s.delete(rule)

    def check_alerts(self, now: datetime) -> list[AlertEvent]:
        events: list[AlertEvent] = []
        with self.sessions() as s:
            rules = list(s.scalars(select(AlertRule).where(AlertRule.active)))
            meta = {r.id: (r.product.title, r.product.url) for r in rules}
        for rule in rules:
            history = self.series(rule.product_id, self.settings.history_window_days)
            advice = self.advice(rule.product_id) if rule.kind == "buy_signal" else None
            text = should_fire(rule.kind, rule.threshold, history, advice, rule.last_fired_at, now)
            if text is None:
                continue
            title, url = meta[rule.id]
            if self.notifier.send(format_alert(title, text, url)):
                events.append(
                    AlertEvent(rule_id=rule.id, product_id=rule.product_id, title=title, message=text)
                )
                with self.sessions.begin() as s:
                    stored = s.get(AlertRule, rule.id)
                    if stored is not None:
                        stored.last_fired_at = now
        return events

    # ------------------------------------------------------------ demo data
    def seed_demo(self, days: int = 180, end: date | None = None) -> int:
        """Create every demo product with `days` of simulated history."""
        demo = self.sources.get("demo")
        if not isinstance(demo, DemoSource):
            raise RuntimeError("Demo source is not configured")
        end = end or utcnow().date()
        created = 0
        with self.sessions.begin() as s:
            for item in demo.catalog():
                exists = s.scalar(
                    select(Product).where(Product.source == "demo", Product.external_id == item.sku)
                )
                if exists:
                    continue
                product = Product(
                    source="demo",
                    external_id=item.sku,
                    title=item.title,
                    category=item.category,
                    url=f"https://demo.priceradar.local/p/{item.sku}",
                )
                s.add(product)
                s.flush()
                s.add_all(
                    Observation(
                        product_id=product.id, observed_at=o.observed_at, price=o.price, in_stock=o.in_stock
                    )
                    for o in demo.history(item.sku, days, end)
                )
                created += 1
            if created:
                for sku, kind, threshold in (
                    ("demo-headphones", "buy_signal", None),
                    ("demo-sneakers", "drop_pct", 15.0),
                    ("demo-ssd", "target_price", 5000.0),
                ):
                    p = s.scalar(select(Product).where(Product.external_id == sku))
                    if p is not None:
                        s.add(AlertRule(product_id=p.id, kind=kind, threshold=threshold))
        return created

    # ------------------------------------------------------------ helpers
    def _source(self, name: str) -> PriceSource:
        try:
            return self.sources[name]
        except KeyError as exc:
            raise SourceError(f"Unknown source {name!r}. Available: {', '.join(self.sources)}") from exc

    @staticmethod
    def _get(s: Session, product_id: int) -> Product:
        product = s.get(Product, product_id)
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product

    @staticmethod
    def _store(s: Session, product: Product, offer: Offer) -> None:
        s.add(
            Observation(
                product_id=product.id,
                observed_at=offer.observed_at,
                price=offer.price,
                in_stock=offer.in_stock,
            )
        )

    def _product_out(self, s: Session, p: Product) -> ProductOut:
        rows = s.execute(
            select(Observation.observed_at, Observation.price, Observation.in_stock)
            .where(Observation.product_id == p.id, Observation.observed_at >= utcnow() - timedelta(days=30))
            .order_by(Observation.observed_at)
        ).all()
        series = daily_series(readings_frame((r[0], r[1], r[2]) for r in rows))
        stats = summary(series)
        return ProductOut(
            id=p.id,
            source=p.source,
            external_id=p.external_id,
            title=p.title,
            category=p.category,
            url=p.url,
            currency=p.currency,
            target_price=p.target_price,
            last_price=stats["last"],
            last_seen=rows[-1][0] if rows else None,
            change_7d_pct=stats["change_7d_pct"],
        )

    @staticmethod
    def _rule_out(r: AlertRule) -> AlertRuleOut:
        return AlertRuleOut(
            id=r.id,
            product_id=r.product_id,
            kind=r.kind,
            threshold=r.threshold,
            active=r.active,
            last_fired_at=r.last_fired_at,
        )
