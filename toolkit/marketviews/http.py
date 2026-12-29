"""One polite HTTP client: your own identity, a rate limit per host, robots.txt respected."""
from __future__ import annotations

import os
import re
import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT_VAR = "MARKETVIEWS_USER_AGENT"
_CONTACT = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}|https?://\S+")


class Refused(Exception):
    """An expected stop. The message says why; nothing was stored."""


class Client:
    def __init__(self, user_agent: str | None = None, *, min_interval: float = 1.0,
                 session=None, clock=time.monotonic, sleep=time.sleep, robots: bool = True):
        self.user_agent = user_agent or os.environ.get(USER_AGENT_VAR, "")
        if not _CONTACT.search(self.user_agent):
            raise Refused(f"set {USER_AGENT_VAR} to a name and a contact (e-mail or web page); "
                          "every publisher deserves to know who is asking")
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": self.user_agent})
        self.min_interval, self.clock, self.sleep = min_interval, clock, sleep
        self.robots = robots
        self._next: dict[str, float] = {}
        self._rules: dict[str, RobotFileParser] = {}

    def _wait(self, host: str) -> None:
        now = self.clock()
        due = self._next.get(host, now)
        if due > now:
            self.sleep(due - now)
        self._next[host] = max(now, due) + self.min_interval

    def _raw_get(self, url: str, **kw):
        self._wait(urlparse(url).netloc)
        return self.session.get(url, timeout=(10, 60), **kw)

    def allowed(self, url: str) -> bool:
        parts = urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._rules:
            rules = RobotFileParser()
            resp = self._raw_get(base + "/robots.txt")
            if resp.status_code == 200:
                rules.parse(resp.text.splitlines())
            elif 400 <= resp.status_code < 500 and resp.status_code not in (401, 403, 429):
                rules.allow_all = True   # no robots.txt: no rules
            else:
                rules.disallow_all = True   # refused or broken: do not guess
            self._rules[base] = rules
        return self._rules[base].can_fetch(self.user_agent, url)

    def check(self, url: str) -> None:
        if urlparse(url).scheme not in ("http", "https"):
            raise Refused(f"not a web address: {url}")
        if self.robots and not self.allowed(url):
            raise Refused(f"robots.txt does not allow {url}")

    def get(self, url: str, **kw):
        self.check(url)
        resp = self._raw_get(url, **kw)
        if resp.status_code != 200:
            resp.close()
            raise Refused(f"HTTP {resp.status_code} for {url}")
        return resp
