from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from priceradar.alerts import LogNotifier
from priceradar.config import Settings
from priceradar.db import make_engine, make_session_factory
from priceradar.service import PriceRadarService
from priceradar.sources import DemoSource


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(database_url=f"sqlite:///{tmp_path}/test.db", telegram_bot_token="", telegram_chat_id="")


@pytest.fixture
def notifier() -> LogNotifier:
    return LogNotifier()


@pytest.fixture
def service(settings, notifier) -> PriceRadarService:
    engine = make_engine(settings.database_url)
    return PriceRadarService(
        sessions=make_session_factory(engine),
        sources={"demo": DemoSource()},
        notifier=notifier,
        settings=settings,
    )


@pytest.fixture
def seeded(service) -> PriceRadarService:
    service.seed_demo(days=120)
    return service


@pytest.fixture
def demo_series() -> pd.Series:
    from priceradar.cleaning import daily_series, readings_frame

    offers = DemoSource(glitch_rate=0).history("demo-vacuum", 150, date(2026, 10, 1))
    return daily_series(readings_frame((o.observed_at, o.price, o.in_stock) for o in offers))
