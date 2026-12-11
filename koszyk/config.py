"""Load the TOML config (see config.example.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .pepper import DEFAULT_FEEDS


LEAFLET_CATEGORY = "gazetka"


@dataclass
class Product:
    url: str
    source: str = ""
    category: str = ""
    parser: str = "jsonld"


@dataclass
class Settings:
    user_agent: str = "koszyk/0.1 (prywatny tracker cen)"
    delay_s: float = 5.0
    min_percent: float = 10.0
    database: str = "dane/ceny.db"
    products: list[Product] = field(default_factory=list)
    leaflets: list[Product] = field(default_factory=list)  # [[gazetki]]: weekly offer pages
    search: list[str] = field(default_factory=list)  # [ustawienia] szukaj
    feeds: list[str] = field(default_factory=list)  # [okazje] kanaly


def load(path: str | Path) -> Settings:
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    s = raw.get("ustawienia", {})
    settings = Settings(
        user_agent=s.get("user_agent", Settings.user_agent),
        delay_s=float(s.get("opoznienie_s", Settings.delay_s)),
        min_percent=float(s.get("prog_procent", Settings.min_percent)),
        database=s.get("baza", Settings.database),
        search=[str(x) for x in s.get("szukaj", [])],
    )
    for p in raw.get("produkty", []):
        settings.products.append(
            Product(
                url=p["url"],
                source=p.get("sklep", ""),
                category=p.get("kategoria", ""),
                parser=p.get("parser", "jsonld"),
            )
        )
    settings.feeds = [str(u) for u in raw.get("okazje", {}).get("kanaly", DEFAULT_FEEDS)]
    for p in raw.get("gazetki", []):
        settings.leaflets.append(
            Product(
                url=p["url"],
                source=p.get("sklep", ""),
                category=LEAFLET_CATEGORY,
                parser=p.get("parser", "promo"),
            )
        )
    return settings
