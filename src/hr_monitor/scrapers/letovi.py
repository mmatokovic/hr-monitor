"""Published travel deals, not a live fare search."""

import json
import logging
import os
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from xml.etree import ElementTree

from ..core.http import request
from ..core.items import ZONE, clean, item
from . import fares

LOG = logging.getLogger(__name__)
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
        title = entry.findtext("title")
        url = entry.findtext("link")
        published = entry.findtext("pubDate")
        if not title or not url or not published:
            raise ValueError("Incomplete RSS item")
        yield from offer(title, url, parsedate_to_datetime(published), source, origins)


def wordpress(data, source, origins, limit):
    rows = json.loads(data)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty WordPress result")
    for row in rows[:limit]:
        date = datetime.fromisoformat(row["date_gmt"]).replace(tzinfo=UTC)
        yield from offer(row["title"]["rendered"], row["link"], date, source, origins)


def offer(title, url, published, source, origins):
    title = clean(unescape(title))
    if not FLIGHT.search(title):
        return
    cities = [
        c
        for c in origins
        if re.search(
            rf"\b(?:iz\s+|od\s+|^|let\s+)(?:{ORIGINS[c]})\b", title, re.IGNORECASE
        )
    ]
    if not cities:
        return
    date = published.astimezone(ZONE).date().isoformat()
    package = re.search(
        r"hotel|noćenj|smještaj|all inclusive|apartman", title, re.IGNORECASE
    )
    yield item(
        source,
        title,
        url.strip(),
        date=date,
        status="Paket sa smještajem" if package else "Ponuda leta",
        detail="Polazak: " + ", ".join(cities),
    )



class FeedError(RuntimeError):
    def __init__(self, source):
        self.source = source
        super().__init__(f"{source}: source unavailable")


def read_source(source, url, config):
    # Parse a whole source before yielding, so a failed feed cannot leak partial results.
    try:
        rows = list(parse(request(url), source, config["origins"]))
    except (ElementTree.ParseError, ValueError, TypeError, RuntimeError) as exc:
        LOG.warning("%s RSS: %s. Trying WordPress.", source, type(exc).__name__)
        limit = 36 if source == "Putujmo jeftino" else 10
        api = url.removesuffix("feed/") + "wp-json/wp/v2/posts?per_page=36&_fields=title,link,date_gmt"
        try:
            rows = list(wordpress(request(api), source, config["origins"], limit))
        except (ValueError, KeyError, TypeError, AttributeError, RuntimeError) as error:
            raise FeedError(source) from error
    return rows


def collect(config, previous=None):
    """Keep the last known rows of a failed feed without suppressing the other."""
    failed = []
    current = []
    successful = 0
    token = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip()
    if token:
        today = datetime.now(ZONE).date()
        for city in config["origins"]:
            code = fares.AIRPORTS[city]
            try:
                offers = fares.search(code, today, config["fares"], token)
                current.extend(offers)
                successful += 1
                LOG.info("Aviasales %s: %d matching fares", code, len(offers))
            except (RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
                failed.append(FeedError(f"Aviasales {code}"))
                LOG.warning("Aviasales %s unavailable (%s)", code, type(exc).__name__)
                current.extend(
                    i for i in (previous or [])
                    if i["id"].startswith(f"fare:{code}:") and i["date"] > today.isoformat()
                )
    else:
        LOG.info("Aviasales disabled: no token configured. Checking public feeds.")
    current.sort(key=lambda i: i["price_eur"])
    for source, url in FEEDS.items():
        try:
            current.extend(read_source(source, url, config))
            successful += 1
        except FeedError as exc:
            cached = [i for i in (previous or []) if i["source"] == source]
            failed.append(exc)
            LOG.warning("%s: keeping %d cached records", source, len(cached))
            current.extend(cached)
    if not successful:
        raise FeedError(", ".join(e.source for e in failed)) from failed[-1]
    if failed:
        for exc in failed:
            print(f"::warning::{exc}. Keeping any previous offers for this source.")
    yield from current
