"""Read deals from RSS / Atom feeds (e.g. Pepper.pl, a deal community site).

A feed is the format a site publishes for readers and apps, so this needs no
page scraping. Each item becomes a Deal: title, link, date, price and shop.
Price and shop come from feed metadata when present (Pepper-style
<pepper:merchant name=".." price=".."/>), otherwise they are read from the title.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime

from .szukaj import normalize

DEFAULT_FEEDS = ["https://www.pepper.pl/rss/wszystkie"]

KNOWN_SHOPS = [
    "Biedronka", "Lidl", "Stokrotka", "Żabka", "Kaufland", "Auchan", "Carrefour",
    "Dino", "Netto", "Aldi", "Lewiatan", "Polomarket", "Intermarche", "Frisco",
    "Delikatesy Centrum", "Duży Ben", "Allegro", "Amazon",
]

_PRICE = re.compile(r"(\d{1,5}(?:[  ]\d{3})*(?:[.,]\d{1,2})?)\s*(?:zł|zl|pln)\b", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")


@dataclass
class Deal:
    guid: str
    title: str
    link: str
    published: str  # ISO 8601, UTC
    price: float | None = None
    shop: str = ""
    feed: str = ""
    description: str = ""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child(item: ET.Element, name: str) -> ET.Element | None:
    for el in item:
        if _local(el.tag) == name:
            return el
    return None


def _text(item: ET.Element, *names: str) -> str:
    for name in names:
        el = _child(item, name)
        if el is not None and (el.text or "").strip():
            return el.text.strip()
    return ""


def price_from_text(text: str) -> float | None:
    m = _PRICE.search(text)
    if not m:
        return None
    return float(m.group(1).replace(" ", "").replace(" ", "").replace(",", "."))


def shop_from_text(text: str) -> str:
    t = normalize(text)
    for shop in KNOWN_SHOPS:
        if re.search(r"\b" + re.escape(normalize(shop)) + r"\b", t):
            return shop
    return ""


def _date(value: str) -> str:
    if not value:
        return ""
    if re.match(r"\d{4}-\d{2}-\d{2}", value):  # Atom: already ISO
        return value
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (TypeError, ValueError):
        return ""


def parse_feed(xml_text: str, feed_url: str = "") -> list[Deal]:
    root = ET.fromstring(xml_text)
    items = [el for el in root.iter() if _local(el.tag) in ("item", "entry")]
    deals: list[Deal] = []
    for item in items:
        title = " ".join(_text(item, "title").split())
        link = _text(item, "link")
        if not link:  # Atom: <link href="..."/>
            el = _child(item, "link")
            link = el.get("href", "") if el is not None else ""
        if not title or not link:
            continue
        description = " ".join(_TAGS.sub(" ", _text(item, "description", "summary", "content")).split())

        price, shop = None, ""
        merchant = _child(item, "merchant")
        if merchant is not None:
            shop = merchant.get("name", "").strip()
            price = price_from_text(merchant.get("price", "") + " zł") if merchant.get("price") else None
        if price is None:
            price = price_from_text(title)
        if not shop:
            shop = shop_from_text(title) or shop_from_text(description)

        deals.append(
            Deal(
                guid=_text(item, "guid", "id") or link,
                title=title,
                link=link,
                published=_date(_text(item, "pubdate", "published", "updated")),
                price=price,
                shop=shop,
                feed=feed_url,
                description=description[:500],
            )
        )
    return deals
