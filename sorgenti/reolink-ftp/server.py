"""Private FTPS receiver for Reolink event clips."""

import json
import os
import queue
import subprocess
import threading
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import TLS_FTPHandler
from pyftpdlib.servers import FTPServer


ROOT = Path("/recordings")
CONFIG = Path("/secrets/accounts.json")
LIMIT = 2 * 1024**3
CAMERAS = {
    "Dietro", "Orto", "Piscina", "Portico", "Campanello",
    "Esterno_Garage", "Fronte_dx", "Fronte_sx",
}
INDOOR_CAMERAS = {"Interno_Divano", "Interno_Garage", "Interno_Sottotetto"}


def prune(folder: Path) -> None:
    """Keep original clips and their playback copies together within 2 GiB."""
    playback = folder / "_play"
    groups = []
    tracked = set()
    for path in folder.rglob("*"):
        if not path.is_file() or path.is_symlink() or "_play" in path.relative_to(folder).parts:
            continue
        if path.name.endswith(".tmp.mp4"):
            continue
        files = [path]
        if path.suffix.lower() == ".mp4":
            copy = playback / path.relative_to(folder)
            if copy.is_file() and not copy.is_symlink():
                files.append(copy)
                tracked.add(copy)
            for thumb in copy.parent.glob(path.stem + "__*.jpg"):
                if thumb.is_file() and not thumb.is_symlink():
                    files.append(thumb)
                    tracked.add(thumb)
        groups.append((path.stat().st_mtime, files))
    if playback.exists():
        for orphan in playback.rglob("*"):
            if orphan.is_file() and orphan not in tracked and not orphan.name.endswith(
                    (".tmp.mp4", ".tmp.jpg")):
                orphan.unlink(missing_ok=True)
    groups.sort(key=lambda group: group[0])
    total = sum(path.stat().st_size for _, files in groups for path in files)
    for _, files in groups:
        if total <= LIMIT:
            break
        for path in files:
            if path.exists():
                total -= path.stat().st_size
                path.unlink()


def notify_clip(path: Path, webhook_id: str) -> None:
    relative = path.relative_to(ROOT).as_posix()
    payload = json.dumps({
        "camera": path.relative_to(ROOT).parts[0].replace("_", " "),
        "video_url": "/media/local/REOLINK/" + quote(relative, safe="/"),
    }).encode()
    request = Request(
        "http://127.0.0.1:8123/api/webhook/" + webhook_id,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=3) as response:
            if response.status != 200:
                print("HA clip webhook returned an unexpected status", flush=True)
    except Exception:
        print("HA clip webhook unavailable; video is still stored", flush=True)


def playback_worker(jobs: queue.Queue, webhook_id: str) -> None:
    while True:
        original, notify = jobs.get()
        try:
            if not original.is_file():
                continue
            folder = ROOT / original.relative_to(ROOT).parts[0]
            copy = folder / "_play" / original.relative_to(folder)
            if not copy.exists():
                copy.parent.mkdir(parents=True, exist_ok=True)
                temporary = copy.with_name(copy.stem + ".tmp.mp4")
                temporary.unlink(missing_ok=True)
                try:
                    subprocess.run([
                        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-i", str(original), "-map", "0:v:0", "-map", "0:a?",
                        "-vf", "scale=1920:-2", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "27", "-pix_fmt", "yuv420p", "-threads", "2",
                        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                        str(temporary),
                    ], check=True, timeout=300)
                    os.replace(temporary, copy)
                    print("Prepared browser playback copy", copy.relative_to(ROOT), flush=True)
                finally:
                    temporary.unlink(missing_ok=True)
            prune(folder)
            if copy.exists() and webhook_id and notify:
                notify_clip(copy, webhook_id)
        except Exception as exc:
            print("Cannot prepare browser playback copy", type(exc).__name__, flush=True)
        finally:
            jobs.task_done()


class ReolinkHandler(TLS_FTPHandler):
    tls_control_required = True
    tls_data_required = True
    certfile = "/secrets/cert.pem"
    keyfile = "/secrets/key.pem"
    passive_ports = range(50000, 50020)
    masquerade_address = "192.168.1.100"
    webhook_id = ""
    playback_jobs = None

    def on_file_received(self, file: str) -> None:
        folder = Path(self.authorizer.get_home_dir(self.username))
        prune(folder)
        path = Path(file)
        if path.suffix.lower() != ".mp4" or not path.is_file():
            return
        self.playback_jobs.put((path, True))

    def on_incomplete_file_received(self, file: str) -> None:
        Path(file).unlink(missing_ok=True)


def main() -> None:
    config = json.loads(CONFIG.read_text())
    users = config["users"]
    folders = {entry["folder"] for entry in users}
    if len(folders) != len(users) or not CAMERAS <= folders <= CAMERAS | INDOOR_CAMERAS:
        raise ValueError("Expected one account per outdoor camera and approved indoor folders")
    authorizer = DummyAuthorizer()
    for entry in users:
        folder = ROOT / entry["folder"]
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"Missing camera folder: {folder}")
        prune(folder)
        authorizer.add_user(entry["user"], entry["password"], str(folder), perm="elrwm")
    ReolinkHandler.authorizer = authorizer
    ReolinkHandler.webhook_id = config.get("webhook_id", "")
    jobs = queue.Queue()
    ReolinkHandler.playback_jobs = jobs
    threading.Thread(target=playback_worker, args=(jobs, ReolinkHandler.webhook_id),
                     daemon=True).start()
    for folder_name in folders:
        for path in sorted((ROOT / folder_name).rglob("*.mp4")):
            if "_play" not in path.relative_to(ROOT / folder_name).parts:
                copy = ROOT / folder_name / "_play" / path.relative_to(ROOT / folder_name)
                if not copy.exists():
                    jobs.put((path, False))
    server = FTPServer((os.environ["FTP_HOST"], int(os.environ["FTP_PORT"])), ReolinkHandler)
    server.max_cons = 32
    server.max_cons_per_ip = 4
    server.serve_forever()


if __name__ == "__main__":
    main()
