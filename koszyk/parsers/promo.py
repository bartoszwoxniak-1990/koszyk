"""Read promotional offers (weekly leaflet pages) from data embedded in a page.

Chains often publish their weekly offer as a web page whose product tiles are
filled from JSON embedded in the HTML: schema.org JSON-LD, a
<script type="application/json"> block (Next.js / Nuxt), an inline
`window.__STATE__ = {...}` assignment, or a data-* attribute holding JSON.
This parser collects all of those and keeps every object that looks like a
product with a price.

It is a generic best effort. If a chain's page yields nothing, that chain
needs its own parser (see koszyk/parsers/__init__.py).
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any, Iterator

from ..models import Offer
from . import jsonld

NAME_KEYS = ("name", "title", "productName", "displayName", "fullName")
PRICE_KEYS = (
    "promoPrice", "promotionPrice", "salePrice", "finalPrice", "currentPrice",
    "price", "priceValue", "value", "amount",
)
OLD_PRICE_KEYS = (
    "oldPrice", "regularPrice", "basePrice", "previousPrice", "strikePrice",
    "strikethroughPrice", "originalPrice", "listPrice", "priceBefore",
)
FROM_KEYS = ("validFrom", "startDate", "dateFrom", "promotionStart", "availableFrom")
UNTIL_KEYS = ("validTo", "validUntil", "priceValidUntil", "endDate", "dateTo", "promotionEnd", "availableTo")
# Nested objects in which shops commonly keep the price.
PRICE_CONTAINERS = ("price", "prices", "pricing", "priceInfo", "priceData", "offer", "promotion")

_NUMBER = re.compile(r"\d+(?:[.,]\d{1,2})?")
_ASSIGNMENT = re.compile(r"=\s*(?=[{\[])")


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._script_type: str | None = None
        self._buf: list[str] = []
        self.json_blocks: list[str] = []  # whole-JSON scripts and attributes
        self.inline_scripts: list[str] = []  # JS that may assign JSON

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for _, value in attrs:
            if value and value.lstrip()[:1] in "{[":
                self.json_blocks.append(value)
        if tag == "script":
            self._script_type = (dict(attrs).get("type") or "").strip().lower()
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._script_type is not None:
            text = "".join(self._buf)
            if self._script_type == "application/json":
                self.json_blocks.append(text)
            elif self._script_type in ("", "text/javascript", "module"):
                self.inline_scripts.append(text)
            self._script_type = None

    def handle_data(self, data: str) -> None:
        if self._script_type is not None:
            self._buf.append(data)


def _json_values(collector: _Collector) -> Iterator[Any]:
    for block in collector.json_blocks:
        try:
            yield json.loads(block)
        except json.JSONDecodeError:
            continue
    decoder = json.JSONDecoder()
    for script in collector.inline_scripts:
        for m in _ASSIGNMENT.finditer(script):
            try:
                value, _ = decoder.raw_decode(script, m.end())
            except json.JSONDecodeError:
                continue
            yield value


def _walk(node: Any) -> Iterator[dict]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = _NUMBER.search(value.replace(" ", "").replace(" ", ""))
        return float(m.group().replace(",", ".")) if m else None
    if isinstance(value, dict):
        for key in ("value", "amount", "price", "current", "gross"):
            if key in value:
                return _num(value[key])
    return None


def _first(node: dict, keys: tuple[str, ...]) -> Any:
    for key in keys:
        if node.get(key) not in (None, "", [], {}):
            return node[key]
    return None


def _price_fields(node: dict) -> tuple[float | None, float | None, dict]:
    """Return (price, old price, object holding them)."""
    # "value"/"amount" only count inside a price object, not on the product itself
    # (a {"name": ..., "value": ...} pair is usually a filter or an attribute).
    # Nested price objects first: {"price": {"value": 9.99, "oldPrice": 12.99}} keeps both there.
    holders = [(node[k], PRICE_KEYS) for k in PRICE_CONTAINERS if isinstance(node.get(k), dict)]
    holders.append((node, PRICE_KEYS[:-2]))
    for holder, keys in holders:
        price = _num(_first(holder, keys))
        if price is not None:
            return price, _num(_first(holder, OLD_PRICE_KEYS)), holder
    return None, None, node


def _date(value: Any) -> str | None:
    if not value or not isinstance(value, str):
        return None
    m = re.match(r"\d{4}-\d{2}-\d{2}", value)
    return m.group() if m else None


def _offer_from(node: dict, url: str) -> Offer | None:
    name = node.get(_first_key(node, NAME_KEYS) or "")
    if not isinstance(name, str) or len(name.strip()) < 3:
        return None
    price, old, holder = _price_fields(node)
    if price is None or not 0 < price < 100_000:
        return None
    if old is not None and old <= price:
        old = None
    return Offer(
        url=url,
        name=" ".join(name.split()),
        price=price,
        regular_price=old,
        valid_from=_date(_first(holder, FROM_KEYS) or _first(node, FROM_KEYS)),
        valid_until=_date(_first(holder, UNTIL_KEYS) or _first(node, UNTIL_KEYS)),
    )


def _first_key(node: dict, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if isinstance(node.get(key), str) and node[key].strip():
            return key
    return None


def parse(html: str, url: str) -> list[Offer]:
    results: list[Offer] = []
    seen: set[tuple[str, float]] = set()

    def add(offer: Offer) -> None:
        key = (offer.name.lower(), offer.price)
        if key not in seen:
            seen.add(key)
            offer.url = url
            results.append(offer)

    for offer in jsonld.parse(html, url):
        add(offer)

    collector = _Collector()
    collector.feed(html)
    for value in _json_values(collector):
        for node in _walk(value):
            offer = _offer_from(node, url)
            if offer is not None:
                add(offer)
    return results
