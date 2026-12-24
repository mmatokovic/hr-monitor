import json
import os
import unittest
from datetime import date
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

from hr_monitor.core import http, runner
from hr_monitor.scrapers import fares, letovi

SETTINGS = {"max_eur": 60, "months": 6, "min_nights": 2, "max_nights": 7}
TODAY = date(2026, 12, 31)
ROW = {
    "origin": "ZAG", "destination": "BCN", "price": 60, "transfers": 0,
    "return_transfers": 0, "departure_at": "2027-01-03T08:15:00+01:00",
    "return_at": "2027-01-05T15:00:00+01:00",
}


def offer(**fields):
    return fares.fare({**ROW, **fields}, "ZAG", TODAY, SETTINGS)


class FareTests(unittest.TestCase):
    def test_configurable_price_ceiling(self):
        settings = {**SETTINGS, "max_eur": 100}
        exact = fares.fare({**ROW, "price": 100}, "ZAG", TODAY, settings)
        above = fares.fare({**ROW, "price": 100.01}, "ZAG", TODAY, settings)
        self.assertEqual(exact["price_eur"], 100)
        self.assertIsNone(above)

    def test_round_trip(self):
        record = offer()
        self.assertEqual(record["price_eur"], 60)
        self.assertIn("ZAG0301BCN05011", record["url"])
        self.assertEqual(fares.horizon(TODAY, 6), date(2027, 6, 30))
        self.assertIsNotNone(offer(return_at="2027-01-10"))
        for changes in [
            {"price": 60.01}, {"price": 0}, {"transfers": 1}, {"return_transfers": 1},
            {"return_at": None}, {"return_at": "2027-01-11"}, {"return_at": "2027-01-04"},
            {"departure_at": "2027-07-01", "return_at": "2027-07-05"},
            {"departure_at": "2026-12-30"}, {"origin_airport": "ZAD"},
        ]:
            with self.subTest(changes=changes):
                self.assertIsNone(offer(**changes))

    @patch.object(fares, "LIMIT", 2)
    @patch.object(fares, "request")
    def test_cheapest_matching_fare_across_pages(self, get):
        get.side_effect = [
            json.dumps({"success": True, "data": [ROW, dict(ROW, price=25, transfers=1)]}),
            json.dumps({"success": True, "data": [dict(ROW, price=42)]}),
        ]
        rows = fares.search("ZAG", TODAY, SETTINGS, "dummy-token")
        self.assertEqual(rows, [offer(price=42)])
        url = get.call_args.args[0]
        self.assertEqual(get.call_args.kwargs["headers"]["X-Access-Token"], "dummy-token")
        self.assertNotIn("dummy-token", url + json.dumps(rows))
        params = parse_qs(urlsplit(url).query)
        self.assertEqual(params["page"], ["2"])
        self.assertEqual(params["currency"], ["eur"])
        self.assertNotIn("destination", params)

    @patch.object(fares, "request")
    def test_bad_responses(self, get):
        for body in [b"{}", b"<html>", b'{"success":true,"currency":"usd","data":[]}']:
            get.return_value = body
            with self.assertRaises(ValueError):
                fares.search("ZAG", TODAY, SETTINGS, "dummy")

    def test_change_alerts(self):
        old = runner.index([offer()])
        self.assertEqual(runner.compare("letovi", old, runner.index([offer(price=60)])), [])
        self.assertEqual(runner.compare("letovi", runner.index([offer(price=41)]), old), [])
        events = runner.compare("letovi", old, runner.index([offer(price=45)]))
        self.assertIn("60 € → 45 € (25%)", runner.digest(events))

    @patch.dict(os.environ, {"TRAVELPAYOUTS_TOKEN": "dummy"})
    @patch.object(letovi, "read_source", return_value=[])
    @patch.object(fares, "search")
    def test_independent_airports(self, search, _rss):
        search.side_effect = [[offer()], RuntimeError("unavailable"), []]
        config = {"origins": ["Zagreb", "Zadar", "Split"], "fares": SETTINGS}
        with self.assertLogs(letovi.LOG, "WARNING"):
            self.assertEqual(list(letovi.collect(config)), [offer()])
        self.assertEqual([c.args[0] for c in search.call_args_list], ["ZAG", "ZAD", "SPU"])

    def test_no_token_redirect(self):
        req = Request(fares.ENDPOINT, headers={"X-Access-Token": "dummy"})
        redirect = http.SafeRedirect().redirect_request(req, None, 302, "", {}, "https://example.org")
        self.assertIsNone(redirect)
