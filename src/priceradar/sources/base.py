"""Price sources: anything that can turn a product reference into a price reading."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Offer:
    external_id: str
    title: str
    price: float
    observed_at: datetime
    in_stock: bool = True
    currency: str = "RUB"
    url: str | None = None
    category: str | None = None
    extra: dict[str, str] = field(default_factory=dict)


class SourceError(RuntimeError):
    """Raised when a source cannot fetch or parse a product."""


class PriceSource(ABC):
    name: str

    @abstractmethod
    def fetch(self, external_id: str) -> Offer:
        """Return the current offer for one product."""

    def fetch_many(self, external_ids: list[str]) -> list[Offer | SourceError]:
        results: list[Offer | SourceError] = []
        for ext_id in external_ids:
            try:
                results.append(self.fetch(ext_id))
            except SourceError as exc:
                results.append(exc)
        return results
