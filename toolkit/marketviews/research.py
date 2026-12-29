"""Download published bank research.

Each bank in config/banks.yaml lists one or more routes, tried in order until one gives links:

    html      links on a page
    rss       an RSS or Atom feed
    sitemap   a sitemap, or an index of sitemaps; newest first where it states dates
    json      any address inside a JSON answer
    browser   a page that builds its list with JavaScript (needs playwright, see browser.py)
    direct    the address is the report itself

`link_pattern` (a regular expression) says which links are research. On a bank, `pdf_pattern` also
downloads the PDFs that an article page links to, and `render` opens each article in the browser
because the plain page is an empty shell.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from .http import Refused

MAX_SITEMAPS = 6


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.handle_endtag("a")
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href.strip(), " ".join(" ".join(self._text).split())))
            self._href = None


def links(html: str, base_url: str) -> list[tuple[str, str]]:
    """(absolute address, link text) for every web link, first mention kept."""
    p = _Links()
    p.feed(html)
    p.close()
    out: dict[str, str] = {}
    for href, text in p.links:
        url = urljoin(base_url, href).split("#")[0]
        if urlparse(url).scheme in ("http", "https"):
            out[url] = out.get(url) or text
    return list(out.items())


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed(xml: str) -> list[tuple[str, str, str]]:
    """(address, title, date) from RSS, Atom, a sitemap or a sitemap index."""
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise Refused("the feed declares its own entities")
    out = []
    for node in ET.fromstring(xml.encode("utf-8")).iter():
        if _local(node.tag) in ("item", "entry", "url", "sitemap"):
            got = {}
            for c in node:
                name, text = _local(c.tag), " ".join((c.text or "").split())
                if name in ("link", "loc") and "url" not in got and c.get("rel", "alternate") == "alternate":
                    got["url"] = (c.get("href") or text).strip()
                elif name == "title":
                    got["title"] = text
                elif name in ("lastmod", "updated", "published", "pubdate"):
                    got.setdefault("date", text)
            if got.get("url"):
                out.append((got["url"], got.get("title", ""), got.get("date", "")))
    return out


def json_links(data, base_url: str) -> list[tuple[str, str]]:
    """Every string that is an address or a path, with the title that stands next to it."""
    out: dict[str, str] = {}

    def walk(x, title=""):
        if isinstance(x, dict):
            t = x.get("title") or x.get("Title") or x.get("headline") or title
            t = t.get("rendered", "") if isinstance(t, dict) else t
            for v in x.values():
                walk(v, t if isinstance(t, str) else title)
        elif isinstance(x, list):
            for v in x:
                walk(v, title)
        elif isinstance(x, str) and re.match(r"(https?:/)?/[^\s<>]+$", x):
            out.setdefault(urljoin(base_url, x), title)

    walk(data)
    return list(out.items())


def json_records(data, template: str) -> list[tuple[str, str]]:
    """The template filled from every record that has its fields: '.../{PublicationId}'."""
    fields = re.findall(r"{(\w+)}", template)
    out: dict[str, str] = {}

    def walk(x):
        if isinstance(x, dict):
            if all(isinstance(x.get(f), (str, int)) for f in fields):
                title = x.get("title") or x.get("Title") or ""
                title = title.get("rendered", "") if isinstance(title, dict) else title
                out.setdefault(template.format(**{f: x[f] for f in fields}), title)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(data)
    return list(out.items())


def _text(resp) -> str:
    return resp.content.decode("utf-8-sig", "replace")


def _sitemap(client, url: str, pattern, depth: int = 0) -> list[tuple[str, str, str]]:
    rows = parse_feed(_text(client.get(url)))
    if depth or not any(urlparse(u).path.endswith((".xml", ".xml.gz")) for u, _, _ in rows):
        return rows
    maps = sorted((r for r in rows if urlparse(r[0]).path.endswith(".xml")), key=lambda r: r[2], reverse=True)
    out = []
    for u, _, _ in maps[:MAX_SITEMAPS]:
        out += _sitemap(client, u, pattern, 1)
    return out


def discover(client, route: dict, browser=None) -> list[tuple[str, str]]:
    """The research links one route gives, in the order in which to download them."""
    url, method = route["url"], route["method"]
    want = re.compile(route.get("link_pattern", ""))
    if method == "direct":
        return [(url, "")]
    if method == "html":
        page = client.get(url)
        found = links(page.text, page.url)
    elif method == "browser":
        if browser is None:
            raise Refused("this route needs a browser: pip install playwright, then use --browser")
        client.check(url)
        found = links(*browser(url))
    elif method == "json":
        data = json.loads(_text(client.get(url)))
        found = json_records(data, route["item_url"]) if route.get("item_url") else json_links(data, url)
    elif method in ("rss", "sitemap"):
        rows = _sitemap(client, url, want) if method == "sitemap" else parse_feed(_text(client.get(url)))
        if method == "sitemap":
            rows.sort(key=lambda r: r[2], reverse=True)
        found = [(u, t) for u, t, _ in rows]
    else:
        raise Refused(f"unknown method {method!r}")
    keep = [(u, t) for u, t in dict(found).items() if want.search(u) and u != url]
    if route.get("rewrite"):
        old, new = route["rewrite"]
        keep = list(dict((re.sub(old, new, u), t) for u, t in keep).items())
    return keep


def find(client, store, bank_id: str, bank: dict, browser=None) -> list[tuple[str, str]]:
    """The first route that gives links wins. A route that gives none is logged, not ignored."""
    for route in bank["routes"]:
        try:
            found = discover(client, route, browser)
        except (Refused, ValueError, SyntaxError, OSError) as e:
            store.log(bank_id, route["url"], "route_failed", f"{route['method']}: {type(e).__name__}: {e}"[:300])
            continue
        if found:
            return found
        # A list that suddenly gives nothing is a broken rule, not a quiet week.
        store.log(bank_id, route["url"], "route_failed", f"{route['method']}: no link matches")
    return []


def fetch(client, store, bank_id: str, bank: dict, *, limit: int = 10, browser=None) -> list[str]:
    found = find(client, store, bank_id, bank, browser)
    if not found:
        return ["no_links"]
    if bank.get("render") and browser is None:
        return [store.log(bank_id, None, "needs_browser", "pip install playwright, then use --browser")]
    out = []
    pdfs = re.compile(bank["pdf_pattern"]) if bank.get("pdf_pattern") else None
    for url, title in found[:limit]:
        if store.seen(url):
            out.append("already_held")
            continue
        try:
            body = None
            if bank.get("render") and not urlparse(url).path.lower().endswith(".pdf"):
                client.check(url)
                body = browser(url)[0].encode("utf-8")
            out.append(store.fetch(client, url, bank_id=bank_id, title=title or None, body=body))
            path = store.path_of(url)
            if pdfs and path and path.suffix == ".html":
                page = links(path.read_text(encoding="utf-8", errors="replace"), url)
                for u, t in [x for x in page if pdfs.search(x[0]) and not store.seen(x[0])][:3]:
                    out.append(store.fetch(client, u, bank_id=bank_id, title=t or title or None))
        except (Refused, OSError) as e:
            out.append(store.log(bank_id, url, "refused", str(e)[:300]))
    return out
