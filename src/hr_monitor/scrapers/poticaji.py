import re
from datetime import datetime
from urllib.parse import urljoin

from ..core.http import request
from ..core.items import html, item

FUND = "https://www.fzoeu.hr/hr/nacionalni-javni-pozivi-i-natjecaji/1367"
HZZ = "https://mjere.hzz.hr/"


def fund(data):
    headings = html(data).select(".accordion-header-natjecaji")
    if not headings:
        raise ValueError("FZOEU list missing")
    for head in headings:
        body = head.find_next_sibling("li")
        status = head.select_one(".status").get_text(strip=True)
        title = head.select_one("div > div:last-child").get_text(" ", strip=True)
        url = urljoin(FUND, body.select_one(".accordion-hidden-bottom a")["href"])
        match = re.search(
            r"Otvoren:\s*(\d{1,2}\.\d{1,2}\.\d{4})", body.get_text(" ", strip=True)
        )
        date = (
            datetime.strptime(match[1], "%d.%m.%Y").date().isoformat() if match else ""
        )
        yield item("FZOEU", title, url, date=date, status=status)


def employment(data):
    cards = html(data).select('a[href*="/mjere/"] .measure-card__title')
    if not cards:
        raise ValueError("HZZ list missing")
    for card in cards:
        link = card.find_parent("a")
        yield item(
            "HZZ",
            card.get_text(" ", strip=True),
            urljoin(HZZ, link["href"]),
            status="Mjera",
            detail="Provjeri uvjete i rok prijave na izvoru",
        )


def collect(config):
    yield from fund(request(FUND))
    yield from employment(request(HZZ))
