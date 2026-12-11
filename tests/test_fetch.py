import io
import unittest
import urllib.error
from unittest import mock

from koszyk.fetch import Fetcher

ROBOTS = b"User-agent: *\nDisallow: /konto\n\nUser-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n"


class _Resp(io.BytesIO):
    headers = mock.Mock(get_content_charset=lambda: "utf-8")


class RobotsTest(unittest.TestCase):
    def _fetcher(self, side_effect):
        f = Fetcher("koszyk/0.1 (prywatny tracker cen)", delay_s=0)
        patcher = mock.patch("koszyk.fetch.urllib.request.urlopen", side_effect=side_effect)
        self.urlopen = patcher.start()
        self.addCleanup(patcher.stop)
        return f

    def test_robots_fetched_with_own_user_agent(self):
        f = self._fetcher(lambda req, timeout: _Resp(ROBOTS))
        self.assertTrue(f.allowed("https://s.example/rss/wszystkie"))
        self.assertFalse(f.allowed("https://s.example/konto/ustawienia"))
        req = self.urlopen.call_args.args[0]
        self.assertEqual(req.full_url, "https://s.example/robots.txt")
        self.assertEqual(req.get_header("User-agent"), "koszyk/0.1 (prywatny tracker cen)")

    def _http_error(self, code):
        def raise_(req, timeout):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
        return raise_

    def test_missing_robots_allows(self):
        self.assertTrue(self._fetcher(self._http_error(404)).allowed("https://s.example/a"))

    def test_forbidden_robots_disallows(self):
        self.assertFalse(self._fetcher(self._http_error(403)).allowed("https://s.example/a"))

    def test_unreachable_robots_allows(self):
        def fail(req, timeout):
            raise urllib.error.URLError("dns")
        self.assertTrue(self._fetcher(fail).allowed("https://s.example/a"))


if __name__ == "__main__":
    unittest.main()
