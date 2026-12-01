#!/usr/bin/env python3
"""Client locale per l'API Iliadbox, senza password del pannello."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import ssl
import sys
from urllib import error, request


BOX = "http://192.168.1.254"
APP_ID = "it.lrhub.codex.minipc"
CONFIG_DIR = Path.home() / ".config" / "iliadbox-codex"
CREDENTIALS = CONFIG_DIR / "credentials.json"
CA_FILE = Path(__file__).resolve().with_name("iliadbox-ecc-root.pem")


def api_call(base, path, method="GET", body=None, token=None, context=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Fbx-App-Auth"] = token
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, context=context, timeout=10) as response:
            result = json.load(response)
    except error.HTTPError as exc:
        try:
            detail = json.load(exc)
            raise RuntimeError(f"HTTP {exc.code}: {detail.get('error_code', detail.get('msg', 'errore API'))}") from exc
        except ValueError:
            raise RuntimeError(f"HTTP {exc.code}") from exc
    if not result.get("success"):
        raise RuntimeError(result.get("error_code", result.get("msg", "errore API")))
    return result.get("result")


def endpoint():
    with request.urlopen(BOX + "/api_version", timeout=10) as response:
        info = json.load(response)
    domain = info["api_domain"]
    if not domain.endswith(".ibxos.it") or "/" in domain:
        raise RuntimeError("Dominio API inatteso")
    port = int(info["https_port"])
    version = int(str(info["api_version"]).split(".")[0])
    context = ssl.create_default_context(cafile=CA_FILE)
    # La CA Iliadbox non include Authority Key Identifier: OpenSSL in modalità
    # strict la rifiuta, pur validando correttamente catena e nome host.
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return f"https://{domain}:{port}/api/v{version}", context


def save_credentials(data, replace=False):
    CONFIG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    target = CREDENTIALS.with_suffix(".new") if replace else CREDENTIALS
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle)
        handle.write("\n")
    if replace:
        os.replace(target, CREDENTIALS)


def load_credentials():
    with CREDENTIALS.open() as handle:
        return json.load(handle)


def session(base, context):
    creds = load_credentials()
    challenge = api_call(base, "/login/", context=context)["challenge"]
    password = hmac.new(creds["app_token"].encode(), challenge.encode(), hashlib.sha1).hexdigest()
    result = api_call(base, "/login/session/", method="POST",
                      body={"app_id": APP_ID, "app_version": "1.0", "password": password},
                      context=context)
    return result["session_token"], result.get("permissions", {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    auth = sub.add_parser("authorize", help="richiedi autorizzazione al box; token salvato privatamente")
    auth.add_argument("--retry", action="store_true", help="ripeti solo dopo timeout o diniego")
    sub.add_parser("status", help="controlla autorizzazione pendente")
    sub.add_parser("devices", help="elenca i dispositivi noti alla Iliadbox")
    sub.add_parser("permissions", help="mostra i permessi concessi")
    args = parser.parse_args()
    base, context = endpoint()
    if args.command == "authorize":
        replace = CREDENTIALS.exists()
        if replace:
            if not args.retry:
                raise RuntimeError("Credenziali già presenti: usa status oppure authorize --retry")
            old = api_call(base, f"/login/authorize/{load_credentials()['track_id']}", context=context)
            if old["status"] in ("pending", "granted"):
                raise RuntimeError(f"Autorizzazione ancora {old['status']}: non la sostituisco")
        result = api_call(base, "/login/authorize/", method="POST", body={
            "app_id": APP_ID, "app_name": "Codex minipc", "app_version": "1.0",
            "device_name": "minipc"}, context=context)
        save_credentials({"app_token": result["app_token"], "track_id": result["track_id"]}, replace)
        print("Richiesta inviata alla Iliadbox. Approva dal display del box.")
    elif args.command == "status":
        result = api_call(base, f"/login/authorize/{load_credentials()['track_id']}", context=context)
        print(result["status"])
    else:
        token, permissions = session(base, context)
        if args.command == "permissions":
            print(json.dumps(permissions, ensure_ascii=False, sort_keys=True))
        else:
            interfaces = api_call(base, "/lan/browser/interfaces/", token=token, context=context)
            hosts = []
            for interface in interfaces:
                for host in api_call(base, f"/lan/browser/{interface['name']}/", token=token, context=context) or []:
                    ips = [item["addr"] for item in host.get("l3connectivities", []) if item.get("af") == "ipv4"]
                    hosts.append({"name": host.get("primary_name"), "ips": ips,
                                  "active": host.get("active", False), "reachable": host.get("reachable", False)})
            print(json.dumps(hosts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        sys.exit(1)
