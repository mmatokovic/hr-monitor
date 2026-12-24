import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from hr_monitor.core import http, runner
from hr_monitor.core.items import item
from hr_monitor.scrapers import carina, letovi, poticaji, promet

CONFIG = tomllib.loads(Path("config/monitors.toml").read_text())
URL = "https://example.org/a"


class SourceTests(unittest.TestCase):
    def setUp(self):
        # Keep simulated source outages out of the Actions annotations.
        self.enterContext(patch("hr_monitor.scrapers.letovi.print"))

    def test_flights(self):
        titles = [
            "Split – Dublin povratne aviokarte",
            "Hotel u Zagrebu",
            "Let iz Zadra i hotel",
            "Povratne aviokarte iz Splita",
            "Let iz Beča za Zagreb",
            "Iz Zagreba za Oslo povratni let",
            "Let iz ZG",
        ]
        rss = (
            "<rss><channel>"
            + "".join(
                f"<item><title>{t}</title><link>{URL}/{i}</link>"
                "<pubDate>Wed, 23 Dec 2026 23:30:00 +0000</pubDate></item>"
                for i, t in enumerate(titles)
            )
            + "</channel></rss>"
        )
        rows = list(letovi.offers(letovi.rss(rss.encode()), "RSS", CONFIG["letovi"]))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[1]["status"], "Paket sa smještajem")
        self.assertEqual(rows[0]["date"], "2026-12-24")

    def test_price_hint(self):
        for title in ("Povratni let 100 €", "Povratne aviokarte 59,90 eura"):
            self.assertEqual(letovi.category(title, 100), "Povratna do 100 €")
        for title in ("Povratni let 100,01 €", "Let 65 €", "Povratni let 1.099 €",
                      "Povratne karte za 70 € i 120 €"):
            self.assertEqual(letovi.category(title, 100), "Ponuda leta")
        self.assertEqual(letovi.category("Povratni let i hotel 95 €", 100), "Paket sa smještajem")

    @patch.dict(letovi.PORTALS, {"Example": ("https://example.org", 10)}, clear=True)
    @patch.object(letovi, "request")
    def test_public_json_first_with_rss_fallback(self, request):
        row = {"title": {"rendered": "Let iz Zagreba za Oslo &amp; povratak"},
               "link": URL, "date_gmt": "2026-12-23T23:30:00"}
        request.return_value = json.dumps([row]).encode()
        offers = list(letovi.collect(CONFIG["letovi"]))
        request.assert_called_once_with(
            "https://example.org/wp-json/wp/v2/posts?per_page=10&_fields=title,link,date_gmt")
        self.assertEqual(offers[0]["date"], "2026-12-24")
        self.assertIn("& povratak", offers[0]["title"])
        rss = (f"<rss><channel><item><title>{row['title']['rendered']}</title>"
               f"<link>{URL}</link><pubDate>Wed, 23 Dec 2026 23:30:00 +0000</pubDate>"
               "</item></channel></rss>")
        request.side_effect = [b"<html>", rss.encode()]
        with self.assertLogs(letovi.LOG, "WARNING"):
            self.assertEqual(list(letovi.collect(CONFIG["letovi"])), offers)
        request.side_effect = [b"{}", b"<html>"]
        with self.assertLogs(letovi.LOG, "WARNING"), self.assertRaises(letovi.FeedError):
            list(letovi.collect(CONFIG["letovi"]))

    @patch.object(letovi, "read_source")
    def test_one_unavailable_feed_preserves_only_its_own_rows(self, read):
        first, second = letovi.PORTALS
        cached = item(first, "Cached deal", URL)
        expired = item(second, "Expired deal", URL + "2")
        fresh = item(second, "New deal", URL + "3")
        read.side_effect = [letovi.FeedError(first), [fresh]]
        rows = list(letovi.collect(CONFIG["letovi"], [cached, expired]))
        self.assertEqual(rows, [cached, fresh])
        read.side_effect = [letovi.FeedError(first), letovi.FeedError(second)]
        with self.assertRaises(letovi.FeedError):
            list(letovi.collect(CONFIG["letovi"], [cached, expired]))

    def test_traffic(self):
        road = {
            "street": "Ilica",
            "polyline": "45.9 16.0 45.8 16.1",
            "expectedStartTime": "2026-12-24T11:00:00+00:00",
            "expectedEndTime": "2026-12-24T19:00:00+00:00",
        }
        rows = list(promet.parse(json.dumps([road]), ["ilica"]))
        self.assertIn("20:00", rows[0]["detail"])
        self.assertFalse(list(promet.parse(json.dumps([road]), ["Držićeva"])))
        self.assertEqual(
            runner.compare("promet", runner.index(rows), {})[0][0],
            "Više nije na popisu",
        )

    def test_customs(self):
        page = b'<div class="page_content"><ul><li><a href="/abc/30">Roba</a></li></ul></div>'
        self.assertEqual(
            list(carina.links(page)), [("Roba", "https://carina.gov.hr/abc/30")]
        )
        with self.assertRaises(ValueError):
            list(carina.links(b"<html>unavailable</html>"))

    def test_fund_status(self):
        source = b"""<ul><li class="accordion-header-natjecaji"><div>
        <div class="status">otvoren</div><div>Potpora</div></div></li>
        <li>Otvoren: 12.12.2026.<div class="accordion-hidden-bottom">
        <a href="/hr/natjecaj/1?nid=100">Link</a></div></li></ul>"""
        first = runner.index(poticaji.fund(source))
        second = runner.index(poticaji.fund(source.replace(b"otvoren", b"zatvoren")))
        self.assertEqual(
            runner.compare("poticaji", first, second)[0][0], "otvoren → zatvoren"
        )

    def test_hzz_repeated_measure(self):
        card = b'<a href="/mjere/test/"><h4 class="measure-card__title">Test</h4></a>'
        self.assertEqual(len(runner.index(poticaji.employment(card * 2))), 1)

    def test_schedule(self):
        workflow = Path(".github/workflows/scrape.yml").read_text()
        self.assertEqual(CONFIG.keys(), runner.SOURCES.keys())
        for cfg in CONFIG.values():
            self.assertIn('cron: "' + cfg["schedule"] + '"', workflow)


