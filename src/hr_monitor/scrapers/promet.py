import json

from ..core.http import request
from ..core.items import item, local

DATA = (
    "https://data.zagreb.hr/dataset/7ff5514d-0a1f-4f6c-86bd-8ed9a3c55eee/"
    "resource/e48b6992-add0-45a1-ae95-c5d97d8db259/download/data.json"
)


def parse(data, streets):
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise TypeError("Invalid Zagreb traffic data")
    for row in rows:
        street = row["street"].strip()
        if streets and not any(s.casefold() in street.casefold() for s in streets):
            continue
        start = local(row["expectedStartTime"])
        end = local(row["expectedEndTime"]) if row.get("expectedEndTime") else ""
        lat, lon = map(float, row["polyline"].split()[:2])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Invalid location")
        link = f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=17/{lat:.6f}/{lon:.6f}"
        detail = "Do " + end[:16].replace("T", " ") if end else "Kraj nije najavljen"
        yield item(
            "Grad Zagreb",
            street,
            link,
            key=f"{street}|{start}|{lat:.6f}|{lon:.6f}",
            status="Zatvaranje",
            date=start,
            detail=detail,
        )


def collect(config):
    yield from parse(request(DATA), config["streets"])
