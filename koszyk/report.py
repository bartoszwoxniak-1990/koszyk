"""Find price drops and format them."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from statistics import median

from .config import LEAFLET_CATEGORY
from .models import Offer
from .pepper import Deal
from .storage import Storage


@dataclass
class Drop:
    offer: Offer
    reference_price: float  # what we compare against
    reference: str  # "cena regularna" (stated by shop) or "mediana historii"
    percent: float


def find_drops(storage: Storage, min_percent: float = 10.0, categories: set[str] | None = None) -> list[Drop]:
    drops: list[Drop] = []
    for offer in storage.latest_per_product():
        if categories and offer.category not in categories:
            continue
        if offer.category == LEAFLET_CATEGORY and not categories:
            continue  # leaflet offers have their own command: `koszyk gazetki`

        # 1) The shop itself states a "was" price.
        if offer.discount_percent is not None and offer.discount_percent >= min_percent:
            drops.append(Drop(offer, offer.regular_price, "cena regularna", offer.discount_percent))
            continue

        # 2) Otherwise compare with the median of earlier observations.
        earlier = [o.price for o in storage.history(offer.url, offer.name)[1:]]
        if len(earlier) >= 3:
            ref = median(earlier)
            if ref > 0:
                pct = round((1 - offer.price / ref) * 100, 1)
                if pct >= min_percent:
                    drops.append(Drop(offer, ref, "mediana historii", pct))

    drops.sort(key=lambda d: d.percent, reverse=True)
    return drops


def _fmt_price(value: float, currency: str) -> str:
    return f"{value:.2f}".replace(".", ",") + f" {'zł' if currency == 'PLN' else currency}"


def as_text(drops: list[Drop]) -> str:
    if not drops:
        return "Brak obniżek powyżej progu."
    lines = []
    for d in drops:
        o = d.offer
        until = f", do {o.valid_until}" if o.valid_until else ""
        where = f" [{o.source}]" if o.source else ""
        lines.append(
            f"-{d.percent:g}%  {o.name}{where}\n"
            f"      {_fmt_price(o.price, o.currency)} (było {_fmt_price(d.reference_price, o.currency)},"
            f" wg: {d.reference}{until})\n"
            f"      {o.url}"
        )
    return "\n".join(lines)


def as_json(drops: list[Drop]) -> str:
    return json.dumps(
        [{**asdict(d.offer), "reference_price": d.reference_price, "reference": d.reference, "percent": d.percent} for d in drops],
        ensure_ascii=False,
        indent=2,
    )


def format_leaflet_offer(o: Offer) -> str:
    price = _fmt_price(o.price, o.currency)
    if o.regular_price:
        price += f" (było {_fmt_price(o.regular_price, o.currency)}, -{o.discount_percent:g}%)".replace(".", ",")
    dates = ""
    if o.valid_from or o.valid_until:
        dates = f"  {o.valid_from or '…'} – {o.valid_until or '…'}"
    return f"{price:<38} {o.source:<10} {o.name}{dates}"


def format_deal(d: Deal) -> str:
    when = d.published[:10] if d.published else "          "
    price = _fmt_price(d.price, "PLN") if d.price is not None else "?"
    return f"{when}  {price:>11}  {d.shop or '-':<10} {d.title}\n{'':<36}{d.link}"
