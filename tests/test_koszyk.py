import tempfile
import unittest
from pathlib import Path

from koszyk.cli import main
from koszyk.models import Offer
from koszyk.parsers import jsonld
from koszyk.report import as_text, find_drops
from koszyk.storage import Storage

FIX = Path(__file__).parent / "fixtures"


class JsonLdTest(unittest.TestCase):
    def test_graph_with_strikethrough_price(self):
        html = (FIX / "produkt_graph.html").read_text(encoding="utf-8")
        offers = jsonld.parse(html, "https://sklep.example/kawa")
        self.assertEqual(len(offers), 1)
        o = offers[0]
        self.assertEqual(o.name, "Kawa ziarnista 1 kg")
        self.assertEqual(o.price, 49.99)
        self.assertEqual(o.regular_price, 64.99)
        self.assertEqual(o.valid_from, "2026-12-09")
        self.assertEqual(o.valid_until, "2026-12-15")
        self.assertEqual(o.discount_percent, 23.1)
        self.assertEqual(o.url, "https://sklep.example/kawa")

    def test_aggregate_offer_and_type_list(self):
        html = (FIX / "produkt_aggregate.html").read_text(encoding="utf-8")
        offers = jsonld.parse(html, "https://sklep.example/oliwa")
        self.assertEqual([(o.name, o.price) for o in offers], [("Oliwa 500 ml", 27.5)])

    def test_page_without_jsonld(self):
        self.assertEqual(jsonld.parse("<html><body>nic</body></html>", "u"), [])


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _add(self, url, price, day, regular=None, category="kawa"):
        self.store.save([Offer(url=url, name=url, price=price, regular_price=regular,
                               category=category, fetched_at=f"2026-12-{day:02d}T07:00:00+00:00")])

    def test_drop_against_history_median(self):
        for day, price in [(1, 20.0), (2, 20.0), (3, 21.0), (4, 15.0)]:
            self._add("a", price, day)
        drops = find_drops(self.store, 10)
        self.assertEqual(len(drops), 1)
        self.assertEqual(drops[0].reference, "mediana historii")
        self.assertEqual(drops[0].percent, 25.0)

    def test_no_drop_with_short_history(self):
        self._add("b", 20.0, 1)
        self._add("b", 10.0, 2)
        self.assertEqual(find_drops(self.store, 10), [])

    def test_stated_regular_price_and_category_filter(self):
        self._add("c", 8.0, 1, regular=10.0, category="chemia")
        self.assertEqual(len(find_drops(self.store, 10)), 1)
        self.assertEqual(find_drops(self.store, 10, {"kawa"}), [])
        self.assertEqual(find_drops(self.store, 25), [])
        self.assertIn("8,00 zł", as_text(find_drops(self.store, 10)))


class CliTest(unittest.TestCase):
    def test_report_on_empty_db(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "config.toml"
            db = (Path(d) / "c.db").as_posix()
            cfg.write_text(f'[ustawienia]\nbaza = "{db}"\n', encoding="utf-8")
            self.assertEqual(main(["-c", str(cfg), "raport"]), 0)


if __name__ == "__main__":
    unittest.main()
