from urllib.parse import urljoin, urlsplit

from ..core.http import request
from ..core.items import html, item

ROOT = "https://carina.gov.hr/pristup-informacijama/nabava-prodaje-i-oglasi/javna-prodaja/2735"


def links(data):
    content = html(data).select_one(".page_content")
    if content is None:
        raise ValueError("Customs page missing")
    for anchor in content.select("li a[href]"):
        url = urljoin(ROOT, anchor["href"])
        if urlsplit(url).hostname != "carina.gov.hr" or not url.startswith("https://"):
            raise ValueError("Unexpected customs link")
        yield anchor.get_text(" ", strip=True), url


def collect(config):
    groups = dict(links(request(ROOT)))
    expected = {"10421", "10422", "10423", "10424", "10425"}
    if not expected.issubset(
        {url.rstrip("/").split("/")[-1] for url in groups.values()}
    ):
        raise ValueError("Incomplete customs directory")
    total = 0
    for name, url in groups.items():
        office = name.split(" - ")[-1].title()
        for title, link in links(request(url)):
            total += 1
            yield item(
                office.replace("Pcu ", "PCU "), title, link, status="Javna prodaja"
            )
    if not total:
        raise ValueError("No customs notices in any category")
