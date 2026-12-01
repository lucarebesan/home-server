"""Add small thumbnails and HA event labels to completed FTP playback copies."""

import fcntl
import json
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


ROOT = Path("/home/home/REOLINK")
TOKEN = Path("/home/home/.config/ecm/ha_token")
LOCK = Path("/home/home/reolink-ftp/enrich.lock")
SENSORS = {
    "Fronte_dx": ("binary_sensor.fronte_dx_persona", "binary_sensor.fronte_dx_animale"),
    "Fronte_sx": ("binary_sensor.fronte_sinistro_persona", "binary_sensor.fronte_sinistro_animale"),
    "Campanello": ("binary_sensor.campanello_persona", "binary_sensor.campanello_animale_domestico"),
    "Esterno_Garage": ("binary_sensor.esterno_garage_persona", "binary_sensor.esterno_garage_animale"),
    "Portico": ("binary_sensor.portico_persona", "binary_sensor.portico_animale"),
    "Piscina": ("binary_sensor.piscina_persona", "binary_sensor.piscina_animale"),
    "Dietro": ("binary_sensor.dietro_persona", "binary_sensor.dietro_animale"),
    "Orto": ("binary_sensor.orto_persona", "binary_sensor.orto_animale_domestico"),
}


def event_kind(camera: str, filename: str) -> str:
    match = re.search(r"20\d{12}", filename)
    if not match:
        return "unknown"
    event_time = datetime.strptime(match.group(), "%Y%m%d%H%M%S").replace(
        tzinfo=ZoneInfo("Europe/Rome"))
    start = event_time - timedelta(seconds=20)
    end = event_time + timedelta(seconds=20)
    sensor_ids = [sensor for sensor in SENSORS[camera] if sensor]
    query = urlencode({"filter_entity_id": ",".join(sensor_ids), "end_time": end.isoformat()})
    url = ("http://127.0.0.1:8123/api/history/period/" + quote(start.isoformat()) +
           "?" + query)
    request = Request(url, headers={"Authorization": "Bearer " + TOKEN.read_text().strip()})
    with urlopen(request, timeout=15) as response:
        histories = json.load(response)
    active = set()
    for history in histories:
        for state in history:
            if state.get("state") != "on":
                continue
            changed = datetime.fromisoformat(state["last_changed"])
            if start <= changed <= end:
                active.add(state["entity_id"])
    person, animal = SENSORS[camera]
    if person in active and animal in active:
        return "both"
    if person in active:
        return "person"
    if animal in active:
        return "animal"
    return "unknown"


def thumbnail(camera: str, original: Path, proxy: Path, kind: str) -> None:
    relative = proxy.relative_to(ROOT)
    media_path = Path("/media/REOLINK") / relative
    result = subprocess.run([
        "docker", "exec", "homeassistant", "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-nostdin", "-ss", "2", "-i", str(media_path), "-frames:v", "1",
        "-vf", "scale=240:-2", "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
    ], capture_output=True, check=True, timeout=30)
    if not result.stdout.startswith(b"\xff\xd8"):
        raise RuntimeError("ffmpeg did not return a JPEG")
    destination = proxy.with_name(original.stem + "__" + kind + ".jpg")
    temporary = destination.with_suffix(".tmp.jpg")
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(result.stdout)
    os.replace(temporary, destination)
    print(camera, original.name, kind)


def main() -> None:
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        processed = 0
        for camera in SENSORS:
            folder = ROOT / camera
            for original in sorted(folder.glob("*.mp4"), key=lambda path: path.stat().st_mtime,
                                   reverse=True):
                proxy = folder / "_play" / original.name
                if not proxy.is_file() or list(proxy.parent.glob(original.stem + "__*.jpg")):
                    continue
                try:
                    kind = event_kind(camera, original.name)
                    thumbnail(camera, original, proxy, kind)
                    processed += 1
                except Exception as exc:
                    print(camera, original.name, "ERROR", type(exc).__name__)
                if processed >= 10:
                    return


if __name__ == "__main__":
    main()
