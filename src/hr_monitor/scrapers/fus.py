"""Small jobs requested in Zagreb. Keep personal descriptions off public Pages."""

import re
from datetime import datetime, timedelta
from hashlib import sha256
from urllib.parse import quote

from ..core.http import request
from ..core.items import ZONE, clean, html, item

CATEGORIES = {
    "montaza_namjestaja": "Montaža namještaja",
    "manje_popravke_namjestaja": "Popravak namještaja",
    "brzi_popravci": "Sitni popravci",
    "servis_za_ciscenje": "Čišćenje",
}
EMAJSTOR = "https://www.emajstor.hr/imenik/"
PRAVI = "https://pravimajstor.hr"
SITERICE = "https://www.siterice.hr"
PAGES = {slug: EMAJSTOR + slug for slug in CATEGORIES}
PAGES["pravi"] = PRAVI + "/potraznja"
PAGES["siterice"] = SITERICE + "/zelim-biti-siterica/18979-zagreb"

CITY = re.compile(r"(?:Novi )?Zagreb(?:-dio)?|Sesvete", re.I)
SKIP = re.compile(
    r"\b(plinsk|plin\b|elektri|strujn|utičnic|osigurač|bojler|radijator|instalacij"
    r"|puno radno vrijeme|svakodnevno|svaki dan)", re.I
)


def posted(value, now):
    value = clean(value).casefold().rstrip(".")
    if value in ("danas", "sada") or "upravo sada" in value:
        return now.date()
    if value in ("jučer", "jucer"):
        return now.date() - timedelta(days=1)
    match = re.search(r"(\d+)\s*(min|sat|dan|h\b)", value)
    if match:
        unit = {"min": "minutes", "sat": "hours", "dan": "days", "h": "hours"}
        return (now - timedelta(**{unit[match[2]]: int(match[1])})).date()
    fmt = "%d.%m.%Y" if len(value.split(".")[-1]) == 4 else "%d.%m.%y"
    return datetime.strptime(value, fmt).date()


UNSCHEDULED = "Za dogovor"
WEEKEND = re.compile(r"\b(?:vikend\w*|subot\w*|nedjelj\w*)\b", re.I)
TIME = re.compile(
    r"\b(?:od|nakon|iza|poslije|u)\s+([01]?\d|2[0-3])(?:[:.]([0-5]\d))?"
    r"(?:\s*(?:h|sat(?:a|i)?))?(?!\w|[.:,]\d)"
    r"(?!\s*(?:m\b|m2|m²|cm|kvadrat|€|eur|kg|komad|godin|minut|osob|dan))", re.I
)
RATE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:€|eur[ao]?)"
                  r"\s*(?:/|po\s+)\s*(?:sat(?:u)?|h)\b", re.I)


def availability(text):
    """Only explicit windows can trigger a push. Keep ambiguous offers on Pages."""
    text = text.casefold()
    text = re.sub(r"\b(vikend\w*|subot\w*|nedjelj\w*)\s+(?:ne\b|nikako|nikad)", "", text)
    # Do not mistake a deadline, delivery time or excluded day for a work slot.
    text = re.sub(r"\b(?:ne može|ne mogu|ne odgovara|osim|bez|ne|nije moguće|nikako|nikad|"
                  r"dostav\w*|nazvati|zvati|poziv\w*|kontakt\w*|rok)\b[^,;.!?]*", "", text)
    if WEEKEND.search(text):
        return "Vikend"
    times = list(TIME.finditer(text))
    if any(int(t[1]) >= 15 for t in times) or re.search(r"\b(navečer|uvečer|večernj\w*)\b", text):
        return "Nakon 15 h"
    if re.search(r"\b(isključivo|samo)\s+(?:radnim dan\w*\s+)?(?:ujutro|prijepodne|do 1[0-5]\b)", text):
        return None
    if times and re.search(r"\b(radnim dan\w*|od ponedjeljka do petka|isključivo|samo u)\b", text):
        return None
    start = re.search(r"\b(?:pon\w*\s*[-–]\s*pet\w*|radnim dan\w*)\s+"
                      r"(\d{1,2})(?::\d\d)?\s*[-–]\s*\d{1,2}\b", text)
    if start:
        return "Nakon 15 h" if 15 <= int(start[1]) <= 23 else None
    return UNSCHEDULED


