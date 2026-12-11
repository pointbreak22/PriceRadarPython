"""A small Telegram bot: ask for prices and verdicts right from the chat.

Runs with long polling (`priceradar bot`), so it needs no public URL.
Command handling is a pure function, which keeps it easy to test.
"""

from __future__ import annotations

import html
import logging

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

HELP = (
    "<b>PriceRadar</b> следит за ценами и подсказывает, когда покупать.\n\n"
    "/list — отслеживаемые товары\n"
    "/advice &lt;id&gt; — прогноз и совет по товару\n"
    "/help — эта справка"
)


def _money(value: float | None) -> str:
    return "—" if value is None else f"{value:,.0f} ₽".replace(",", " ")


def handle_command(service: PriceRadarService, text: str) -> str:
    parts = text.strip().split()
    if not parts:
        return HELP
    command = parts[0].split("@")[0].lower()

    if command in ("/start", "/help"):
        return HELP

    if command == "/list":
        products = service.list_products()
        if not products:
            return "Пока ничего не отслеживается."
        lines = ["<b>Отслеживаемые товары</b>"]
        for p in products:
            change = f" ({p.change_7d_pct:+.1f}% за 7 дн.)" if p.change_7d_pct is not None else ""
            lines.append(f"{p.id}. {html.escape(p.title)} — {_money(p.last_price)}{change}")
        lines.append("\nПодробнее: /advice &lt;id&gt;")
        return "\n".join(lines)

    if command == "/advice":
        if len(parts) < 2 or not parts[1].isdigit():
            return "Укажите id товара, например: /advice 1"
        try:
            product = service.get_product(int(parts[1]))
            advice = service.advice(product.id)
        except NotFoundError:
            return "Товар не найден. Список: /list"
        lines = [
            f"<b>{html.escape(product.title)}</b>",
            f"Сейчас: {_money(advice.current_price)}",
            f"Вердикт: {VERDICT_LABEL[advice.verdict]}",
            html.escape(advice.reason),
        ]
        if advice.min_90d is not None:
            lines.append(f"Диапазон за 90 дней: {_money(advice.min_90d)} – {_money(advice.max_90d)}")
        return "\n".join(lines)

    return "Не знаю такой команды. /help"


def run_bot(service: PriceRadarService, token: str, poll_timeout: int = 30) -> None:  # pragma: no cover
    api = f"https://api.telegram.org/bot{token}"
    offset = 0
    with httpx.Client(timeout=poll_timeout + 10) as client:
        log.info("Bot started, waiting for messages…")
        while True:
            try:
                resp = client.get(f"{api}/getUpdates", params={"timeout": poll_timeout, "offset": offset})
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                log.warning("getUpdates failed: %s", exc)
                continue
            for update in resp.json().get("result", []):
                offset = update["update_id"] + 1
                message = update.get("message") or {}
                text = message.get("text")
                if not text:
                    continue
                reply = handle_command(service, text)
                client.post(
                    f"{api}/sendMessage",
                    json={"chat_id": message["chat"]["id"], "text": reply, "parse_mode": "HTML"},
                )
