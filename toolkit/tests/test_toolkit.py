"""Offline tests: a fake web, no network."""
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

from marketviews import classify, consensus, quotes, research, taxonomy, training
from marketviews.__main__ import fetch_all
from marketviews.http import Client, Refused
from marketviews.store import Store

ROOT = Path(__file__).resolve().parents[1]


class Reply:
    def __init__(self, body=b"", status=200, url="", kind="application/octet-stream"):
        self.content = self.body = body if isinstance(body, bytes) else body.encode()
        self.status_code, self.url, self.headers = status, url, {"Content-Type": kind}
        self.text = self.body.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.body)

    def iter_content(self, size):
        for i in range(0, len(self.body), size):
            yield self.body[i:i + size]

    def close(self):
        pass


class Web:
    """Pages by address; anything else is a 404."""

    def __init__(self, pages):
        self.pages, self.headers, self.asked = pages, {}, []

    def get(self, url, **_):
        self.asked.append(url)
        page = self.pages.get(url)
        if page is None:
            return Reply(status=404, url=url)
        return page if isinstance(page, Reply) else Reply(page, url=url)


def client(pages):
    return Client("Test suite test@example.com", session=Web(pages), sleep=lambda s: None)


class Case(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.store = Store(td.name)
        self.addCleanup(self.store.close)

    def docs(self):
        return [dict(r) for r in self.store.db.execute("SELECT * FROM documents")]


class Http(unittest.TestCase):
    def test_a_contact_is_required(self):
        with self.assertRaises(Refused):
            Client("just a name", session=Web({}))

    def test_robots_is_respected(self):
        c = client({"https://a.example/robots.txt": "User-agent: *\nDisallow: /private",
                    "https://a.example/private/x": "x", "https://a.example/open": "x"})
        c.get("https://a.example/open")
        with self.assertRaises(Refused):
            c.get("https://a.example/private/x")

    def test_a_broken_robots_file_is_not_permission(self):
        c = client({"https://a.example/robots.txt": Reply(status=503), "https://a.example/x": "x"})
        with self.assertRaises(Refused):
            c.get("https://a.example/x")


class Storing(Case):
    def fetch(self, body, bank="a"):
        return self.store.fetch(client({"https://a.example/f": body}), "https://a.example/f", bank_id=bank)

    def test_kept_once_and_never_for_two_banks(self):
        self.assertEqual(self.fetch(b"%PDF-1"), "stored")
        self.assertEqual(self.fetch(b"%PDF-1"), "already_held")
        self.assertEqual(self.fetch(b"%PDF-1", bank="b"), "held_by_other")
        self.assertEqual(len(self.docs()), 1)

    def test_a_wrong_file_leaves_nothing_behind(self):
        with self.assertRaises(Refused):
            self.fetch(b"PK not a document")
        self.assertEqual(self.docs(), [])
        self.assertEqual(list(self.root.glob(".part-*")), [])


class Research(Case):
    PAGE = '<a href="/outlook-2027.pdf"><b>Outlook</b> 2027</a><a href="/careers">Careers</a>'
    WEB = {"https://a.example/r": PAGE, "https://a.example/outlook-2027.pdf": b"%PDF-1"}

    def bank(self, method="html", url="https://a.example/r", pattern=r"\.pdf$", bank=None, **route):
        return {"name": "A", "url": url, **(bank or {}),
                "routes": [{"method": method, "url": url, "link_pattern": pattern, **route}]}

    def run_one(self, web, bank, **kw):
        return research.fetch(client(web), self.store, "a", bank, **kw)

    def logged(self):
        return [r["detail"] for r in self.store.db.execute("SELECT detail FROM fetch_log WHERE outcome = 'route_failed'")]

    def test_a_page_gives_its_reports_and_only_once(self):
        self.assertEqual(self.run_one(self.WEB, self.bank()), ["stored"])
        self.assertEqual(self.run_one(self.WEB, self.bank()), ["already_held"])
        d = self.docs()[0]
        self.assertEqual((d["bank_id"], d["title"], d["as_of_date"], d["doc_class"]), ("a", "Outlook 2027", None, None))

    def test_the_next_route_is_tried_and_the_failed_one_is_logged(self):
        bank = self.bank(url="https://a.example/gone")
        bank["routes"].append(self.bank()["routes"][0])
        self.assertEqual(self.run_one(self.WEB, bank), ["stored"])
        self.assertIn("404", self.logged()[0])

    def test_a_list_without_a_match_is_reported(self):
        self.assertEqual(self.run_one(self.WEB, self.bank(pattern="nothing")), ["no_links"])
        self.assertEqual(self.logged(), ["html: no link matches"])

    def test_feeds(self):
        rss = "<rss><channel><item><title>Outlook</title><link>https://a.example/o.pdf</link></item></channel></rss>"
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Outlook</title>'
                '<link href="https://a.example/o.pdf"/></entry></feed>')
        for xml in (rss, atom):
            self.assertEqual(research.parse_feed(xml), [("https://a.example/o.pdf", "Outlook", "")])
        with self.assertRaises(Refused):
            research.parse_feed('<!DOCTYPE x [<!ENTITY a "b">]><rss/>')

    def test_sitemap_index_newest_first_with_byte_order_mark(self):
        def page(*rows):
            return "\ufeff<urlset>" + "".join(f"<url><loc>https://a.example/{u}</loc><lastmod>{d}</lastmod></url>"
                                              for u, d in rows) + "</urlset>"
        web = {"https://a.example/s.xml": "<sitemapindex><sitemap><loc>https://a.example/1.xml</loc></sitemap></sitemapindex>",
               "https://a.example/1.xml": page(("old.pdf", "2025-01-01"), ("new.pdf", "2026-12-01"), ("x", "2026-12-02"))}
        got = research.discover(client(web), self.bank("sitemap", "https://a.example/s.xml")["routes"][0])
        self.assertEqual([u for u, _ in got], ["https://a.example/new.pdf", "https://a.example/old.pdf"])

    def test_json_by_address_and_by_record(self):
        data = json.dumps({"items": [{"Title": "Week ahead", "Id": 7, "path": "/week.pdf"}, {"Id": None}]})
        web = client({"https://a.example/j": data})
        route = self.bank("json", "https://a.example/j")["routes"][0]
        self.assertEqual(research.discover(web, route), [("https://a.example/week.pdf", "Week ahead")])
        route = {"method": "json", "url": "https://a.example/j", "item_url": "https://a.example/get?id={Id}"}
        self.assertEqual(research.discover(web, route), [("https://a.example/get?id=7", "Week ahead")])

    def test_rewrite_and_direct(self):
        route = self.bank(rewrite=["outlook-(\\d+)", "o\\1"])["routes"][0]
        self.assertEqual(research.discover(client(self.WEB), route)[0][0], "https://a.example/o2027.pdf")
        self.assertEqual(self.run_one(self.WEB, self.bank("direct", "https://a.example/outlook-2027.pdf")), ["stored"])

    def test_browser_pages_and_the_pdf_an_article_links_to(self):
        pages = {"https://a.example/r": '<a href="/article/1">Fed review</a>',
                 "https://a.example/article/1": '<html><a href="/fed.pdf">PDF</a></html>'}
        bank = self.bank("browser", pattern="/article/", bank={"render": True, "pdf_pattern": r"\.pdf$"})
        self.assertEqual(self.run_one({}, bank), ["no_links"])
        got = self.run_one({"https://a.example/fed.pdf": b"%PDF-1"}, bank, browser=lambda u: (pages[u], u))
        self.assertEqual(got, ["stored", "stored"])
        self.assertEqual({Path(d["path"]).suffix for d in self.docs()}, {".html", ".pdf"})

    def test_a_login_page_is_not_a_report(self):
        web = {**self.WEB, "https://a.example/outlook-2027.pdf": b"<html>please log in"}
        self.assertEqual(self.run_one(web, self.bank()), ["refused"])
        self.assertEqual(self.docs(), [])

    def test_one_broken_bank_does_not_stop_the_others(self):
        banks = {"gone": self.bank(url="https://b.example/r"), "shut": self.bank(bank={"enabled": False}), "a": self.bank()}
        self.assertEqual(dict(fetch_all(client(self.WEB), self.store, banks)), {"no_links": 1, "stored": 1})
        with self.assertRaises(Refused):
            fetch_all(client(self.WEB), self.store, banks, ["typo"])