def difficulty(text):
    if re.search(r"\b(selidb|odvoz|tešk|generaln|nakon radova|stakl|štem|tuš|"
                 r"montaž\w* (?:ikea )?kuhinj|demontaž|na visini|ugradben)", text, re.I):
        return "Zahtjevnije"
    if re.search(r"\b(polic[aeu]|komod|noćni ormarić|stolic|kvak|ručk|šark|pant[aeu]|"
                 r"karniš|vodilic|šetnj|instrukcij)", text, re.I):
        return "Vjerojatno lakše"
    area = re.search(r"\b(\d{1,4})\s*(?:m²|m2|kvadrat)", text, re.I)
    if area and int(area[1]) <= 60 and re.search(r"ured|stan|čišćen", text, re.I):
        return "Vjerojatno lakše"
    return "Provjeri opseg"


def job(source, title, url, *, key, date, status, text, note):
    window = availability(text)
    if window is None:
        return
    effort = difficulty(text)
    tags = ["Zagreb", window, effort]
    if re.search(r"\b(redov|tjedn|mjesečn|svak[ai] dva)", text, re.I):
        tags.append("Ponavlja se")
    area = re.search(r"\b\d{1,3}\s*(?:m²|m2|kvadrat\w*)", text, re.I)
    if area:
        tags.append(area[0])
    rates = RATE.findall(text)
    hourly = None
    if len(rates) == 1 and not re.search(r"\d\s*[-–]\s*\d+\s*(?:€|eur)", text, re.I):
        hourly = float(rates[0].replace(",", "."))
        tags.append(rates[0] + " €/sat")
    tags.append(note)
    row = item(source, title, url, key=key, date=date, status=status, detail=" · ".join(tags))
    yield dict(row, window=window, hourly_eur=hourly, effort=effort)


def priority(row):
    """Sort by availability, avoid heavy work, then pay, simplicity and recency."""
    return (
        row.get("window", UNSCHEDULED) != UNSCHEDULED,
        row.get("effort") != "Zahtjevnije",
        row.get("hourly_eur") or 0,
        row.get("effort") == "Vjerojatno lakše",
        row["date"], row["id"],
    )


def cleaning_title(text):
    for pattern, name in [
        (r"ured\w* prostor|\bureda?\b|poslovn|office", "Čišćenje ureda ili lokala"),
        (r"stubišt|stepeništ", "Čišćenje stubišta"),
        (r"prozor|staklenih površina", "Pranje prozora"),
        (r"\bstan[aue]?\b|apartman|apartment", "Čišćenje stana"),
        (r"\bkuć[aeiu]\b", "Čišćenje kuće"),
    ]:
        if re.search(pattern, text, re.I):
            return name
    return "Čišćenje prostora"


def emajstor(page, slug, now):
    cards = page.select("#projectsContainer .pTb")
    if not cards:
        raise ValueError("Missing project cards")
    for card in cards:
        stamp, state, title, city, text = [
            clean(f.get_text(" ")) for f in card.select("font")[:5]
        ]
        if state != "Aktualno" or not CITY.fullmatch(city) or SKIP.search(title + " " + text):
            continue
        published = posted(stamp.removeprefix("Prikupljamo ponude"), now)
        # Cards have neither a permalink nor an ID. Ignore changing relative times.
        key = sha256((title + "\n" + text).encode()).hexdigest()[:20]
        link = EMAJSTOR + slug + "#projectsContainer"
        subject = title + " " + text
        if slug == "servis_za_ciscenje":
            title = cleaning_title(title + " " + text)
        elif re.search(r"@|https?:|(?:\D*\d){6}|\b(ulic\w*|cesta|trg|kontakt|tel|mob)\b", title, re.I):
            title = CATEGORIES[slug]
        else:
            link += ":~:text=" + quote(title.rstrip("."), safe="")
        yield from job(
            "eMajstor", title, link, key=slug + ":" + key, date=published.isoformat(),
            status=CATEGORIES[slug], text=subject, note="Popis projekata",
        )


