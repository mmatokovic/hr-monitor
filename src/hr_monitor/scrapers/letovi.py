"""Published travel deals, not a live fare search."""

import json
import logging
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

from ..core.http import request
from ..core.items import ZONE, clean, item

LOG = logging.getLogger(__name__)
PORTALS = {
    "Putujmo jeftino": ("https://putujmojeftino.com", 36),
    "Putoholičari": ("https://putoholicari.net.hr", 10),
}
ORIGINS = {
    "Zagreb": r"Zagreba?|ZG|ZAG",
    "Zadar": r"Zadra|Zadar|ZAD",
    "Split": r"Splita?|SPU",
}
FLIGHT = re.compile(
    r"\b(?:avio\w*|let(?:a|om|ovi|ove|ovima)?|ryanair|wizz\s*air)\b", re.IGNORECASE
)


def posts(data):
    rows = json.loads(data)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty WordPress result")
    for row in rows:
        date = datetime.fromisoformat(row["date_gmt"]).replace(tzinfo=UTC)
        yield row["title"]["rendered"], row["link"], date


def rss(data):
    entries = ElementTree.fromstring(data).findall("channel/item")
    if not entries:
        raise ValueError("Empty RSS feed")
    for entry in entries:
        yield (entry.findtext("title"), entry.findtext("link"),
               parsedate_to_datetime(entry.findtext("pubDate")))


def category(title, threshold):
    if re.search(r"hotel|noćenj|smještaj|all inclusive|apartman", title, re.IGNORECASE):
        return "Paket sa smještajem"
    amounts = re.findall(r"(?<![\d.,])(\d+(?:[.,]\d{1,2})?)\s*(?:€|eur\w*)", title, re.I)
    if len(amounts) == 1 and "povratn" in title.casefold():
        if 0 < float(amounts[0].replace(",", ".")) <= threshold:
            return f"Povratna do {threshold} €"
    return "Ponuda leta"


def offers(entries, source, config):
    for raw, url, published in entries:
        if not raw or not url:
            raise ValueError("Missing title or URL")
        title = clean(unescape(raw))
        if not FLIGHT.search(title):
            continue
        cities = [
            c for c in config["origins"]
            if re.search(rf"\b(?:iz\s+|od\s+|^|let\s+)(?:{ORIGINS[c]})\b", title, re.I)
        ]
        if cities:
            yield item(
                source, title, url.strip(),
                date=published.astimezone(ZONE).date().isoformat(),
                status=category(title, config["highlight_eur"]),
                detail="Polazak: " + ", ".join(cities),
            )


class FeedError(RuntimeError):
    def __init__(self, source):
        self.source = source
        super().__init__(f"{source}: source unavailable")


def read_source(source, config):
    base, limit = PORTALS[source]
    api = f"{base}/wp-json/wp/v2/posts?per_page={limit}&_fields=title,link,date_gmt"
    for endpoint, parse in [(api, posts), (base + "/feed/", rss)]:
        try:
            return list(offers(parse(request(endpoint)), source, config))
        except (ElementTree.ParseError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
            LOG.warning("%s %s: %s", source, parse.__name__, type(exc).__name__)
    raise FeedError(source)


def collect(config, previous=None):
    failed = []
    for source in PORTALS:
        try:
            yield from read_source(source, config)
        except FeedError:
            failed.append(source)
            print(f"::warning::{source} unavailable. Keeping previous offers.")
            yield from (row for row in (previous or []) if row["source"] == source)
    if len(failed) == len(PORTALS):
        raise FeedError(", ".join(failed))
