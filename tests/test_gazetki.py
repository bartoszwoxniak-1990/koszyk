import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from koszyk.cli import main
from koszyk.parsers import promo
from koszyk.szukaj import matcher

FIX = Path(__file__).parent / "fixtures"
ALCOHOL = ["whisk*", "wódk*", "gin", "rum"]


class PromoParserTest(unittest.TestCase):
    def test_next_data_page(self):
        html = (FIX / "gazetka_next.html").read_text(encoding="utf-8")
        offers = {o.name: o for o in promo.parse(html, "https://siec.example/oferta")}
        # The duplicate whisky is collapsed; the {"name", "value"} filter is ignored.
        self.assertEqual(len(offers), 4)
        self.assertNotIn("Kolor", offers)

        whisky = offers["Whisky Szkocka Blended 0,7 l"]
        self.assertEqual((whisky.price, whisky.regular_price), (59.99, 74.99))
        self.assertEqual(whisky.url, "https://siec.example/oferta")

        vodka = offers["Wódka Czysta 0,5 l"]
        self.assertEqual((vodka.price, vodka.regular_price), (24.99, 29.99))
        self.assertEqual(vodka.valid_until, "2026-12-14")
        self.assertEqual(offers["Herbata rumiankowa 20 tb."].price, 5.99)

    def test_inline_script_assignment(self):
        html = (FIX / "gazetka_inline.html").read_text(encoding="utf-8")
        offers = {o.name: o for o in promo.parse(html, "u")}
        gin = offers["Gin London Dry 0,7 l"]
        self.assertEqual((gin.price, gin.regular_price), (49.99, 64.99))
        self.assertEqual((gin.valid_from, gin.valid_until), ("2026-12-11", "2026-12-24"))
        self.assertEqual(offers["Rum Złoty 0,7 l"].price, 44.99)
        self.assertIsNone(offers["Piwo Jasne 0,5 l"].regular_price)  # "old" price not higher

    def test_page_without_data(self):
        self.assertEqual(promo.parse("<html><script>var a = 1;</script></html>", "u"), [])


class SearchTest(unittest.TestCase):
    def test_alcohol_phrases(self):
        match = matcher(ALCOHOL)
        self.assertEqual(match("WÓDKA Czysta 0,5 l"), "wódk*")
        self.assertEqual(match("Wodki smakowe"), "wódk*")
        self.assertEqual(match("Whiskey irlandzka"), "whisk*")
        self.assertEqual(match("Gin London Dry"), "gin")
        self.assertEqual(match("Rum złoty"), "rum")
        self.assertIsNone(match("Ginger ale"))
        self.assertIsNone(match("Herbata rumiankowa"))

    def test_phrase_of_two_words_and_empty_list(self):
        self.assertEqual(matcher(["jack daniel*"])("Whiskey Jack Daniel's 0,7 l"), "jack daniel*")
        self.assertEqual(matcher([])("cokolwiek"), "")


class LeafletCommandTest(unittest.TestCase):
    def _run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["-c", str(self.cfg), *args])
        return code, out.getvalue()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.cfg = d / "config.toml"
        self.cfg.write_text(
            f'[ustawienia]\nbaza = "{(d / "c.db").as_posix()}"\nopoznienie_s = 0\n'
            f'szukaj = {json.dumps(ALCOHOL, ensure_ascii=False)}\n\n'
            f'[[gazetki]]\nurl = "{(FIX / "gazetka_next.html").as_uri()}"\nsklep = "Siec A"\n\n'
            f'[[gazetki]]\nurl = "{(FIX / "gazetka_inline.html").as_uri()}"\nsklep = "Siec B"\n',
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_and_filter(self):
        code, out = self._run("gazetki", "--json")
        self.assertEqual(code, 0)
        names = sorted(o["name"] for o in json.loads(out))
        # Promotions ending before today are hidden, so only check the alcohol filter
        # on what has no end date or ends in the future relative to the fixture dates.
        for name in names:
            self.assertNotIn("Ginger", name)
            self.assertNotIn("Herbata", name)
            self.assertNotIn("Piwo", name)
        self.assertIn("Rum Złoty 0,7 l", names)  # no end date: always shown

    def test_from_db_with_search_override_and_shop_filter(self):
        self._run("gazetki")
        code, out = self._run("gazetki", "--z-bazy", "-s", "piwo", "--sklep", "siec b")
        self.assertEqual(code, 0)
        self.assertIn("Piwo Jasne 0,5 l", out)
        self.assertIn("2,99 zł", out)
        self.assertNotIn("Gin", out)

    def test_leaflets_stay_out_of_report(self):
        self._run("gazetki")
        _, out = self._run("raport", "--prog", "0")
        self.assertEqual(out.strip(), "Brak obniżek powyżej progu.")


if __name__ == "__main__":
    unittest.main()
