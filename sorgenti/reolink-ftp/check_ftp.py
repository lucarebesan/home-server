"""Smoke-test each FTPS account without displaying credentials."""

import io
import json
import ssl
from ftplib import FTP_TLS
from pathlib import Path


config = json.loads(Path("/home/home/.config/reolink-ftp/accounts.json").read_text())
for entry in config["users"]:
    with FTP_TLS(context=ssl._create_unverified_context()) as ftp:
        ftp.connect("192.168.1.100", 2121, timeout=10)
        ftp.login(entry["user"], entry["password"])
        ftp.prot_p()
        ftp.storbinary("STOR .codex-ftps-test", io.BytesIO(b"test\n"))
    (Path("/home/home/REOLINK") / entry["folder"] / ".codex-ftps-test").unlink()
    print(entry["folder"], "FTPS OK")
