"""Telegram delivery through the Bot API (no SDK needed, just httpx)."""

from __future__ import annotations

import html
import logging
from typing import Protocol

import httpx

log = logging.getLogger(__name__)


class Notifier(Protocol):
    def send(self, text: str) -> bool: ...


class LogNotifier:
    """Used when no bot token is configured: alerts go to the log."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> bool:
        log.info("ALERT: %s", text)
        self.sent.append(text)
        return True


class TelegramNotifier:
    API = "https://api.telegram.org"

    def __init__(self, token: str, chat_id: str, client: httpx.Client | None = None) -> None:
        self.token = token
        self.chat_id = chat_id
        self.client = client or httpx.Client(timeout=10)

    def send(self, text: str) -> bool:
        try:
            resp = self.client.post(
                f"{self.API}/bot{self.token}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            resp.raise_for_status()
            return bool(resp.json().get("ok"))
        except httpx.HTTPError as exc:
            log.warning("Telegram delivery failed: %s", exc)
            return False


def format_alert(title: str, message: str, url: str | None = None) -> str:
    text = f"🔔 <b>{html.escape(title)}</b>\n{html.escape(message)}"
    if url:
        text += f'\n<a href="{html.escape(url, quote=True)}">Открыть товар</a>'
    return text


def make_notifier(token: str, chat_id: str) -> Notifier:
    if token and chat_id:
        return TelegramNotifier(token, chat_id)
    return LogNotifier()
