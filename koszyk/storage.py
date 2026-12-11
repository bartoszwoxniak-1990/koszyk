"""SQLite price history."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Offer, now_iso
from .pepper import Deal

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    id            INTEGER PRIMARY KEY,
    url           TEXT NOT NULL,
    name          TEXT NOT NULL,
    source        TEXT NOT NULL DEFAULT '',
    category      TEXT NOT NULL DEFAULT '',
    price         REAL NOT NULL,
    currency      TEXT NOT NULL DEFAULT 'PLN',
    regular_price REAL,
    valid_from    TEXT,
    valid_until   TEXT,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_prices_url_time ON prices(url, fetched_at);
CREATE TABLE IF NOT EXISTS deals (
    guid        TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    link        TEXT NOT NULL,
    published   TEXT NOT NULL DEFAULT '',
    price       REAL,
    shop        TEXT NOT NULL DEFAULT '',
    feed        TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    first_seen  TEXT NOT NULL
);
"""

COLUMNS = (
    "url", "name", "source", "category", "price", "currency",
    "regular_price", "valid_from", "valid_until", "fetched_at",
)


class Storage:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def save(self, offers: list[Offer]) -> int:
        rows = [tuple(getattr(o, c) for c in COLUMNS) for o in offers]
        self.db.executemany(
            f"INSERT INTO prices ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
            rows,
        )
        self.db.commit()
        return len(rows)

    def latest_per_product(self) -> list[Offer]:
        rows = self.db.execute(
            """
            SELECT p.* FROM prices p
            JOIN (SELECT url, name, MAX(fetched_at) AS t FROM prices GROUP BY url, name) last
              ON p.url = last.url AND p.name = last.name AND p.fetched_at = last.t
            ORDER BY p.category, p.name
            """
        ).fetchall()
        return [_to_offer(r) for r in rows]

    def history(self, url: str, name: str | None = None, limit: int = 60) -> list[Offer]:
        sql = "SELECT * FROM prices WHERE url = ?"
        args: list = [url]
        if name is not None:
            sql += " AND name = ?"
            args.append(name)
        sql += " ORDER BY fetched_at DESC LIMIT ?"
        args.append(limit)
        return [_to_offer(r) for r in self.db.execute(sql, args).fetchall()]

    def latest_snapshot(self, category: str) -> list[Offer]:
        """Everything saved by the most recent fetch of each page in a category."""
        rows = self.db.execute(
            """
            SELECT p.* FROM prices p
            JOIN (SELECT url, MAX(fetched_at) AS t FROM prices WHERE category = ? GROUP BY url) last
              ON p.url = last.url AND p.fetched_at = last.t
            WHERE p.category = ?
            ORDER BY p.price
            """,
            (category, category),
        ).fetchall()
        return [_to_offer(r) for r in rows]

    def save_deals(self, deals: list[Deal]) -> int:
        """Insert deals not seen before (by guid). Returns how many were new."""
        before = self.db.total_changes
        seen = now_iso()
        self.db.executemany(
            "INSERT OR IGNORE INTO deals (guid, title, link, published, price, shop, feed, description, first_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(d.guid, d.title, d.link, d.published, d.price, d.shop, d.feed, d.description, seen) for d in deals],
        )
        self.db.commit()
        return self.db.total_changes - before

    def deals_since(self, iso_time: str) -> list[Deal]:
        rows = self.db.execute(
            "SELECT * FROM deals WHERE COALESCE(NULLIF(published, ''), first_seen) >= ?"
            " ORDER BY COALESCE(NULLIF(published, ''), first_seen) DESC",
            (iso_time,),
        ).fetchall()
        return [Deal(**{k: r[k] for k in r.keys() if k != "first_seen"}) for r in rows]

    def close(self) -> None:
        self.db.close()


def _to_offer(row: sqlite3.Row) -> Offer:
    return Offer(**{c: row[c] for c in COLUMNS})
