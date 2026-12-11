"""Command line: `koszyk sprawdz`, `koszyk raport`, `koszyk gazetki`, `koszyk okazje`, `koszyk historia URL`."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone

from . import config as config_mod
from .fetch import Fetcher
from .parsers import PARSERS
from .models import now_iso
from .pepper import parse_feed
from .report import as_json, as_text, find_drops, format_deal, format_leaflet_offer
from .szukaj import matcher, normalize
from .storage import Storage


def _fetch_and_save(cfg: config_mod.Settings, products: list[config_mod.Product], store: Storage) -> tuple[int, int]:
    """Fetch each page, parse it and save the offers. Returns (saved, errors)."""
    fetcher = Fetcher(cfg.user_agent, delay_s=cfg.delay_s)
    saved = errors = 0
    for product in products:
        parse = PARSERS.get(product.parser)
        if parse is None:
            print(f"! nieznany parser '{product.parser}' dla {product.url}", file=sys.stderr)
            errors += 1
            continue
        try:
            html = fetcher.get(product.url)
        except Exception as exc:  # network, robots.txt, HTTP errors
            print(f"! {product.url}: {exc}", file=sys.stderr)
            errors += 1
            continue
        offers = parse(html, product.url)
        if not offers:
            print(f"? brak cen na stronie (parser {product.parser}): {product.url}", file=sys.stderr)
            continue
        stamp = now_iso()  # one timestamp per page, so a page's offers form one snapshot
        for o in offers:
            o.source, o.category, o.fetched_at = product.source, product.category, stamp
        saved += store.save(offers)
    return saved, errors


def cmd_check(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    products = [p for p in cfg.products if not args.kategoria or p.category in args.kategoria]
    store = Storage(cfg.database)
    saved, errors = _fetch_and_save(cfg, products, store)
    store.close()
    print(f"Zapisano {saved} cen, błędów: {errors}.")
    return 1 if errors and not saved else 0


def cmd_leaflets(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    leaflets = [p for p in cfg.leaflets if not args.sklep or p.source.lower() in {s.lower() for s in args.sklep}]
    store = Storage(cfg.database)
    errors = 0
    if not args.z_bazy:
        if not leaflets:
            print("Brak stron w sekcji [[gazetki]] w config.toml.", file=sys.stderr)
        saved, errors = _fetch_and_save(cfg, leaflets, store)
        print(f"Pobrano {saved} ofert z {len(leaflets)} stron, błędów: {errors}.\n", file=sys.stderr)

    urls = {p.url for p in leaflets}
    match = matcher(args.szukaj if args.szukaj else cfg.search)
    today = date.today().isoformat()
    found = []
    for o in store.latest_snapshot(config_mod.LEAFLET_CATEGORY):
        if o.url not in urls or (o.valid_until and o.valid_until < today):
            continue
        if match(o.name) is not None:
            found.append(o)
    store.close()

    found.sort(key=lambda o: (normalize(o.name), o.price))
    if args.json:
        print(json.dumps([asdict(o) for o in found], ensure_ascii=False, indent=2))
    elif not found:
        print("Nic nie pasuje do szukanych fraz.")
    else:
        print("\n".join(format_leaflet_offer(o) for o in found))
    return 1 if errors and not found else 0


def cmd_deals(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    store = Storage(cfg.database)
    errors = 0
    if not args.z_bazy:
        fetcher = Fetcher(cfg.user_agent, delay_s=cfg.delay_s)
        new = 0
        for feed in cfg.feeds:
            try:
                new += store.save_deals(parse_feed(fetcher.get(feed), feed))
            except Exception as exc:  # network, robots.txt, HTTP, broken XML
                print(f"! {feed}: {exc}", file=sys.stderr)
                errors += 1
        print(f"Nowych okazji: {new}, błędów: {errors}.\n", file=sys.stderr)

    since = (datetime.now(timezone.utc) - timedelta(days=args.dni)).replace(microsecond=0).isoformat()
    match = matcher(args.szukaj if args.szukaj else cfg.search)
    shops = {normalize(s) for s in args.sklep or []}
    found = [
        d for d in store.deals_since(since)
        if match(d.title) is not None and (not shops or normalize(d.shop) in shops)
    ]
    store.close()

    if args.json:
        print(json.dumps([asdict(d) for d in found], ensure_ascii=False, indent=2))
    elif not found:
        print(f"Brak okazji z ostatnich {args.dni} dni pasujących do szukanych fraz.")
    else:
        print("\n".join(format_deal(d) for d in found))
    return 1 if errors and not found else 0


def cmd_report(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    store = Storage(cfg.database)
    threshold = args.prog if args.prog is not None else cfg.min_percent
    drops = find_drops(store, threshold, set(args.kategoria) if args.kategoria else None)
    store.close()
    print(as_json(drops) if args.json else as_text(drops))
    return 0


def cmd_history(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    store = Storage(cfg.database)
    for o in store.history(args.url, limit=args.ile):
        until = f"  (do {o.valid_until})" if o.valid_until else ""
        print(f"{o.fetched_at}  {o.price:.2f} {o.currency}  {o.name}{until}")
    store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="koszyk", description="Prywatny tracker cen produktów.")
    ap.add_argument("-c", "--config", default="config.toml", help="plik konfiguracji (domyślnie config.toml)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("sprawdz", help="pobierz aktualne ceny i zapisz je w bazie")
    p.add_argument("-k", "--kategoria", action="append", help="tylko ta kategoria (można powtórzyć)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("raport", help="pokaż produkty, które potaniały")
    p.add_argument("-k", "--kategoria", action="append", help="tylko ta kategoria (można powtórzyć)")
    p.add_argument("--prog", type=float, help="minimalna obniżka w %% (nadpisuje config)")
    p.add_argument("--json", action="store_true", help="wynik jako JSON")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("gazetki", help="pobierz oferty tygodnia sieci i pokaż pasujące produkty")
    p.add_argument("-s", "--szukaj", action="append",
                   help="szukana fraza, np. gin albo 'wódk*' (można powtórzyć; nadpisuje config)")
    p.add_argument("--sklep", action="append", help="tylko ta sieć (nazwa z config; można powtórzyć)")
    p.add_argument("--z-bazy", action="store_true", help="nie pobieraj, pokaż ostatnio zapisane oferty")
    p.add_argument("--json", action="store_true", help="wynik jako JSON")
    p.set_defaults(func=cmd_leaflets)

    p = sub.add_parser("okazje", help="okazje z kanałów RSS (domyślnie Pepper.pl) pasujące do szukanych fraz")
    p.add_argument("-s", "--szukaj", action="append",
                   help="szukana fraza, np. gin albo 'wódk*' (można powtórzyć; nadpisuje config)")
    p.add_argument("--sklep", action="append", help="tylko ten sklep, np. Biedronka (można powtórzyć)")
    p.add_argument("--dni", type=int, default=7, help="z ilu ostatnich dni (domyślnie 7)")
    p.add_argument("--z-bazy", action="store_true", help="nie pobieraj, pokaż zapisane okazje")
    p.add_argument("--json", action="store_true", help="wynik jako JSON")
    p.set_defaults(func=cmd_deals)

    p = sub.add_parser("historia", help="historia cen jednego produktu")
    p.add_argument("url")
    p.add_argument("--ile", type=int, default=30)
    p.set_defaults(func=cmd_history)

    args = ap.parse_args(argv)
    cfg = config_mod.load(args.config)
    return args.func(cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())
