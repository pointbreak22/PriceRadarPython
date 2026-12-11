"""A small Telegram bot: ask for prices and verdicts right from the chat.

Runs with long polling (`priceradar bot`), so it needs no public URL.
Command handling is a pure function, which keeps it easy to test.
"""

from __future__ import annotations

import html
import logging
import time

import httpx

from priceradar.models import Verdict
from priceradar.service import NotFoundError, PriceRadarService

log = logging.getLogger(__name__)

VERDICT_LABEL = {
    Verdict.BUY_NOW: "🟢 Покупать",
    Verdict.WAIT: "🟡 Подождать",
    Verdict.NEUTRAL: "⚪ Нейтрально",
    Verdict.NOT_ENOUGH_DATA: "⚫ Мало данных",
}

DEFAULT_PREFIX = "priceradar"


def help_text(prefix: str = DEFAULT_PREFIX) -> str:
    cmd = f"/{prefix}"
    return (
        "<b>PriceRadar</b> следит за ценами и подсказывает, когда покупать.\n\n"
        f"{cmd} list — отслеживаемые товары\n"
        f"{cmd} advice &lt;id&gt; — прогноз и совет по товару\n"
        f"{cmd} help — эта справка"
    )


def _money(value: float | None) -> str:
    return "—" if value is None else f"{value:,.0f} ₽".replace(",", " ")


def handle_command(service: PriceRadarService, text: str, prefix: str = DEFAULT_PREFIX) -> str | None:
    """Reply to `/<prefix> <subcommand> [args]`; return None for anything else.

    The bot may be a general-purpose one shared with other features, so every
    PriceRadar command lives under one prefix and other messages are ignored.
    """
    parts = text.strip().split()
    if not parts:
        return None
    head = parts[0].split("@")[0].lower()
    if head != f"/{prefix.lower()}":
        return None
    sub = parts[1].lower() if len(parts) > 1 else "help"
    args = parts[2:]
    cmd = f"/{prefix}"

    if sub in ("help", "start"):
        return help_text(prefix)

    if sub == "list":
        products = service.list_products()
        if not products:
            return "Пока ничего не отслеживается."
        lines = ["<b>Отслеживаемые товары</b>"]
        for p in products:
            change = f" ({p.change_7d_pct:+.1f}% за 7 дн.)" if p.change_7d_pct is not None else ""
            lines.append(f"{p.id}. {html.escape(p.title)} — {_money(p.last_price)}{change}")
        lines.append(f"\nПодробнее: {cmd} advice &lt;id&gt;")
        return "\n".join(lines)

    if sub == "advice":
        if not args or not args[0].isdigit():
            return f"Укажите id товара, например: {cmd} advice 1"
        try:
            product = service.get_product(int(args[0]))
            advice = service.advice(product.id)
        except NotFoundError:
            return f"Товар не найден. Список: {cmd} list"
        lines = [
            f"<b>{html.escape(product.title)}</b>",
            f"Сейчас: {_money(advice.current_price)}",
            f"Вердикт: {VERDICT_LABEL[advice.verdict]}",
            html.escape(advice.reason),
        ]
        if advice.min_90d is not None:
            lines.append(f"Диапазон за 90 дней: {_money(advice.min_90d)} – {_money(advice.max_90d)}")
        return "\n".join(lines)

    return f"Не знаю такой команды. {cmd} help"


def run_bot(  # pragma: no cover
    service: PriceRadarService, token: str, prefix: str = DEFAULT_PREFIX, poll_timeout: int = 30
) -> None:
    api = f"https://api.telegram.org/bot{token}"
    offset = 0
    with httpx.Client(timeout=poll_timeout + 10) as client:
        log.info("Bot started, waiting for messages…")
        while True:
            try:
                resp = client.get(f"{api}/getUpdates", params={"timeout": poll_timeout, "offset": offset})
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                # 409 Conflict means another process (or a webhook) already consumes this bot's updates.
                log.warning("getUpdates failed: %s", type(exc).__name__)
                time.sleep(5)
                continue
            for update in resp.json().get("result", []):
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                text = message.get("text")
                if not text:
                    continue
                reply = handle_command(service, text, prefix)
                if reply is None:
                    continue  # not a PriceRadar command: leave it alone
                client.post(
                    f"{api}/sendMessage",
                    json={"chat_id": message["chat"]["id"], "text": reply, "parse_mode": "HTML"},
                )
