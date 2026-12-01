"""Prepare private FTPS accounts for the three indoor Reolink cameras."""

import argparse
import json
import os
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile


FOLDERS = ("Interno_Divano", "Interno_Garage", "Interno_Sottotetto")
ROOT = Path("/home/home/REOLINK")
ACCOUNTS = Path("/home/home/.config/reolink-ftp/accounts.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Create the missing accounts")
    args = parser.parse_args()
    config = json.loads(ACCOUNTS.read_text())
    users = config["users"]
    current_folders = {item["folder"] for item in users}
    usernames = {item["user"] for item in users}
    missing = [folder for folder in FOLDERS if folder not in current_folders]
    for folder in missing:
        path = ROOT / folder
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise SystemExit(f"Invalid camera folder: {folder}")
        if f"cam_{folder.lower()}" in usernames:
            raise SystemExit(f"FTPS username already used for a different folder: {folder}")
    if not args.apply or not missing:
        print("Indoor accounts to create:", ", ".join(missing) or "none")
        return
    for folder in missing:
        (ROOT / folder).mkdir(mode=0o700, exist_ok=True)
        users.append({"folder": folder, "user": f"cam_{folder.lower()}",
                      "password": secrets.token_urlsafe(24)})
    with NamedTemporaryFile(mode="w", dir=ACCOUNTS.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(config, stream)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(ACCOUNTS)
        finally:
            temporary.unlink(missing_ok=True)
    print("Created indoor FTPS accounts:", ", ".join(missing))


if __name__ == "__main__":
    main()