def pravi(page, now):
    if not page.select_one(".adsl-desc"):
        raise ValueError("Missing requests")
    day = None
    for node in page.select(".adsl-date, .adsl-desc"):
        if "adsl-date" in node["class"]:
            day = posted(node.get_text(strip=True), now)
            continue
        if not day or not node.strong or not node.a:
            raise ValueError("Malformed request")
        if not CITY.fullmatch(clean(node.strong.text)):
            continue
        text = clean(node.a.text)
        subject = text + " " + node.a.get("href", "").replace("-", " ")
        if SKIP.search(subject):
            continue
        if re.search(r"čišćen|čistiti|pranje prozora|ciscenje", subject, re.I):
            category = "Čišćenje"
        elif re.search(r"namje[sš]taj|ormar|krevet|komod|stolic|polic[aeu]|karni[sš]|ikea", subject, re.I):
            category = "Namještaj i montaža"
        elif re.search(r"\b(poprava|popraviti|panta|šark|kvak|monta[žz][au] tv|sitni rad)", subject, re.I):
            category = "Sitni popravci"
        else:
            continue
        path = node.a.get("href", "")
        if re.search(r"(?:\D*\d){7}", path):
            continue
        if not re.fullmatch(r"/[a-z0-9-]+/?", path):
            raise ValueError("Invalid job link")
        title = re.sub(r"-\d+$", "", path.strip("/")).replace("-", " ").capitalize()
        yield from job(
            "PraviMajstor", title, PRAVI + path, key="pravi:" + path, status=category,
            date=day.isoformat(), text=text, note="Prijava za kontakt",
        )


def siterice(page, now):
    cards = page.select(".jobs-grid .advertising-card")
    if not cards or not page.select_one(".advertising-card .vertical-badge__text"):
        raise ValueError("Missing job listings")
    for card in cards:
        badge = card.select_one(".vertical-badge__text")
        category = clean(badge.text) if badge else ""
        if category not in ("Čišćenje kućanstva", "Briga za kućne ljubimce", "Instrukcije"):
            continue
        anchor = card.select_one(".advertising-card__heading")
        stamp = card.select_one(".advertising-card__posted_at")
        if not stamp or not CITY.fullmatch(clean(anchor.text)):
            continue
        path = anchor["href"]
        if not re.fullmatch(r"/za-siterice/ponude-za-posao/\d+", path):
            raise ValueError("Invalid job link")
        text = clean(card.select_one(".advertising-card__text").text)
        if SKIP.search(text):
            continue
        if category == "Briga za kućne ljubimce":
            if not re.search(r"šetnj|šetati|prošet", text, re.I):
                continue
            title = category = "Šetnja pasa"
        elif category == "Instrukcije":
            title = category
        else:
            title, category = cleaning_title(text), "Čišćenje"
        note = "Prijava za kontakt"
        rate = card.select_one(".advertising-card__badge--rate")
        if rate and re.fullmatch(r"\d{1,2}(?:[.,]\d{1,2})?", rate.text.strip()):
            note += " · Iznos u oglasu " + rate.text.strip() + " €"
        yield from job(
            "Siterice", title, SITERICE + path, key="siterice:" + path.rsplit("/", 1)[1],
            status=category, date=posted(stamp.text, now).isoformat(), text=text, note=note,
        )


def collect(config, previous=()):
    now = datetime.now(ZONE)
    cutoff = (now.date() - timedelta(days=config["max_age_days"])).isoformat()
    old = {row["id"]: row for row in previous}
    jobs = []
    successes = 0
    for slug, url in PAGES.items():
        try:
            page = html(request(url))
            parser = {"pravi": pravi, "siterice": siterice}.get(slug)
            rows = list(parser(page, now) if parser else emajstor(page, slug, now))
            successes += 1
        except (RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"::warning::Fuš / {slug}: {type(exc).__name__}. Zadržavam ranije upite.")
            rows = [r for key, r in old.items() if key.startswith(slug + ":")]
        for row in rows:
            if row["id"] in old:
                row["date"] = old[row["id"]]["date"]
            if cutoff <= row["date"] <= now.date().isoformat():
                jobs.append(row)
    if not successes:
        raise RuntimeError("No job source available")
    yield from sorted(jobs, key=priority, reverse=True)
