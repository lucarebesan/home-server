"""Run the camera's built-in FTPS connection test without changing settings."""

import asyncio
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
}


async def main():
    accounts = {a["folder"]: a for a in json.load(sys.stdin)["users"]}
    entries = json.loads(Path("/config/.storage/core.config_entries").read_text())["data"]["entries"]
    targets = sys.argv[1:] or list(CAMERAS.values())
    for entry in entries:
        data = entry.get("data", {})
        name = CAMERAS.get(data.get("host"))
        if entry.get("domain") != "reolink" or name not in targets:
            continue
        account = accounts[name]
        host = Host(data["host"], data["username"], data["password"],
                    port=data.get("port"), use_https=data.get("use_https"))
        try:
            await host.get_host_data()
            ftp = {
                "server": "192.168.1.100", "port": 2121, "anonymous": 0,
                "mode": 0, "userName": account["user"],
                "password": account["password"], "remoteDir": "",
                "onlyFtps": 1, "bpicSingle": 0, "bvideoSingle": 0,
            }
            result = await host.send([{"cmd": "TestFtp", "action": 0,
                                       "param": {"Ftp": ftp}}])
            print(name, [(r.get("code"), r.get("value", {}).get("rspCode")) for r in result])
        except Exception as exc:
            print(name, "ERROR", type(exc).__name__, str(exc)[:160])
        finally:
            await host.logout()


asyncio.run(main())
