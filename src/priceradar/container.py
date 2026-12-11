"""Wire the service from settings (a tiny composition root)."""

from __future__ import annotations

from functools import lru_cache

from priceradar.alerts import make_notifier
from priceradar.config import Settings, get_settings
from priceradar.db import make_engine, make_session_factory
from priceradar.service import PriceRadarService
from priceradar.sources import DemoSource, HtmlSource, PriceSource


def build_service(settings: Settings) -> PriceRadarService:
    engine = make_engine(settings.database_url)
    sources: dict[str, PriceSource] = {
        "demo": DemoSource(),
        "html": HtmlSource(
            user_agent=settings.user_agent,
            delay_s=settings.request_delay_s,
            timeout_s=settings.request_timeout_s,
        ),
    }
    return PriceRadarService(
        sessions=make_session_factory(engine),
        sources=sources,
        notifier=make_notifier(settings.telegram_bot_token, settings.telegram_chat_id),
        settings=settings,
    )


@lru_cache
def get_service() -> PriceRadarService:
    return build_service(get_settings())
