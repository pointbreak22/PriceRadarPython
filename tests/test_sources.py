from datetime import date, datetime
from pathlib import Path

import httpx
import pytest

from priceradar.sources import DemoSource, HtmlSource, SourceError
from priceradar.sources.html import PRESETS, parse_page, parse_price

FIXTURE = Path(__file__).parent / "fixtures" / "book.html"


def test_demo_is_deterministic():
    src = DemoSource()
    moment = datetime(2026, 6, 1, 9)
    assert src.offer_at("demo-ssd", moment) == src.offer_at("demo-ssd", moment)


def test_demo_history_shape_and_promos():
    offers = DemoSource(glitch_rate=0).history("demo-sneakers", 120, date(2026, 6, 1))
    prices = [o.price for o in offers]
    assert len(offers) == 240
    # promos create noticeably lower prices than the typical level
    assert min(prices) < 0.85 * sorted(prices)[len(prices) // 2]


def test_demo_unknown_product():
    with pytest.raises(SourceError):
        DemoSource().fetch("nope")


@pytest.mark.parametrize(
    ("text", "expected"),
    [("12 990 ₽", 12990.0), ("£51.77", 51.77), ("1 299,50 руб.", 1299.5), ("от 499 ₽", 499.0)],
)
def test_parse_price(text, expected):
    assert parse_price(text) == expected


def test_parse_page_with_preset():
    offer = parse_page(
        FIXTURE.read_text(encoding="utf-8"), PRESETS["books.toscrape.com"], "https://books.toscrape.com/x"
    )
    assert offer.title == "A Light in the Attic"
    assert offer.price == 51.77
    assert offer.in_stock is True


def test_html_source_respects_robots_and_fetches():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")
        return httpx.Response(200, text=FIXTURE.read_text(encoding="utf-8"))

    src = HtmlSource(client=httpx.Client(transport=httpx.MockTransport(handler)), delay_s=0)
    offer = src.fetch("https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html")
    assert offer.price == 51.77
    with pytest.raises(SourceError, match="robots"):
        src.fetch("https://books.toscrape.com/private/item.html")


def test_html_source_unknown_site():
    with pytest.raises(SourceError, match="profile"):
        HtmlSource(delay_s=0).fetch("https://example.com/item")
