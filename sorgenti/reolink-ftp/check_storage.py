"""Read camera storage health using existing HA credentials, with no writes."""

import asyncio
import json
from pathlib import Path

from reolink_aio.api import Host


CAMERAS = {
    "192.168.1.16": "Dietro",
    "192.168.1.49": "Orto",
    "192.168.1.73": "Piscina",
    "192.168.1.96": "Portico",
    "192.168.1.59": "Campanello",
    "192.168.1.95": "Esterno Garage",
    "192.168.1.165": "Fronte dx",
}


async def check(entry):
    data = entry["data"]
    name = CAMERAS[data["host"]]
    host = Host(data["host"], data["username"], data["password"],
                port=data.get("port"), use_https=data.get("use_https"))
    try:
        await host.get_host_data()
        card = host._hdd_info[0] if host._hdd_info else None
        record = host._recording_settings.get(0, {})
        table = record.get("schedule", {}).get("table", {})
        active = [event for event, hours in table.items() if "1" in hours]
        print(name, data["host"], "card=detected" if card else "card=not_detected",
              "capacity_MB=" + str(card.get("capacity")) if card else "",
              "recording=" + str(record.get("enable")),
              "post_record=" + str(record.get("postRec")),
              "event_types=" + ",".join(active))
    except Exception as exc:
        print(name, "ERROR", type(exc).__name__, str(exc)[:160])
    finally:
        await host.logout()


async def main():
    entries = json.loads(Path("/config/.storage/core.config_entries").read_text())["data"]["entries"]
    for entry in entries:
        data = entry.get("data", {})
        if entry.get("domain") == "reolink" and data.get("host") in CAMERAS:
            await check(entry)


asyncio.run(main())
