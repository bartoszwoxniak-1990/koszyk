"""Polite page fetching: robots.txt check, fixed delay per host, clear User-Agent."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit


class Fetcher:
    def __init__(self, user_agent: str, delay_s: float = 5.0, timeout_s: float = 20.0) -> None:
        self.user_agent = user_agent
        self.delay_s = delay_s
        self.timeout_s = timeout_s
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            self._robots[base] = self._read_robots(base + "/robots.txt")
        return self._robots[base]

    def _read_robots(self, robots_url: str) -> urllib.robotparser.RobotFileParser | None:
        # Fetched with our own User-Agent: RobotFileParser.read() would send
        # "Python-urllib", which many sites block, and it then treats the whole
        # site as forbidden.
        rp = urllib.robotparser.RobotFileParser(robots_url)
        req = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                rp.parse(resp.read().decode(charset, errors="replace").splitlines())
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                rp.disallow_all = True  # the site refuses us outright
            else:
                rp.allow_all = True  # no robots.txt (404 etc.): no rules
        except Exception:
            return None  # robots.txt unreachable: treat as no rules
        return rp

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def get(self, url: str) -> str:
        if not self.allowed(url):
            raise PermissionError(f"robots.txt nie pozwala pobrać: {url}")

        host = urlsplit(url).netloc
        wait = self._last_hit.get(host, 0) + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)

        req = urllib.request.Request(
            url,
            headers={"User-Agent": self.user_agent, "Accept-Language": "pl,en;q=0.5"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.read().decode(charset, errors="replace")
        finally:
            self._last_hit[host] = time.monotonic()
