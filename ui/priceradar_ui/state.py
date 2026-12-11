"""UI state. The dashboard is a thin client of the PriceRadar REST API (no ML lives here)."""

from __future__ import annotations

import asyncio
import dataclasses
import os
from datetime import date

import httpx
import reflex as rx

API_URL = os.getenv("PRICERADAR_API_URL", "http://localhost:8000").rstrip("/")

VERDICTS = {
    "buy_now": ("Покупать", "green", "badge-check"),
    "wait": ("Подождать", "amber", "hourglass"),
    "neutral": ("Нейтрально", "gray", "minus"),
    "not_enough_data": ("Мало данных", "gray", "circle-help"),
}

RULE_KINDS = {
    "target_price": "Цена ≤ цели",
    "drop_pct": "Падение за неделю, %",
    "buy_signal": "Сигнал «Покупать»",
}


def money(value: float | None) -> str:
    return "—" if value is None else f"{value:,.0f} ₽".replace(",", " ")


@dataclasses.dataclass
class ProductCard:
    id: int
    title: str
    category: str
    price: str
    change: str
    change_color: str
    verdict: str
    verdict_label: str
    verdict_color: str


@dataclasses.dataclass
class Rule:
    id: int
    label: str
    threshold: str
    fired: str


class State(rx.State):
    products: list[ProductCard] = []
    selected_id: int = 0
    api_ok: bool = True
    loading: bool = False
    collecting: bool = False
    history_days: str = "90"

    # selected product
    title: str = ""
    category: str = ""
    url: str = ""
    chart: list[dict] = []
    verdict: str = "not_enough_data"
    verdict_label: str = ""
    verdict_color: str = "gray"
    verdict_icon: str = "circle-help"
    reason: str = ""
    current_price: str = "—"
    change_7d: str = ""
    change_7d_color: str = "gray"
    range_90d: str = "—"
    expected_min: str = "—"
    expected_min_hint: str = ""
    model_name: str = ""
    model_quality: str = ""
    rules: list[Rule] = []

    # forms
    new_rule_kind: str = "target_price"
    add_open: bool = False

    # ---------------------------------------------------------- loading
    @rx.event
    async def load(self):
        self.loading = True
        yield
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                products = (await client.get(f"{API_URL}/products")).json()
        except httpx.HTTPError:
            self.api_ok = False
            self.loading = False
            return
        self.api_ok = True
        previous = {c.id: c for c in self.products}
        self.products = [self._card(p, previous.get(p["id"])) for p in products]
        if self.products and self.selected_id not in {c.id for c in self.products}:
            self.selected_id = self.products[0].id
        self.loading = False
        if self.selected_id:
            yield State.load_product
        yield State.load_verdicts

    @rx.event
    async def load_verdicts(self):
        """Verdicts need a forecast per product, so they arrive after the list itself."""
        async with httpx.AsyncClient(timeout=120) as client:
            responses = await asyncio.gather(
                *(client.get(f"{API_URL}/products/{c.id}/advice") for c in self.products),
                return_exceptions=True,
            )
        cards = []
        for card, resp in zip(self.products, responses, strict=True):
            if isinstance(resp, httpx.Response) and resp.status_code == 200:
                verdict = resp.json()["verdict"]
                card.verdict = verdict
                card.verdict_label, card.verdict_color, _ = VERDICTS[verdict]
            cards.append(card)
        self.products = cards

    @staticmethod
    def _card(p: dict, previous: ProductCard | None) -> ProductCard:
        change = p.get("change_7d_pct")
        return ProductCard(
            id=p["id"],
            title=p["title"],
            category=p.get("category") or p["source"],
            price=money(p.get("last_price")),
            change="" if change is None else f"{change:+.1f}%",
            change_color="gray" if not change else ("green" if change < 0 else "red"),
            verdict=previous.verdict if previous else "",
            verdict_label=previous.verdict_label if previous else "…",
            verdict_color=previous.verdict_color if previous else "gray",
        )

    @rx.event
    def select(self, product_id: int):
        self.selected_id = product_id
        # On phones the details sit below the list, so bring them into view.
        return [State.load_product, rx.scroll_to("product-panel")]

    @rx.event
    def set_history_days(self, value: str | list[str]):
        self.history_days = value if isinstance(value, str) else value[0]
        return State.load_product

    @rx.event
    async def load_product(self):
        pid = self.selected_id
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                product, history, forecast, advice, rules = await asyncio.gather(
                    client.get(f"{API_URL}/products/{pid}"),
                    client.get(f"{API_URL}/products/{pid}/history", params={"days": self.history_days}),
                    client.get(f"{API_URL}/products/{pid}/forecast"),
                    client.get(f"{API_URL}/products/{pid}/advice"),
                    client.get(f"{API_URL}/alerts"),
                )
        except httpx.HTTPError:
            self.api_ok = False
            return
        p, a, f = product.json(), advice.json(), forecast.json()
        self.title = p["title"]
        self.category = p.get("category") or p["source"]
        self.url = p.get("url") or ""
        self._fill_advice(a, p)
        self._fill_chart(history.json(), f)
        self.model_name = {"gradient_boosting": "Gradient Boosting", "seasonal_naive": "Seasonal naive"}.get(
            f["model"], "—"
        )
        mae, base = f.get("mae_backtest"), f.get("baseline_mae_backtest")
        if mae and base:
            gain = (1 - mae / base) * 100
            self.model_quality = f"ошибка {money(mae)} · на {gain:.0f}% точнее baseline"
        else:
            self.model_quality = ""
        self.rules = [
            Rule(
                id=r["id"],
                label=RULE_KINDS.get(r["kind"], r["kind"]),
                threshold=""
                if r.get("threshold") is None
                else (f"{r['threshold']:.0f}%" if r["kind"] == "drop_pct" else money(r["threshold"])),
                fired="ещё не срабатывало"
                if not r.get("last_fired_at")
                else f"сработало {r['last_fired_at'][:16].replace('T', ' ')}",
            )
            for r in rules.json()
            if r["product_id"] == pid
        ]

    def _fill_advice(self, a: dict, p: dict) -> None:
        self.verdict = a["verdict"]
        self.verdict_label, self.verdict_color, self.verdict_icon = VERDICTS[a["verdict"]]
        self.reason = a["reason"]
        self.current_price = money(a.get("current_price") or p.get("last_price"))
        change = p.get("change_7d_pct")
        self.change_7d = "" if change is None else f"{change:+.1f}% за 7 дней"
        self.change_7d_color = "gray" if not change else ("green" if change < 0 else "red")
        lo, hi = a.get("min_90d"), a.get("max_90d")
        self.range_90d = "—" if lo is None else f"{money(lo)} – {money(hi)}"
        self.expected_min = money(a.get("expected_min_price"))
        day = a.get("expected_min_day")
        saving = a.get("expected_saving_pct")
        self.expected_min_hint = (
            ""
            if not day
            else f"к {date.fromisoformat(day):%d.%m}" + (f" · {-saving:+.1f}% к текущей" if saving else "")
        )

    def _fill_chart(self, history: list[dict], forecast: dict) -> None:
        rows: list[dict] = [{"day": h["day"][5:], "price": h["price"]} for h in history]
        if rows and forecast["points"]:
            # connect the forecast line to the last real point
            rows[-1]["forecast"] = rows[-1]["price"]
            rows[-1]["band"] = [rows[-1]["price"], rows[-1]["price"]]
        for pt in forecast["points"]:
            rows.append({"day": pt["day"][5:], "forecast": pt["price"], "band": [pt["low"], pt["high"]]})
        self.chart = rows

    # ---------------------------------------------------------- actions
    @rx.event
    async def collect(self):
        self.collecting = True
        yield
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                events = (await client.post(f"{API_URL}/collect")).json()
        except httpx.HTTPError:
            self.collecting = False
            yield rx.toast.error("API недоступен")
            return
        self.collecting = False
        yield rx.toast.success(f"Цены обновлены. Алертов отправлено: {len(events)}")
        yield State.load

    @rx.event
    async def add_rule(self, form: dict):
        threshold = (form.get("threshold") or "").strip().replace(" ", "").replace(",", ".")
        payload = {
            "product_id": self.selected_id,
            "kind": self.new_rule_kind,
            "threshold": float(threshold) if threshold else None,
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{API_URL}/alerts", json=payload)
        if resp.status_code >= 400:
            yield rx.toast.error("Не удалось создать алерт")
            return
        yield rx.toast.success("Алерт добавлен")
        yield State.load_product

    @rx.event
    async def delete_rule(self, rule_id: int):
        async with httpx.AsyncClient(timeout=10) as client:
            await client.delete(f"{API_URL}/alerts/{rule_id}")
        return State.load_product

    @rx.event
    def set_new_rule_kind(self, value: str):
        self.new_rule_kind = value

    @rx.event
    def set_add_open(self, value: bool):
        self.add_open = value

    @rx.event
    async def add_product(self, form: dict):
        payload = {
            "source": form.get("source") or "html",
            "external_id": (form.get("external_id") or "").strip(),
            "target_price": float(form["target"]) if form.get("target") else None,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(f"{API_URL}/products", json=payload)
        if resp.status_code >= 400:
            yield rx.toast.error(resp.json().get("detail", "Ошибка"))
            return
        self.add_open = False
        self.selected_id = resp.json()["id"]
        yield rx.toast.success("Товар добавлен")
        yield State.load

    @rx.event
    async def delete_product(self):
        async with httpx.AsyncClient(timeout=10) as client:
            await client.delete(f"{API_URL}/products/{self.selected_id}")
        self.selected_id = 0
        return State.load
