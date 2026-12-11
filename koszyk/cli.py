"""Command line: `koszyk sprawdz`, `koszyk raport`, `koszyk historia URL`."""

from __future__ import annotations

import argparse
import sys

from . import config as config_mod
from .fetch import Fetcher
from .parsers import PARSERS
from .report import as_json, as_text, find_drops
from .storage import Storage


def cmd_check(cfg: config_mod.Settings, args: argparse.Namespace) -> int:
    fetcher = Fetcher(cfg.user_agent, delay_s=cfg.delay_s)
    store = Storage(cfg.database)
    saved = errors = 0
    for product in cfg.products:
        if args.kategoria and product.category not in args.kategoria:
            continue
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
            print(f"? brak ceny na stronie (parser {product.parser}): {product.url}", file=sys.stderr)
            continue
        for o in offers:
            o.source, o.category = product.source, product.category
        saved += store.save(offers)
    store.close()
    print(f"Zapisano {saved} cen, błędów: {errors}.")
    return 1 if errors and not saved else 0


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

    p = sub.add_parser("historia", help="historia cen jednego produktu")
    p.add_argument("url")
    p.add_argument("--ile", type=int, default=30)
    p.set_defaults(func=cmd_history)

    args = ap.parse_args(argv)
    cfg = config_mod.load(args.config)
    return args.func(cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())
