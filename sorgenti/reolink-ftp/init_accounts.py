"""Create camera-specific FTPS credentials on the mini PC without printing them."""

import json
import os
import secrets
from pathlib import Path


NAMES = {
    "Dietro": "Dietro",
    "Orto": "Orto",
    "Piscina": "Piscina",
    "Portico": "Portico",
    "Campanello": "Campanello",
    "Esterno_Garage": "Esterno_Garage",
    "Fronte_dx": "Fronte_dx",
    "Fronte_sx": "Fronte_sx",
}
PATH = Path("/home/home/.config/reolink-ftp/accounts.json")
PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
os.chmod(PATH.parent, 0o700)
if PATH.exists():
    raise SystemExit("Account file already exists; refusing to replace credentials")
users = [
    {"folder": folder, "user": "cam_" + folder.lower(), "password": secrets.token_urlsafe(24)}
    for folder in NAMES
]
descriptor = os.open(PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
with os.fdopen(descriptor, "w") as stream:
    json.dump({"users": users, "webhook_id": secrets.token_hex(32)}, stream)
print("Created private camera accounts")