class YourClassifier(Case):
    CLASSES = {"long_outlook": {}, "other": {}}

    def test_its_answer_is_stored_and_checked(self):
        self.store.fetch(client({"https://a.example/f": b"%PDF-1"}), "https://a.example/f", bank_id="a")
        with self.assertRaises(Refused):
            classify.run(self.store, lambda *a: {"doc_class": "novel"}, self.CLASSES)
        self.assertEqual(classify.run(self.store, lambda *a: None, self.CLASSES),
                         {"classified": 0, "left_open": 1})
        classify.run(self.store, lambda *a: {"doc_class": "long_outlook", "as_of_date": "2026-11-20"},
                     self.CLASSES)
        d = self.docs()[0]
        self.assertEqual((d["doc_class"], d["as_of_date"]), ("long_outlook", "2026-11-20"))


class QuotesAndNumbers(unittest.TestCase):
    def test_quote_must_be_there_word_for_word(self):
        doc = "We expect the ECB\nto cut rates to 1.75% \u2013 \u201csoon\u201d."
        self.assertTrue(quotes.quote_in('the ECB to cut rates to 1.75% - "soon"', doc))
        self.assertFalse(quotes.quote_in("the ECB to raise rates to 1.75%", doc))
        self.assertFalse(quotes.quote_in("ECB", doc))

    def test_number_must_be_in_the_quote(self):
        self.assertTrue(quotes.number_in(1.75, "to 1,75 Prozent"))
        self.assertTrue(quotes.number_in(6500, "at 6,500."))
        self.assertFalse(quotes.number_in(2.75, "to 1.75%"))


