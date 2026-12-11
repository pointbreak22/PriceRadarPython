"""Application settings, read from environment variables with the PRICERADAR_ prefix."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRICERADAR_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///data/priceradar.db"

    # Forecasting
    forecast_horizon_days: int = 14
    history_window_days: int = 120
    min_history_days: int = 21

    # Buy/wait advisor
    good_deal_percentile: float = 0.2
    wait_min_saving_pct: float = 3.0

    # Telegram alerts (leave empty to print alerts to the log instead)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # Bot commands look like "/priceradar list", so the bot can be shared with other features.
    telegram_command: str = "priceradar"

    # HTTP scraping
    user_agent: str = "PriceRadar/0.1 (+https://github.com/pointbreak22/PriceRadarPython)"
    request_delay_s: float = 1.0
    request_timeout_s: float = 15.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
