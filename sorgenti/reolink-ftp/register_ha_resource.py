"""Register the custom card in HA's existing storage-mode resources."""

import asyncio
import sys

from aiohttp import ClientSession


URLS = ["/local/reolink-ftp-gallery.js?v=11", "/local/reolink-live-grid.js?v=5"]


async def main():
    token = sys.stdin.read().strip()
    async with ClientSession() as session:
        async with session.ws_connect("http://127.0.0.1:8123/api/websocket") as ws:
            hello = await ws.receive_json()
            if hello.get("type") != "auth_required":
                raise RuntimeError("Unexpected HA WebSocket greeting")
            await ws.send_json({"type": "auth", "access_token": token})
            authenticated = await ws.receive_json()
            if authenticated.get("type") != "auth_ok":
                raise RuntimeError("HA authentication failed")
            await ws.send_json({"id": 1, "type": "lovelace/resources/list"})
            existing = await ws.receive_json()
            if not existing.get("success"):
                raise RuntimeError("Cannot list HA Lovelace resources")
            for number, url in enumerate(URLS, 2):
                current = next((item for item in existing["result"]
                                if item.get("url", "").split("?")[0] == url.split("?")[0]), None)
                if current and current["url"] == url:
                    print("Reolink resource already current", url.split("?")[0])
                    continue
                command = {"id": number, "res_type": "module", "url": url}
                if current:
                    command.update({"type": "lovelace/resources/update",
                                    "resource_id": current["id"]})
                else:
                    command["type"] = "lovelace/resources/create"
                await ws.send_json(command)
                result = await ws.receive_json()
                if not result.get("success"):
                    raise RuntimeError("Cannot register HA Lovelace resource")
                print("Registered Reolink resource", url.split("?")[0])


asyncio.run(main())