class CoreTests(unittest.TestCase):
    @patch("hr_monitor.core.http.time.sleep")
    @patch.object(http.CLIENT, "open")
    def test_retry_after(self, op, sleep):
        op.side_effect = [
            HTTPError(URL, 429, "", {"Retry-After": "5"}, None),
            HTTPError(URL, 404, "", {}, None),
        ]
        with self.assertRaisesRegex(RuntimeError, "404"):
            http.request(URL)
        self.assertEqual(op.call_count, 2)
        sleep.assert_called_once_with(5)

    @patch.dict(os.environ, {"NTFY_TOPIC": "unit_test_only"}, clear=True)
    @patch("hr_monitor.core.runner.notify")
    def test_baseline_changes_failure_and_isolation(self, notify):
        row = item("Test", "Test", URL)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(runner.SOURCES) as sources,
        ):
            root = Path(tmp)
            sources["letovi"] = lambda _, **kw: [row]
            runner.run(CONFIG, ["letovi"], root)
            notify.assert_not_called()
            previous = (root / "letovi.json").read_bytes()
            sources["letovi"] = lambda _, **kw: [dict(row, title="Updated")]
            runner.run(CONFIG, ["letovi"], root, dry_run=True)
            notify.assert_not_called()
            self.assertEqual((root / "letovi.json").read_bytes(), previous)
            notify.side_effect = RuntimeError("offline")
            with self.assertLogs("hr-monitor", "ERROR"):
                self.assertEqual(runner.run(CONFIG, ["letovi"], root), 1)
            self.assertEqual((root / "letovi.json").read_bytes(), previous)
            notify.side_effect = None
            notify.reset_mock()
            runner.run(CONFIG, ["letovi"], root)
            runner.run(CONFIG, ["letovi"], root)
            notify.assert_called_once()
            sources["letovi"] = lambda _, **kw: 1 / 0
            sources["carina"] = lambda _: [row]
            with self.assertLogs("hr-monitor", "ERROR"):
                self.assertEqual(runner.run(CONFIG, ["letovi", "carina"], root), 1)
            self.assertTrue((root / "carina.json").exists())
