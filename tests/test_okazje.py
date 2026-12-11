import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from koszyk.cli import main
from koszyk.pepper import parse_feed, price_from_text

FIX = Path(__file__).parent / "fixtures"


class FeedParserTest(unittest.TestCase):
    def setUp(self):
        self.deals = {d.title: d for d in parse_feed((FIX / "okazje.rss").read_text(encoding="utf-8"), "f")}

    def test_merchant_metadata(self):
        d = self.deals["Whisky Jack Daniels 1l 79,99 zł przy zakupie 2 szt."]
        self.assertEqual((d.price, d.shop), (79.99, "Biedronka"))
        self.assertEqual(d.published, "2026-12-10T17:30:00+00:00")
        self.assertEqual(d.description, "Wymagana karta. Limit 2 sztuki dziennie.")

    def test_price_and_shop_from_text(self):
        d = self.deals["Gin London Dry 0,7 l za 39,99 zł w Lidlu"]
        self.assertEqual(d.price, 39.99)
        self.assertEqual(d.shop, "Lidl")  # from "Lidl Plus" in the description
        self.assertEqual(self.deals["Słuchawki bezprzewodowe 1 299 zł"].price, 1299.0)
        self.assertIsNone(self.deals["Ginger ale 6 x 0,33 l"].price)
        self.assertEqual(self.deals["Ginger ale 6 x 0,33 l"].guid, "https://okazje.example/promocje/ginger-4")

    def test_atom(self):
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Rum 0,7 l 49 zł</title>'
                '<link href="https://x.example/1"/><id>1</id><updated>2026-12-11T10:00:00Z</updated></entry></feed>')
        (d,) = parse_feed(atom)
        self.assertEqual((d.title, d.link, d.price, d.published), ("Rum 0,7 l 49 zł", "https://x.example/1", 49.0,
                                                                   "2026-12-11T10:00:00Z"))

    def test_price_regex(self):
        self.assertEqual(price_from_text("za 5zł"), 5.0)
        self.assertIsNone(price_from_text("0,7 l"))


class DealsCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.cfg = d / "config.toml"
        self.cfg.write_text(
            f'[ustawienia]\nbaza = "{(d / "c.db").as_posix()}"\nopoznienie_s = 0\n'
            'szukaj = ["whisk*", "wódk*", "gin", "rum"]\n\n'
            f'[okazje]\nkanaly = ["{(FIX / "okazje.rss").as_uri()}"]\n',
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["-c", str(self.cfg), "okazje", "--dni", "100000", *args])
        return code, out.getvalue(), err.getvalue()

    def test_fetch_filter_and_dedupe(self):
        code, out, err = self._run("--json")
        self.assertEqual(code, 0)
        self.assertIn("Nowych okazji: 4", err)
        titles = [d["title"] for d in json.loads(out)]
        self.assertEqual(titles, ["Gin London Dry 0,7 l za 39,99 zł w Lidlu",
                                  "Whisky Jack Daniels 1l 79,99 zł przy zakupie 2 szt."])
        _, _, err = self._run()
        self.assertIn("Nowych okazji: 0", err)  # same items are not stored twice

    def test_shop_filter_from_db(self):
        self._run()
        _, out, _ = self._run("--z-bazy", "--sklep", "biedronka")
        self.assertIn("Jack Daniels", out)
        self.assertIn("79,99 zł", out)
        self.assertNotIn("Gin", out)

    def test_recent_window(self):
        self._run()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            main(["-c", str(self.cfg), "okazje", "--z-bazy", "--dni", "0"])
        self.assertIn("Brak okazji", out.getvalue())


if __name__ == "__main__":
    unittest.main()
