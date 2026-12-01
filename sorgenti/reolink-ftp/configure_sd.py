"""Set native Reolink SD recordings to person/pet events and 30 seconds."""

import asyncio
import copy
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


async def apply(entry):
    data = entry["data"]
    name = CAMERAS[data["host"]]
    host = Host(data["host"], data["username"], data["password"],
                port=data.get("port"), use_https=data.get("use_https"))
    try:
        await host.get_host_data()
        previous = copy.deepcopy(host._recording_settings[0])
        desired = copy.deepcopy(previous)
        desired["postRec"] = "30 Seconds"
        desired["enable"] = 1
        desired["scheduleEnable"] = 1
        for event_type, hours in desired["schedule"]["table"].items():
            desired["schedule"]["table"][event_type] = (
                "1" if event_type in {"AI_PEOPLE", "AI_DOG_CAT"} else "0"
            ) * len(hours)
        await host.send_setting([{"cmd": "SetRecV20", "action": 0,
                                  "param": {"Rec": desired}}])
        await host.get_host_data()
        actual = host._recording_settings[0]
        if actual["postRec"] != desired["postRec"] or actual["enable"] != 1 or (
            actual["schedule"]["table"] != desired["schedule"]["table"]
        ):
            await host.send_setting([{"cmd": "SetRecV20", "action": 0,
                                      "param": {"Rec": previous}}])
            raise RuntimeError("Settings did not persist; previous record config restored")
        print(name, "SD schedule saved and verified",
              "card_detected=" + str(bool(host._hdd_info)))
    finally:
        await host.logout()


async def main():
    entries = json.loads(Path("/config/.storage/core.config_entries").read_text())["data"]["entries"]
    for entry in entries:
        data = entry.get("data", {})
        if entry.get("domain") == "reolink" and data.get("host") in CAMERAS:
            try:
                await apply(entry)
            except Exception as exc:
                print(CAMERAS[data["host"]], "ERROR", type(exc).__name__, str(exc)[:160])


asyncio.run(main())
