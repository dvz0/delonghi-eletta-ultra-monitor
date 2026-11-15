"""AWS IoT device shadows for My Coffee Lounge.

MQTT 5 over WSS with a custom authorizer.
"""

from __future__ import annotations

import asyncio
import json
import re
import secrets
import time
from typing import Any

import aiohttp

from .errors import AuthRejected

AWS_IOT_BROKER = "a2612mo23mfrw1-ats.iot.eu-central-1.amazonaws.com"
AWS_IOT_AUTHORIZER = "dlg-prod-token-authorizer"
_AUTHORIZER_QUERY = f"x-amz-customauthorizer-name={AWS_IOT_AUTHORIZER}"
_APP_CLIENT_PREFIX = "dlg-appliance-kit-android-"

SHADOWS = (
    "MachineStatus",
    "MachineCapabilities",
    "BrewingStatisticsTotals",
    "MachineSettings",
)

# Never expose these segments in the public monitor API / UI.
SENSITIVE_SEGMENTS = frozenset(
    {
        "sn",
        "serial",
        "serialno",
        "serialnumber",
        "blepasscode",
        "apikey",
        "jwt",
        "email",
        "password",
    }
)

_CONNECT = 1
_CONNACK = 2
_PUBLISH = 3
_SUBSCRIBE = 8
_MQTT5_NO_PROPERTIES = b"\x00"


def _enc_len(length: int) -> bytes:
    out = bytearray()
    while True:
        byte = length % 128
        length //= 128
        if length:
            byte |= 0x80
        out.append(byte)
        if not length:
            return bytes(out)


def _enc_str(value: str) -> bytes:
    raw = value.encode("utf-8")
    return len(raw).to_bytes(2, "big") + raw


def _mqtt_connect(*, client_id: str, username: str, password: str) -> bytes:
    flags = 0x02 | 0x80 | 0x40  # clean start + user + pass
    body = _enc_str("MQTT") + bytes([5, flags, 0, 60]) + _MQTT5_NO_PROPERTIES
    body += _enc_str(client_id) + _enc_str(username) + _enc_str(password)
    return bytes([_CONNECT << 4]) + _enc_len(len(body)) + body


def _mqtt_subscribe(packet_id: int, topics: list[str]) -> bytes:
    body = packet_id.to_bytes(2, "big") + _MQTT5_NO_PROPERTIES
    for topic in topics:
        body += _enc_str(topic) + bytes([0])
    return bytes([(_SUBSCRIBE << 4) | 0x02]) + _enc_len(len(body)) + body


def _mqtt_publish(topic: str, payload: str, packet_id: int) -> bytes:
    body = _enc_str(topic) + packet_id.to_bytes(2, "big") + _MQTT5_NO_PROPERTIES + payload.encode()
    return bytes([(_PUBLISH << 4) | 0x02]) + _enc_len(len(body)) + body


def _skip_props(payload: bytes, pos: int) -> int:
    length = 0
    mult = 1
    while True:
        byte = payload[pos]
        length += (byte & 0x7F) * mult
        mult *= 128
        pos += 1
        if not byte & 0x80:
            break
    return pos + length


class _Reader:
    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> None:
        self._buf.extend(data)

    def next(self) -> tuple[int, int, bytes] | None:
        if len(self._buf) < 2:
            return None
        ptype = self._buf[0] >> 4
        flags = self._buf[0] & 0x0F
        idx = 1
        length = 0
        mult = 1
        while True:
            if idx >= len(self._buf):
                return None
            byte = self._buf[idx]
            length += (byte & 0x7F) * mult
            mult *= 128
            idx += 1
            if not byte & 0x80:
                break
        if len(self._buf) < idx + length:
            return None
        payload = bytes(self._buf[idx : idx + length])
        del self._buf[: idx + length]
        return ptype, flags, payload


def _publish_parts(flags: int, payload: bytes) -> tuple[str, str]:
    topic_len = int.from_bytes(payload[:2], "big")
    topic = payload[2 : 2 + topic_len].decode()
    pos = 2 + topic_len
    if flags & 0x06:
        pos += 2
    pos = _skip_props(payload, pos)
    return topic, payload[pos:].decode(errors="replace")