class Consensus(unittest.TestCase):
    def rows(self, *values, day=date(2026, 10, 1)):
        return [{"source": f"s{i}", "value": v, "as_of": day} for i, v in enumerate(values)]

    def test_median_outlier_and_floor(self):
        got = consensus.consensus(self.rows(1.0, 1.0, 1.1, 1.1, 2.5), floor=0.25)
        self.assertEqual((got["median"], got["outliers"], got["sources"]), (1.1, ["s4"], 5))
        self.assertEqual(consensus.consensus(self.rows(1.0, 1.0, 1.0, 1.1), floor=0.25)["outliers"], [])

    def test_three_sources_or_old_ones_are_no_consensus(self):
        self.assertIsNone(consensus.consensus([], floor=0.1))
        self.assertIsNone(consensus.consensus(self.rows(1, 2, 3), floor=0.1))
        old = [{"source": "old", "value": 9, "as_of": date(2026, 1, 1)}]
        self.assertIsNone(consensus.consensus(self.rows(1, 2, 3) + old, floor=0.1))
        self.assertEqual(consensus.consensus(self.rows(1, 2, 3, 4) + old, floor=0.1)["stale"], ["old"])


class Taxonomy(unittest.TestCase):
    def test_files_agree_with_each_other(self):
        self.assertEqual(taxonomy.problems(), [])

    def test_alias_is_exact(self):
        self.assertEqual(taxonomy.variable_for("Fed  Funds")["variable_id"], "FED_RATE_LEVEL")
        self.assertIsNone(taxonomy.variable_for("fed fund"))


class ShippedData(unittest.TestCase):
    def test_the_list_holds_banks_that_the_fetcher_can_read(self):
        banks = yaml.safe_load((ROOT / "config/banks.yaml").read_text(encoding="utf-8"))["banks"]
        self.assertGreater(len(banks), 40)
        for key, b in banks.items():
            with self.subTest(bank=key):
                self.assertTrue(b.get("routes") or b.get("note"))
                for route in b.get("routes", []):
                    self.assertIn(route["method"], ("html", "rss", "sitemap", "json", "browser", "direct"))
                    self.assertTrue(route["url"].startswith("https://"))
                    re.compile(route.get("link_pattern", ""))
                for url in [b["url"], *b.get("more", [])]:
                    self.assertTrue(url.startswith("https://"), url)

    def test_examples_use_the_taxonomy_and_keep_the_split(self):
        variables = taxonomy.load("variables")["variables"]
        classes = taxonomy.load("document_classes")["classes"]
        documents = {d["doc"]: d for d in training.load("documents")}
        self.assertEqual({d["institution_type"] for d in documents.values()}, {"bank"})
        self.assertLessEqual({d["doc_class"] for d in documents.values()}, set(classes))
        for name in ("forecasts", "views"):
            rows = training.load(name)
            self.assertEqual({r["split"] for r in rows}, {"train", "test"})
            self.assertEqual({r["label_source"] for r in rows if r["split"] == "test"}, {"checked"})
            for r in rows:
                self.assertEqual(r["split"], documents[r["doc"]]["split"])
                self.assertTrue(r["source_quote"])
                self.assertTrue(r.get("variable_id") is None or r["variable_id"] in variables, r)

    def test_score_hides_the_label(self):
        seen = []
        got = training.score(lambda row: seen.append(row))
        self.assertEqual((got["open"], got["right"]), (got["rows"], 0))
        self.assertFalse(any("variable_id" in r for r in seen))


if __name__ == "__main__":
    unittest.main()
