"""A polite, configurable HTML scraper driven by CSS selectors.

It is meant for sites whose terms allow automated access (or your own shop).
Requests are rate-limited, identify themselves with a User-Agent and respect
robots.txt. The `books.toscrape.com` preset points at a sandbox site built for
scraping practice.
"""

from __future__ import annotations

import re
import time
import urllib.robotparser
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

from priceradar.sources.base import Offer, PriceSource, SourceError


@dataclass(frozen=True)
class SiteProfile:
    title_selector: str
    price_selector: str
    stock_selector: str | None = None
    out_of_stock_pattern: str = r"нет в наличии|out of stock"
    currency: str = "RUB"


PRESETS: dict[str, SiteProfile] = {
    "books.toscrape.com": SiteProfile(
        title_selector="div.product_main h1",
        price_selector="div.product_main p.price_color",
        stock_selector="div.product_main p.availability",
        currency="GBP",
    ),
}

_NUMBER = re.compile(r"\d[\d\s  ]*(?:[.,]\d{1,2})?")


def parse_price(text: str) -> float:
    """'12 990 ₽' -> 12990.0, '£51.77' -> 51.77, '1 299,50 руб.' -> 1299.5"""
    match = _NUMBER.search(text)
    if not match:
        raise SourceError(f"No price in {text!r}")
    raw = re.sub(r"[\s  ]", "", match.group()).replace(",", ".")
    return float(raw)


def parse_page(html: str, profile: SiteProfile, url: str) -> Offer:
    soup = BeautifulSoup(html, "html.parser")
    title_el = soup.select_one(profile.title_selector)
    price_el = soup.select_one(profile.price_selector)
    if title_el is None or price_el is None:
        raise SourceError(f"Selectors did not match on {url}")
    in_stock = True
    if profile.stock_selector and (stock_el := soup.select_one(profile.stock_selector)):
        in_stock = not re.search(profile.out_of_stock_pattern, stock_el.get_text(" "), re.IGNORECASE)
    return Offer(
        external_id=url,
        title=title_el.get_text(strip=True),
        price=parse_price(price_el.get_text(" ", strip=True)),
        observed_at=datetime.now(UTC).replace(tzinfo=None),
        in_stock=in_stock,
        currency=profile.currency,
        url=url,
    )


class HtmlSource(PriceSource):
    name = "html"

    def __init__(
        self,
        client: httpx.Client | None = None,
        user_agent: str = "PriceRadar/0.1",
        delay_s: float = 1.0,
        timeout_s: float = 15.0,
        check_robots: bool = True,
        profiles: dict[str, SiteProfile] | None = None,
    ) -> None:
        self.client = client or httpx.Client(
            headers={"User-Agent": user_agent}, timeout=timeout_s, follow_redirects=True
        )
        self.user_agent = user_agent
        self.delay_s = delay_s
        self.check_robots = check_robots
        self.profiles = profiles or PRESETS
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def fetch(self, external_id: str) -> Offer:
        url = external_id
        host = urlsplit(url).hostname or ""
        profile = self.profiles.get(host)
        if profile is None:
            raise SourceError(f"No site profile for {host!r}; add one to PRESETS")
        if self.check_robots and not self._allowed(url):
            raise SourceError(f"robots.txt disallows {url}")
        self._throttle(host)
        try:
            response = self.client.get(url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise SourceError(f"Request to {url} failed: {exc}") from exc
        return parse_page(response.text, profile, url)

    def _throttle(self, host: str) -> None:
        wait = self._last_request.get(host, 0.0) + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        parser = self._robots.get(base)
        if parser is None:
            parser = urllib.robotparser.RobotFileParser()
            try:
                resp = self.client.get(f"{base}/robots.txt")
                parser.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except httpx.HTTPError:
                parser.parse([])
            self._robots[base] = parser
        return parser.can_fetch(self.user_agent, url)
