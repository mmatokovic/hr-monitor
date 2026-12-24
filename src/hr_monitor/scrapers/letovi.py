"""Published travel deals, not a live fare search."""

import re
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

from ..core.http import request
from ..core.items import ZONE, clean, item

FEEDS = {
    "Putujmo jeftino": "https://putujmojeftino.com/feed/",
    "Putoholičari": "https://putoholicari.net.hr/feed/",
}
ORIGINS = {
    "Zagreb": r"Zagreba?|ZG|ZAG",
    "Zadar": r"Zadra|Zadar|ZAD",
    "Split": r"Splita?|SPU",
}
FLIGHT = re.compile(
    r"\b(?:avio\w*|let(?:a|om|ovi|ove|ovima)?|ryanair|wizz\s*air)\b", re.IGNORECASE
)


def parse(data, source, origins):
    root = ElementTree.fromstring(data)
    entries = root.findall("channel/item")
    if not entries:
        raise ValueError("Empty RSS feed")
    for entry in entries:
        title = clean(unescape(entry.findtext("title") or ""))
        if not title or not entry.findtext("link"):
            raise ValueError("Incomplete RSS item")
        if not FLIGHT.search(title):
            continue
        cities = [
            c
            for c in origins
            if re.search(
                rf"\b(?:iz\s+|od\s+|^|let\s+)(?:{ORIGINS[c]})\b", title, re.IGNORECASE
            )
        ]
        if not cities:
            continue
        date = (
            parsedate_to_datetime(entry.findtext("pubDate"))
            .astimezone(ZONE)
            .date()
            .isoformat()
        )
        package = re.search(
            r"hotel|noćenj|smještaj|all inclusive|apartman", title, re.IGNORECASE
        )
        yield item(
            source,
            title,
            entry.findtext("link").strip(),
            date=date,
            status="Paket sa smještajem" if package else "Ponuda leta",
            detail="Polazak: " + ", ".join(cities),
        )


def collect(config):
    for source, url in FEEDS.items():
        yield from parse(request(url), source, config["origins"])
