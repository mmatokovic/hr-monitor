"""Indicative round-trip fares from the Aviasales Data API."""
import calendar
import json
import re
from datetime import date, datetime
from urllib.parse import urlencode

from ..core.http import request
from ..core.items import item

AIRPORTS = {"Zagreb": "ZAG", "Zadar": "ZAD", "Split": "SPU"}
ENDPOINT = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
PROVIDER = "Aviasales"
LIMIT = 1000


def horizon(today, months):
    year, month = divmod(today.year * 12 + today.month - 1 + months, 12)
    return date(year, month + 1, min(today.day, calendar.monthrange(year, month + 1)[1]))


def fare(row, origin, today, settings):
    if (row.get("origin_airport") or row["origin"]) != origin:
        return None
    if row.get("transfers") != 0 or row.get("return_transfers") != 0:
        return None
    if not row.get("return_at"):
        return None
    if str(row.get("currency", "eur")).lower() != "eur":
        raise ValueError("Unexpected currency")
    amount = row["price"]
    if type(amount) not in (int, float) or not 0 < amount <= settings["max_eur"]:
        return None
    outbound = datetime.fromisoformat(row["departure_at"]).date()
    inbound = datetime.fromisoformat(row["return_at"]).date()
    nights = (inbound - outbound).days
    if not today < outbound <= horizon(today, settings["months"]):
        return None
    if not settings["min_nights"] <= nights <= settings["max_nights"]:
        return None
    dest = row.get("destination_airport") or row["destination"]
    if not re.fullmatch("[A-Z]{3}", dest) or dest == origin:
        return None
    # Stable search URL for one adult. Do not retain provider tracking IDs.
    route = f"{origin}{outbound:%d%m}{dest}{inbound:%d%m}1"
    result = item(
        PROVIDER,
        f"{origin} ↔ {dest} · {amount:g} €",
        f"https://www.aviasales.com/search/{route}",
        key=f"fare:{origin}:{dest}:{outbound}:{inbound}",
        date=outbound.isoformat(),
        status="Direktno · povratna",
        detail=f"{outbound:%d.%m.%Y.} – {inbound:%d.%m.%Y.} · {nights} noći · okvirna cijena",
    )
    result["price_eur"] = amount
    return result


def search(origin, today, settings, token):
    """Match dates first. The cheapest trip on a route may be too long."""
    best = {}
    for page in range(1, 11):
        params = dict(origin=origin, currency="eur", direct="true", one_way="false",
                      unique="false", sorting="price", limit=LIMIT, page=page)
        raw = request(ENDPOINT + "?" + urlencode(params),
                      headers={"X-Access-Token": token, "Accept": "application/json"})
        payload = json.loads(raw)
        if payload.get("success") is not True or not isinstance(payload.get("data"), list):
            raise ValueError("Invalid fare response")
        if str(payload.get("currency", "eur")).lower() != "eur":
            raise ValueError("Unexpected response currency")
        rows = payload["data"]
        for row in rows:
            entry = fare(row, origin, today, settings)
            if entry is None:
                continue
            key = entry["id"]
            if key not in best or entry["price_eur"] < best[key]["price_eur"]:
                best[key] = entry
        if len(rows) < LIMIT:
            return list(best.values())
    raise ValueError("Incomplete fare pagination")
