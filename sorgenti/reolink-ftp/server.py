"""Private FTPS receiver for Reolink event clips."""

import json
import os
from pathlib import Path

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import TLS_FTPHandler
from pyftpdlib.servers import FTPServer


ROOT = Path("/recordings")
CONFIG = Path("/secrets/accounts.json")
LIMIT = 2 * 1024**3
CAMERAS = {
    "Dietro", "Orto", "Piscina", "Portico", "Campanello",
    "Esterno_Garage", "Fronte_dx",
}


def prune(folder: Path) -> None:
    """Keep the most recent complete files within this camera's 2 GiB budget."""
    files = sorted(
        (p for p in folder.rglob("*") if p.is_file() and not p.is_symlink()),
        key=lambda p: p.stat().st_mtime,
    )
    total = sum(p.stat().st_size for p in files)
    for path in files:
        if total <= LIMIT:
            break
        size = path.stat().st_size
        path.unlink()
        total -= size


class ReolinkHandler(TLS_FTPHandler):
    tls_control_required = True
    tls_data_required = True
    certfile = "/secrets/cert.pem"
    keyfile = "/secrets/key.pem"
    passive_ports = range(50000, 50020)
    masquerade_address = "192.168.1.100"

    def on_file_received(self, file: str) -> None:
        folder = Path(self.authorizer.get_home_dir(self.username))
        prune(folder)

    def on_incomplete_file_received(self, file: str) -> None:
        Path(file).unlink(missing_ok=True)


def main() -> None:
    config = json.loads(CONFIG.read_text())
    users = config["users"]
    if {entry["folder"] for entry in users} != CAMERAS:
        raise ValueError("Every configured camera must have one dedicated folder")
    authorizer = DummyAuthorizer()
    for entry in users:
        folder = ROOT / entry["folder"]
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"Missing camera folder: {folder}")
        prune(folder)
        authorizer.add_user(entry["user"], entry["password"], str(folder), perm="elrwm")
    ReolinkHandler.authorizer = authorizer
    server = FTPServer((os.environ["FTP_HOST"], int(os.environ["FTP_PORT"])), ReolinkHandler)
    server.max_cons = 32
    server.max_cons_per_ip = 4
    server.serve_forever()


if __name__ == "__main__":
    main()
