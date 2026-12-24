import os
import tempfile
import tomllib
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from hr_monitor.core import runner
from hr_monitor.core.items import ZONE, html
from hr_monitor.scrapers import fus

NOW = datetime(2026, 12, 24, 17, tzinfo=ZONE)
CONFIG = tomllib.loads(Path("config/monitors.toml").read_text())
EM = """<div id="projectsContainer"><div class="pTb">
<font><span>Prikupljamo ponude<br></span>Jučer</font><font>Aktualno</font>
<font>Montaža ormara</font><font>Zagreb-dio</font>
<font>Subotom popodne, 15 €/sat. Kontakt 091 555 5555</font>
<font>N****</font></div></div>"""
PM = """<div class="adsl-date">danas</div>
<p class="adsl-desc"><a href="/montaza-police-4">Montirati policu nakon 16 sati</a> - <strong>Zagreb</strong></p>"""
SI = """<div class="jobs-grid"><div class="advertising-card">
<div class="advertising-card__posted_at">Objavljeno prije oko 3 sata.</div>
<a class="advertising-card__heading" href="/za-siterice/ponude-za-posao/321">Zagreb</a>
<div class="vertical-badge__text">Čišćenje kućanstva</div>
<div class="advertising-card__text">Čišćenje ureda 60 m². Ime Prezime, Ulica 3, 091 555 5555</div>
</div></div>"""


class Jobs(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("hr_monitor.scrapers.fus.print"))

    def test_projects(self):
        def read(page):
            return list(fus.emajstor(html(page.encode()), "montaza_namjestaja", NOW))
        row, = read(EM)
        self.assertEqual(row["date"], "2026-12-23")
        self.assertEqual(row["window"], "Vikend")
        self.assertIn("15 €/sat", row["detail"])
        self.assertNotIn("555", str(row))
        self.assertEqual(read(EM.replace("Jučer", "23.12.26"))[0], row)
        for word, other in [("Zagreb-dio", "Zaprešić"), ("Aktualno", "Zatvoreno"),
                            ("ormara", "plinske instalacije")]:
            self.assertFalse(read(EM.replace(word, other)))

    def test_cleaning_without_personal_details(self):
        row, = fus.siterice(html(SI.encode()), NOW)
        self.assertIn("ureda", row["title"])
        self.assertIn("60 m²", row["detail"])
        self.assertTrue(row["url"].endswith("/321"))
        for private in ["Prezime", "Ulica", "555"]:
            self.assertNotIn(private, str(row))
        for other in [SI.replace("Zagreb", "Samobor"),
                      SI.replace("Čišćenje kućanstva", "Čuvanje djece")]:
            self.assertFalse(list(fus.siterice(html(other.encode()), NOW)))

    def test_requests(self):
        row, = fus.pravi(html(PM.encode()), NOW)
        self.assertEqual(row["url"], "https://pravimajstor.hr/montaza-police-4")
        self.assertEqual(row["date"], "2026-12-24")
        with self.assertRaises(ValueError):
            list(fus.pravi(html(PM.replace("/montaza", "//other").encode()), NOW))

    def test_failures_expiry_and_notifications(self):
        with (
            patch.dict(os.environ, {"NTFY_FUS": "test_only"}, clear=True),
            patch.dict(fus.PAGES, {"pravi": "a", "siterice": "b"}, clear=True),
            patch.object(fus, "datetime", wraps=datetime) as clock,
            patch.object(fus, "request") as fetch,
            patch.object(runner, "notify") as notify,
            tempfile.TemporaryDirectory() as tmp,
        ):
            clock.now.return_value = NOW
            old = PM.replace("danas", "12.12.2026.")
            fetch.side_effect = [old.encode(), SI.encode()]
            root = Path(tmp)
            self.assertEqual(runner.run(CONFIG, ["fus"], root), 0)
            notify.assert_not_called()
            file = root / "fus.json"
            self.assertNotIn("montaza", file.read_text())
            fetch.side_effect = [PM.encode(), b"<html>blocked</html>"]
            self.assertEqual(runner.run(CONFIG, ["fus"], root), 0)
            notify.assert_called_once()
            self.assertEqual(notify.call_args.args[1], "test_only")
            self.assertIn("/321", file.read_text())
            snapshot = file.read_bytes()
            fetch.side_effect = [PM.encode(), SI.encode()]
            self.assertEqual(runner.run(CONFIG, ["fus"], root), 0)
            notify.assert_called_once()
            fetch.side_effect = [b"", RuntimeError("offline")]
            with self.assertLogs("hr-monitor", "ERROR"):
                self.assertEqual(runner.run(CONFIG, ["fus"], root), 1)
            self.assertEqual(file.read_bytes(), snapshot)

    def test_schedule_filter(self):
        for phrase in ("subotom u 9 sati", "Nedjelja", "može i vikendom"):
            self.assertEqual(fus.availability(phrase), "Vikend", phrase)
        for phrase in ("od 15:30", "nakon 15h.", "radnim danom u 18:00.",
                       "pon-pet 16-19", "navečer"):
            self.assertEqual(fus.availability(phrase), "Nakon 15 h", phrase)
        for phrase in ("stan od 16 m²", "u 16 m2", "od 18 eura", "nazvati iza 16h",
                       "od 16.12.2026.", "osim vikendom", "vikendom ne mogu", "popodne"):
            self.assertEqual(fus.availability(phrase), fus.UNSCHEDULED, phrase)
        for phrase in ("radnim danom od 7 do 15", "pon - pet 8-14", "samo ujutro"):
            self.assertIsNone(fus.availability(phrase), phrase)

    def test_priority_and_push(self):
        def row(description):
            page = html(PM.replace("Montirati policu nakon 16 sati", description).encode())
            return next(fus.pravi(page, NOW))
        pending = row("Montaža police, 80 €")
        heavy = row("Montaža kuhinje u subotu za 30 €/sat")
        high = row("Polica subotom, 20 eura po satu")
        low = row("Polica nedjeljom, 12,50 €/h")
        self.assertIsNone(pending["hourly_eur"])
        self.assertEqual(low["hourly_eur"], 12.5)
        self.assertEqual(sorted([heavy, low, pending, high], key=fus.priority, reverse=True),
                         [high, low, heavy, pending])
        self.assertFalse(runner.compare("fus", {}, runner.index([pending])))
        self.assertTrue(runner.compare("fus", runner.index([pending]), runner.index([high])))
        self.assertFalse(runner.compare("fus", runner.index([high]), runner.index([high])))
