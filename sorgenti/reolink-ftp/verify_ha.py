"""Read-only checks for the HA camera dashboard and FTPS media source."""

import asyncio
import sys

from aiohttp import ClientSession


async def main():
    token = sys.stdin.read().strip()
    async with ClientSession() as session:
        async with session.ws_connect("http://127.0.0.1:8123/api/websocket") as ws:
            await ws.receive_json()
            await ws.send_json({"type": "auth", "access_token": token})
            if (await ws.receive_json()).get("type") != "auth_ok":
                raise RuntimeError("HA authentication failed")

            async def call(number, command, **kwargs):
                await ws.send_json({"id": number, "type": command, **kwargs})
                result = await ws.receive_json()
                if not result.get("success"):
                    raise RuntimeError(f"{command}: {result.get('error')}")
                return result["result"]

            dashboard = await call(1, "lovelace/config", url_path="reolink-camere")
            print("dashboard_views", [view["path"] for view in dashboard["views"]])
            archive = next(view for view in dashboard["views"] if view["path"] == "archivio")
            cameras = archive["cards"][0]["cameras"]
            if len(cameras) != 8 or not all(camera.get("entity") for camera in cameras):
                raise RuntimeError("Archive does not have eight live preview sources")
            async def preview_status(camera):
                async with session.get("http://127.0.0.1:8123/api/states/" + camera["entity"],
                                       headers={"Authorization": "Bearer " + token}) as response:
                    response.raise_for_status()
                    state = await response.json()
                path = state["attributes"]["entity_picture"]
                async with session.get("http://127.0.0.1:8123" + path) as response:
                    return response.status == 200 and response.content_type.startswith("image/")
            previews = await asyncio.gather(*(preview_status(camera) for camera in cameras))
            print("archive_live_previews", sum(previews), "of", len(cameras))
            if not all(previews):
                raise RuntimeError("One or more archive preview sources did not return an image")
            resources = await call(2, "lovelace/resources/list")
            print("gallery_resource", any("reolink-ftp-gallery.js" in r.get("url", "")
                                          for r in resources))
            root = await call(3, "media_source/browse_media",
                              media_content_id="media-source://media_source/local/REOLINK")
            print("media_folders", sorted(child["title"] for child in root.get("children", [])))
            folder = await call(4, "media_source/browse_media",
                                media_content_id="media-source://media_source/local/REOLINK/Esterno_Garage")
            video = next(child for child in folder["children"] if child["title"].endswith(".mp4"))
            resolved = await call(5, "media_source/resolve_media",
                                  media_content_id=video["media_content_id"])
            async with session.get("http://127.0.0.1:8123" + resolved["url"],
                                   headers={"Range": "bytes=0-31"}) as response:
                if response.status not in (200, 206):
                    raise RuntimeError(f"Video HTTP {response.status}")
                header = await response.content.read(32)
                print("video_http", response.status, "mp4_header", b"ftyp" in header)
            thumbs = await call(6, "media_source/browse_media",
                                media_content_id="media-source://media_source/local/REOLINK/Dietro/_play")
            jpg = next((child for child in thumbs.get("children", [])
                        if child["title"].endswith(".jpg")), None)
            print("thumbnail_visible", jpg is not None)
            if jpg:
                thumb_url = await call(7, "media_source/resolve_media",
                                       media_content_id=jpg["media_content_id"])
                async with session.get("http://127.0.0.1:8123" + thumb_url["url"]) as response:
                    print("thumbnail_http", response.status)

        async with session.get("http://127.0.0.1:8123/api/states",
                               headers={"Authorization": "Bearer " + token}) as response:
            states = await response.json()
            print("reolink_clip_automations", [(item["entity_id"], item["state"])
                                             for item in states if item["entity_id"].startswith("automation.")
                                             and "reolink" in item["entity_id"]])


asyncio.run(main())
