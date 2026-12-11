from datetime import datetime, timedelta

import httpx
import pandas as pd

from priceradar.alerts import TelegramNotifier, format_alert, should_fire
from priceradar.alerts.bot import handle_command
from priceradar.models import Advice, Verdict

NOW = datetime(2026, 12, 11, 12)


def _series(values):
    return pd.Series(values, index=pd.date_range("2026-12-01", periods=len(values), freq="D"), dtype=float)


def test_target_price():
    assert should_fire("target_price", 100, _series([120, 99]), None, None, NOW)
    assert should_fire("target_price", 100, _series([120, 101]), None, None, NOW) is None


def test_drop_pct_uses_weekly_peak():
    text = should_fire("drop_pct", 10, _series([100, 100, 120, 110, 100]), None, None, NOW)
    assert text and "17%" in text


def test_buy_signal_and_cooldown():
    advice = Advice(product_id=1, verdict=Verdict.BUY_NOW, reason="дешево")
    assert should_fire("buy_signal", None, _series([1]), advice, None, NOW)
    assert should_fire("buy_signal", None, _series([1]), advice, NOW - timedelta(hours=1), NOW) is None


def test_format_alert_escapes_html():
    text = format_alert("<Наушники>", "a & b", "https://x.test/?a=1&b=2")
    assert "&lt;Наушники&gt;" in text and "a &amp; b" in text and "a=1&amp;b=2" in text


def test_telegram_notifier_posts_message():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"ok": True})

    notifier = TelegramNotifier("TOKEN", "42", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert notifier.send("hi") is True
    assert seen["url"].endswith("/botTOKEN/sendMessage")
    assert '"chat_id":"42"' in seen["body"].replace(" ", "")


def test_telegram_notifier_survives_errors():
    notifier = TelegramNotifier(
        "T", "1", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    )
    assert notifier.send("hi") is False


def test_bot_commands(seeded):
    assert "/priceradar list" in handle_command(seeded, "/priceradar")
    assert "/priceradar list" in handle_command(seeded, "/priceradar help")
    listing = handle_command(seeded, "/priceradar list")
    assert "Sonic Pro" in listing
    assert "Вердикт" in handle_command(seeded, "/priceradar@MyBot advice 1")
    assert "не найден" in handle_command(seeded, "/priceradar advice 999")
    assert "id" in handle_command(seeded, "/priceradar advice")
    assert "help" in handle_command(seeded, "/priceradar bogus")


def test_bot_ignores_foreign_messages(seeded):
    for text in ("/start", "/list", "привет", "/weather Kishinev", ""):
        assert handle_command(seeded, text) is None


def test_bot_custom_prefix(seeded):
    assert "Sonic Pro" in handle_command(seeded, "/pr list", prefix="pr")
    assert handle_command(seeded, "/priceradar list", prefix="pr") is None
