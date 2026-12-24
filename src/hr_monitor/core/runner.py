"""One independently recoverable snapshot per monitor. Git retains prior versions."""

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path

from ..scrapers import carina, letovi, poticaji, promet
from .http import request
from .items import ZONE

SOURCES = {
    "letovi": letovi.collect,
    "poticaji": poticaji.collect,
    "promet": promet.collect,
    "carina": carina.collect,
}
LOG = logging.getLogger("hr-monitor")


def notify(name, topic, body, *, error=False):
    if not topic:
        return
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", topic):
        raise ValueError("Invalid ntfy topic")
    request(
        "https://ntfy.sh/" + topic,
        data=body.encode()[:3800].decode("utf8", "ignore").encode(),
        headers={
            "Title": f"hr-monitor / {name}" + (" / error" if error else ""),
            "Priority": "high" if error else "default",
        },
    )


def index(rows):
    result = {}
    for entry in rows:
        key = entry["id"]
        if not key or result.setdefault(key, entry) != entry:
            raise ValueError("Invalid or conflicting record IDs")
    return result


def compare(name, previous, current):
    if previous is None:
        return []
    events = []
    for key, entry in current.items():
        old = previous.get(key)
        if old == entry:
            continue
        if not old:
            label = "Novo"
        elif name == "letovi" and "price_eur" in entry and "price_eur" in old:
            before, after = old["price_eur"], entry["price_eur"]
            if after >= before:
                continue
            label = f"Pad cijene {before:g} € → {after:g} € ({(before-after)/before:.0%})"
        elif old["status"] != entry["status"]:
            label = old["status"] + " → " + entry["status"]
        else:
            label = "Izmjena"
        events.append((label, entry))
    if name == "promet":
        for key in previous.keys() - current.keys():
            events.append(("Više nije na popisu", previous[key]))
    return events


def digest(events):
    lines = [f"Broj promjena: {len(events)}"]
    for label, entry in events[:5]:
        text = (
            f"{label} · {entry['source']} · {entry['status']}\n{entry['title'][:185]}"
        )
        if entry["detail"]:
            text += "\n" + entry["detail"]
        lines.append(text + "\n" + entry["url"])
    if len(events) > 5:
        lines.append(
            "Ostale promjene u arhivi https://github.com/mmatokovic/hr-monitor/tree/main/data"
        )
    return "\n\n".join(lines)


def update(name, settings, directory, dry_run=False):
    path = directory / (name + ".json")
    topic = os.getenv(settings["topic"]) or os.getenv("NTFY_TOPIC")
    try:
        old = (
            index(json.loads(path.read_text(encoding="utf-8"))["items"])
            if path.exists()
            else None
        )
        collect = SOURCES[name]
        if name == "letovi" and old is not None:
            current = index(collect(settings, previous=old.values()))
        else:
            current = index(collect(settings))
        events = compare(name, old, current)
        LOG.info(
            "%s: %d items, %d events, ntfy %s%s",
            name,
            len(current),
            len(events),
            "configured" if topic else "off",
            ", baseline" if old is None else "",
        )
        if dry_run or current == old:
            return True
        snapshot = {
            "name": settings["label"],
            "changed": datetime.now(ZONE).isoformat(timespec="seconds"),
            "items": sorted(
                current.values(), key=lambda row: (row["date"], row["id"]), reverse=True
            ),
        }
        directory.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if events and topic:
            notify(name, topic, digest(events))
        tmp.replace(path)
        return True
    except Exception as exc:
        # Keep the old snapshot so the next successful run can detect missed events.
        LOG.exception("%s failed", name)
        if topic and not dry_run:
            source = exc.source if isinstance(exc, letovi.FeedError) else name
            try:
                notify(
                    name,
                    topic,
                    f"{source}: provjera nije uspjela ({type(exc).__name__}). "
                    "https://github.com/mmatokovic/hr-monitor/actions",
                    error=True,
                )
            except (ValueError, RuntimeError, OSError):
                LOG.error("%s: could not deliver error notification", name)
        return False


def run(settings, selected, directory=Path("data"), dry_run=False):
    results = [update(name, settings[name], directory, dry_run) for name in selected]
    return 0 if all(results) else 1