def flatten_reported(document: dict[str, Any], *, max_entries: int = 120) -> dict[str, Any]:
    reported = document.get("state", {}).get("reported")
    if not isinstance(reported, dict):
        reported = document if isinstance(document, dict) else {}
    flat: dict[str, Any] = {}

    def walk(prefix: str, node: Any, depth: int) -> None:
        if len(flat) >= max_entries:
            return
        if isinstance(node, dict) and depth < 8:
            for key, value in node.items():
                walk(f"{prefix}.{key}" if prefix else str(key), value, depth + 1)
        elif isinstance(node, (str, int, float, bool)) or node is None:
            flat[prefix] = node
        else:
            flat[prefix] = json.dumps(node, separators=(",", ":"), default=str)

    walk("", reported, 0)
    return flat


async def fetch_shadows(
    *,
    thing_name: str,
    jwt: str,
    timeout: float = 45.0,
    shadows: tuple[str, ...] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Return ({shadow_name: document}, {shadow_name: error})."""
    names = shadows or SHADOWS
    url = f"wss://{AWS_IOT_BROKER}/mqtt?{_AUTHORIZER_QUERY}"
    client_id = f"{_APP_CLIENT_PREFIX}{secrets.token_hex(8)}"
    username = _AUTHORIZER_QUERY
    results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    timeout_cfg = aiohttp.ClientTimeout(total=timeout)
    async with aiohttp.ClientSession(timeout=timeout_cfg) as session:
        ws = await session.ws_connect(url, protocols=("mqttv5", "mqtt"), heartbeat=30)
        try:
            await ws.send_bytes(_mqtt_connect(client_id=client_id, username=username, password=jwt))
            msg = await ws.receive(timeout=15)
            if msg.type != aiohttp.WSMsgType.BINARY:
                raise RuntimeError(f"expected CONNACK binary, got {msg.type!r}")
            reader = _Reader()
            reader.feed(msg.data)
            pkt = reader.next()
            if not pkt or pkt[0] != _CONNACK or len(pkt[2]) < 2 or pkt[2][1] != 0:
                rc = pkt[2][1] if pkt and len(pkt[2]) >= 2 else -1
                raise AuthRejected(f"MQTT CONNACK refused rc={rc}")

            sub_topics: list[str] = []
            for shadow in names:
                base = f"$aws/things/{thing_name}/shadow/name/{shadow}"
                sub_topics.extend([f"{base}/get/accepted", f"{base}/get/rejected"])
            await ws.send_bytes(_mqtt_subscribe(1, sub_topics))

            await asyncio.sleep(0.3)
            for i, shadow in enumerate(names, start=2):
                topic = f"$aws/things/{thing_name}/shadow/name/{shadow}/get"
                await ws.send_bytes(_mqtt_publish(topic, "{}", i))

            deadline = time.monotonic() + min(timeout - 5, 35)
            while time.monotonic() < deadline and len(results) + len(errors) < len(names):
                remaining = deadline - time.monotonic()
                msg = await ws.receive(timeout=max(0.5, remaining))
                if msg.type != aiohttp.WSMsgType.BINARY:
                    if msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                        break
                    continue
                reader.feed(msg.data)
                while True:
                    pkt = reader.next()
                    if not pkt:
                        break
                    ptype, flags, payload = pkt
                    if ptype != _PUBLISH:
                        continue
                    topic, body = _publish_parts(flags, payload)
                    for shadow in names:
                        if f"/name/{shadow}/get/accepted" in topic:
                            try:
                                doc = json.loads(body)
                                results[shadow] = doc if isinstance(doc, dict) else {"value": doc}
                            except json.JSONDecodeError:
                                errors[shadow] = "unparsable shadow"
                        elif f"/name/{shadow}/get/rejected" in topic:
                            errors[shadow] = (body[:160] or "rejected")
        finally:
            await ws.close()

    for shadow in names:
        if shadow not in results and shadow not in errors:
            errors[shadow] = "no response (timeout)"

    if not results:
        raise RuntimeError(f"shadow fetch failed: {errors}")
    return results, errors


def project_statistics(document: dict[str, Any]) -> dict[str, Any]:
    """Pull brew counters out of BrewingStatisticsTotals (lists stay structured)."""
    reported = (document.get("state") or {}).get("reported")
    if not isinstance(reported, dict):
        return {}
    out: dict[str, Any] = {}
    for key in ("Brew", "Stopped", "InError"):
        value = reported.get(key)
        if isinstance(value, int):
            out[key] = value
    time_of_day = reported.get("TimeOfDay")
    if isinstance(time_of_day, dict):
        for key, value in time_of_day.items():
            if isinstance(value, int):
                out[str(key)] = value
    for row in reported.get("Clusters") or []:
        if not isinstance(row, dict) or not isinstance(row.get("Brew"), int):
            continue
        name = str(row.get("Name") or "").strip()
        if name:
            out[f"cluster.{name}"] = row["Brew"]
    recipes = [
        row
        for row in (reported.get("Recipes") or [])
        if isinstance(row, dict) and isinstance(row.get("Brew"), int) and row["Brew"] > 0
    ]
    recipes.sort(key=lambda row: row["Brew"], reverse=True)
    for row in recipes:
        out[f"recipe.{row.get('ID')}"] = row["Brew"]
    for key in ("CustomRecipes", "CoffeeMoments", "ExtraShot", "Aroma", "Length", "BeanAdapt"):
        _merge_counts(out, key, reported.get(key))
    for key in ("Day", "Month", "Year", "Profile"):
        value = reported.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            out[key] = value
    return out


_VISIBILITY_KEY = re.compile(r"id_(\d+)$")


def project_visibility(document: dict[str, Any]) -> list[int]:
    """Recipe IDs the machine marks as visible on its menu (1 = shown)."""
    reported = (document.get("state") or {}).get("reported")
    if not isinstance(reported, dict):
        return []
    visible: list[int] = []
    for key, value in reported.items():
        match = _VISIBILITY_KEY.fullmatch(str(key))
        if match and value in (1, True):
            visible.append(int(match.group(1)))
    visible.sort()
    return visible


def _merge_counts(out: dict[str, Any], prefix: str, node: Any) -> None:
    """Copy integer counters, including one level of {Name, Brew} lists."""
    if isinstance(node, bool) or node is None:
        return
    if isinstance(node, (int, float)):
        out[prefix] = node
        return
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{prefix}.{key}"
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[child] = value
            elif isinstance(value, dict):
                _merge_counts(out, child, value)
        return
    if isinstance(node, list):
        for row in node:
            if not isinstance(row, dict) or not isinstance(row.get("Brew"), int):
                continue
            name = row.get("Name", row.get("ID"))
            if name is not None and str(name).strip():
                out[f"{prefix}.{name}"] = row["Brew"]


_LIFTED_SETTINGS = (
    "DecalPerc",
    "FilterUsagePerc",
    "GroundCntPerc",
    "CoffeeGroundsCnt",
    "CalcTotCnt",
    "FilterTotCnt",
    "WaterHardness",
)


def project_settings(document: dict[str, Any]) -> dict[str, Any]:
    """All non-secret MachineSettings leaves, plus the short keys the meters use."""
    flat = scrub_flat(flatten_reported(document, max_entries=400))
    for key, value in list(flat.items()):
        if not key.startswith("NotEditable.") or key.count(".") != 1:
            continue
        short = key.split(".", 1)[1]
        if short in _LIFTED_SETTINGS and isinstance(value, (int, float)) and not isinstance(value, bool):
            flat[short] = value
    return flat


def project_maintenance(document: dict[str, Any]) -> dict[str, Any]:
    """Lifetime maintenance figures live under MachineSettings.NotEditable."""
    reported = (document.get("state") or {}).get("reported")
    if not isinstance(reported, dict):
        return {}
    source = reported.get("NotEditable")
    if not isinstance(source, dict):
        source = reported
    keys = (
        "DecalPerc",
        "FilterUsagePerc",
        "GroundCntPerc",
        "CoffeeGroundsCnt",
        "CalcTotCnt",
        "FilterTotCnt",
        "WaterHardness",
    )
    return {key: source[key] for key in keys if isinstance(source.get(key), (int, float))}


def scrub_flat(flat: dict[str, Any]) -> dict[str, Any]:
    """Drop sensitive identifiers from flattened shadow maps."""
    out: dict[str, Any] = {}
    for key, value in flat.items():
        segments = ["".join(c for c in part.lower() if c.isalnum()) for part in key.split(".")]
        if any(seg in SENSITIVE_SEGMENTS for seg in segments):
            continue
        out[key] = value
    return out
