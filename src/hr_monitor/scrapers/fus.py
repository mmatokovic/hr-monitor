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
    r"|puno radno vrijeme|svakodnevno|svaki dan|isključivo ujutro)", re.I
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


def hints(text):
    tags = ["Zagreb"]
    for pattern, tag in [
        (r"\b(vikend|subot|nedjelj)", "Spominje vikend"),
        (r"\b(poslije ?podne|popodne|navečer|večernj|nakon (?:1[5-9]|2[0-2])\b)", "Popodne / navečer"),
        (r"\b(redov|tjedn|mjesečn|svak[ai] dva)", "Ponavlja se"),
    ]:
        if re.search(pattern, text, re.I):
            tags.append(tag)
    area = re.search(r"\b\d{1,3}\s*(?:m²|m2|kvadrat\w*)", text, re.I)
    if area:
        tags.append(area[0])
    rate = re.search(r"\b(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:€|eur[ao]?)\s*(?:/|po )\s*(?:sat|h)\b", text, re.I)
    if rate:
        tags.append(rate[1] + " €/sat")
    return " · ".join(tags)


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
        if slug == "servis_za_ciscenje":
            title = cleaning_title(title + " " + text)
        elif re.search(r"@|https?:|(?:\D*\d){6}|\b(ulic\w*|cesta|trg|kontakt|tel|mob)\b", title, re.I):
            title = CATEGORIES[slug]
        else:
            link += ":~:text=" + quote(title.rstrip("."), safe="")
        yield item("eMajstor", title, link,
                   key=slug + ":" + key, date=published.isoformat(),
                   status=CATEGORIES[slug], detail=hints(text) + " · Popis projekata")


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
        yield item("PraviMajstor", title, PRAVI + path, key="pravi:" + path,
                   status=category, date=day.isoformat(), detail=hints(text) + " · Prijava za kontakt")


def siterice(page, now):
    cards = page.select(".jobs-grid .advertising-card")
    if not cards or not page.select_one(".advertising-card .vertical-badge__text"):
        raise ValueError("Missing job listings")
    for card in cards:
        badge = card.select_one(".vertical-badge__text")
        if not badge or clean(badge.text) != "Čišćenje kućanstva":
            continue
        anchor = card.select_one(".advertising-card__heading")
        stamp = card.select_one(".advertising-card__posted_at")
        if not stamp or not CITY.fullmatch(clean(anchor.text)):
            continue
        path = anchor["href"]
        if not re.fullmatch(r"/za-siterice/ponude-za-posao/\d+", path):
            raise ValueError("Invalid job link")
        text = clean(card.select_one(".advertising-card__text").text)
        if not SKIP.search(text):
            detail = hints(text)
            rate = card.select_one(".advertising-card__badge--rate")
            if rate and re.fullmatch(r"\d{1,2}(?:[.,]\d{1,2})?", rate.text.strip()):
                detail += " · Iznos u oglasu " + rate.text.strip() + " €"
            yield item("Siterice", cleaning_title(text), SITERICE + path,
                       key="siterice:" + path.rsplit("/", 1)[1], status="Čišćenje",
                       date=posted(stamp.text, now).isoformat(),
                       detail=detail + " · Prijava za kontakt")


def collect(config, previous=()):
    now = datetime.now(ZONE)
    cutoff = (now.date() - timedelta(days=config["max_age_days"])).isoformat()
    old = {row["id"]: row for row in previous}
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
                yield row
    if not successes:
        raise RuntimeError("No job source available")
