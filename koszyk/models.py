"""Data model shared by parsers, storage and reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Offer:
    """One observed price for one product page."""

    url: str
    name: str
    price: float
    currency: str = "PLN"
    regular_price: float | None = None  # price before discount, if the page states it
    valid_from: str | None = None  # ISO date, if the page states it
    valid_until: str | None = None  # ISO date, e.g. schema.org priceValidUntil
    source: str = ""  # shop / chain label from config
    category: str = ""  # category label from config
    fetched_at: str = field(default_factory=now_iso)

    @property
    def discount_percent(self) -> float | None:
        if self.regular_price and self.regular_price > self.price:
            return round((1 - self.price / self.regular_price) * 100, 1)
        return None
