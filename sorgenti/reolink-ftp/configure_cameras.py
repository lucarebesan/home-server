"""One-time direct Reolink FTP setup; camera credentials never leave HA storage."""

import asyncio
import copy
import json
import sys
from pathlib import Path

from reolink_aio.api import Host


CAMERAS = {
    "192.168.1.16": "Dietro",
    "192.168.1.49": "Orto",
    "192.168.1.73": "Piscina",
    "192.168.1.96": "Portico",
    "192.168.1.59": "Campanello",
    "192.168.1.95": "Esterno_Garage",
    "192.168.1.165": "Fronte_dx",
    "192.168.1.182": "Fronte_sx",
}
FTP_SERVER = "192.168.1.100"
FTP_PORT = 2121
INDOOR_CAMERAS = {
    "192.168.1.72": "Interno_Divano",
    "192.168.1.76": "Interno_Garage",
    "192.168.1.198": "Interno_Sottotetto",
}


def configured(ftp, account):
    ftp = copy.deepcopy(ftp)
    ftp.update({
        "server": FTP_SERVER,
        "port": FTP_PORT,
        "anonymous": 0,
        "userName": account["user"],
        "password": account["password"],
        "remoteDir": "",
        "autoDir": 0,
        "onlyFtps": 1,
        "streamType": 0,
        "interval": 30,
        "enable": 1,
        "scheduleEnable": 1,
    })
    for event_type, hours in ftp["schedule"]["table"].items():
        ftp["schedule"]["table"][event_type] = (
            "1" if event_type in {"AI_PEOPLE", "AI_DOG_CAT"} else "0"
        ) * len(hours)
    return ftp


def matches(actual, desired):
    # Cameras mask userName in GetFtpV20; the connection is tested separately.
    fields = ("server", "port", "anonymous", "remoteDir", "autoDir",
              "onlyFtps", "streamType", "interval", "enable")
    for key in fields:
        if actual.get(key) != desired[key]:
            print("Mismatch", key, "actual", "<set>" if key == "userName" else actual.get(key),
                  "desired", "<set>" if key == "userName" else desired[key])
    for key in desired["schedule"]["table"]:
        if actual["schedule"]["table"].get(key) != desired["schedule"]["table"][key]:
            print("Mismatch schedule", key, actual["schedule"]["table"].get(key, "")[:8],
                  desired["schedule"]["table"][key][:8])
    return all(actual.get(key) == desired[key] for key in fields) and (
        actual["schedule"]["table"] == desired["schedule"]["table"]
    )


async def apply(entry, account):
    data = entry["data"]
    name = CAMERAS[data["host"]]
    host = Host(data["host"], data["username"], data["password"],
                port=data.get("port"), use_https=data.get("use_https"))
    try:
        await host.get_host_data()
        previous = copy.deepcopy(host._ftp_settings[0])
        desired = configured(previous, account)
        body = [{"cmd": "SetFtpV20", "action": 0, "param": {"Ftp": desired}}]
        await host.send_setting(body)
        await host.get_host_data()
        actual = host._ftp_settings[0]
        if not matches(actual, desired):
            await host.send_setting([{"cmd": "SetFtpV20", "action": 0,
                                      "param": {"Ftp": previous}}])
            raise RuntimeError("Settings did not persist; previous FTP config restored")
        print(name, "FTP settings saved and verified")
    finally:
        await host.logout()


async def main():
    accounts = {entry["folder"]: entry for entry in json.load(sys.stdin)["users"]}
    entries = json.loads(Path("/config/.storage/core.config_entries").read_text())["data"]["entries"]
    selected = sys.argv[1:] or list(CAMERAS.values())
    camera_folders = CAMERAS | INDOOR_CAMERAS
    for name in selected:
        entry = next(e for e in entries if e.get("domain") == "reolink" and
                     camera_folders.get(e.get("data", {}).get("host")) == name)
        await apply(entry, accounts[name])


asyncio.run(main())
