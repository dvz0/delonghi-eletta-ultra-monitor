"""My Coffee Lounge device directory (AWS API Gateway)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .errors import AuthRejected

AWS_REST = "https://8q8c9xktb0.execute-api.eu-central-1.amazonaws.com/dlg-prod"
_SERIAL_KEYS = ("serialNumber", "serial_number", "serial", "serialNo", "SerialNo")
_NAME_KEYS = ("machineName", "machine_name", "thingName", "name")


@dataclass(frozen=True)
class CloudMachine:
    serial: str
    machine_name: str
    model: str


def list_machines(jwt: str) -> list[CloudMachine]:
    req = urllib.request.Request(f"{AWS_REST}/devices", method="GET")
    req.add_header("Authorization", f"Bearer {jwt}")
    req.add_header("source", "mycoffeelounge")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:200]
        message = f"/devices HTTP {exc.code}: {body}"
        if _jwt_rejected(exc.code, body):
            raise AuthRejected(message) from exc
        raise RuntimeError(message) from exc

    records: list[dict] = []
    if isinstance(payload, dict):
        for key in ("ownedByMe", "sharedToMe", "devices", "items", "result", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                records.extend(x for x in val if isinstance(x, dict))
    elif isinstance(payload, list):
        records = [x for x in payload if isinstance(x, dict)]

    out: list[CloudMachine] = []
    for rec in records:
        serial = next((str(rec[k]) for k in _SERIAL_KEYS if rec.get(k)), "")
        name = next((str(rec[k]) for k in _NAME_KEYS if rec.get(k)), "")
        model = str(rec.get("machineModel") or rec.get("model") or "")
        if serial and name:
            out.append(CloudMachine(serial=serial, machine_name=name, model=model))
    return out


def _jwt_rejected(code: int, body: str) -> bool:
    if code == 401:
        return True
    lowered = body.lower()
    if "explicit deny" in lowered:
        return False
    return code == 403 and any(
        phrase in lowered for phrase in ("expired", "token", "unauthorized", "not authorized")
    )


def find_machine(jwt: str, serial: str) -> CloudMachine | None:
    machines = list_machines(jwt)
    serial_cf = serial.casefold()
    for m in machines:
        if m.serial.casefold() == serial_cf:
            return m
    # One machine on the account: use it even if the sticker serial
    # does not match the directory string character for character.
    if len(machines) == 1:
        return machines[0]
    return None
