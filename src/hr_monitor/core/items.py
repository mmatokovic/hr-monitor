from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

ZONE = ZoneInfo("Europe/Zagreb")


def html(data):
    return BeautifulSoup(data.decode("utf-8-sig"), "html.parser")


def clean(value):
    return " ".join(value.split())


def local(value):
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return moment.astimezone(ZONE).isoformat(timespec="minutes")


def item(source, title, url, *, key=None, status="", date="", detail=""):
    link = urlsplit(url)
    if link.scheme != "https" or not link.hostname or not clean(title):
        raise ValueError("Invalid title or link")
    return {
        "id": key or url,
        "source": source,
        "title": clean(title),
        "url": url,
        "status": clean(status),
        "date": date,
        "detail": clean(detail),
    }
