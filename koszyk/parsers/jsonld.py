"""Extract product prices from schema.org JSON-LD embedded in a page.

Many online shops embed <script type="application/ld+json"> with a Product
and its Offer(s) for search engines. Reading that is far more stable than
scraping visible HTML, and it works across shops without per-site selectors.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser
from typing import Any, Iterator

from ..models import Offer


class _JsonLdCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._inside = False
        self._buf: list[str] = []
        self.blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            kind = (dict(attrs).get("type") or "").strip().lower()
            if kind == "application/ld+json":
                self._inside = True
                self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._inside:
            self.blocks.append("".join(self._buf))
            self._inside = False

    def handle_data(self, data: str) -> None:
        if self._inside:
            self._buf.append(data)


def _walk(node: Any) -> Iterator[dict]:
    """Yield every dict in a JSON-LD tree (handles @graph, lists, nesting)."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _types(node: dict) -> set[str]:
    t = node.get("@type", [])
    return {t} if isinstance(t, str) else set(t)


def _num(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _date(value: Any) -> str | None:
    if not value:
        return None
    return str(value)[:10]  # keep YYYY-MM-DD


def _regular_price(offer: dict) -> float | None:
    """Find a 'was' price in priceSpecification (StrikethroughPrice / ListPrice)."""
    specs = offer.get("priceSpecification") or []
    if isinstance(specs, dict):
        specs = [specs]
    for spec in specs:
        if not isinstance(spec, dict):
            continue
        kind = str(spec.get("priceType", ""))
        if kind.endswith(("StrikethroughPrice", "ListPrice", "MSRP")):
            return _num(spec.get("price"))
    return None


def _offers_of(product: dict) -> list[dict]:
    raw = product.get("offers")
    if isinstance(raw, dict):
        if "AggregateOffer" in _types(raw) and isinstance(raw.get("offers"), list):
            return [o for o in raw["offers"] if isinstance(o, dict)] or [raw]
        return [raw]
    if isinstance(raw, list):
        return [o for o in raw if isinstance(o, dict)]
    return []


def parse(html: str, url: str) -> list[Offer]:
    collector = _JsonLdCollector()
    collector.feed(html)

    results: list[Offer] = []
    for block in collector.blocks:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        for node in _walk(data):
            if "Product" not in _types(node):
                continue
            name = str(node.get("name") or "").strip()
            for offer in _offers_of(node):
                price = _num(offer.get("price"))
                if price is None:
                    price = _num(offer.get("lowPrice"))
                if price is None or not name:
                    continue
                results.append(
                    Offer(
                        url=str(offer.get("url") or url),
                        name=name,
                        price=price,
                        currency=str(offer.get("priceCurrency") or "PLN"),
                        regular_price=_regular_price(offer),
                        valid_from=_date(offer.get("validFrom")),
                        valid_until=_date(offer.get("priceValidUntil")),
                    )
                )
    return results
