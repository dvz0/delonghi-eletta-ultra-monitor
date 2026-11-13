"""LAN WebSocket AUTH (/ws/lan2lan)."""

from __future__ import annotations

import asyncio
import json
import ssl
from dataclasses import dataclass

import websockets


@dataclass(frozen=True)
class LanAuthResult:
    ok: bool
    connection_id: int | None
    auth_verb: str
    response: dict
    error: str | None = None


async def authenticate(host: str, serial: str, jwt: str) -> LanAuthResult:
    """Try AUTH then auth (Eletta Ultra often wants lowercase)."""
    sslctx = ssl.create_default_context()
    sslctx.check_hostname = False
    sslctx.verify_mode = ssl.CERT_NONE
    uri = f"wss://{host}/ws/lan2lan"
    last: dict = {}
    last_verb = "AUTH"
    for verb in ("AUTH", "auth"):
        last_verb = verb
        frame = json.dumps(
            {"Message": verb, "SerialNo": serial, "AuthToken": jwt},
            separators=(",", ":"),
        )
        try:
            async with websockets.connect(uri, ssl=sslctx, open_timeout=10, close_timeout=3) as ws:
                await ws.send(frame)
                raw = await asyncio.wait_for(ws.recv(), timeout=10)
                data = json.loads(raw)
                last = data
                if data.get("Response") == "OK" and isinstance(data.get("ConnectionId"), int):
                    return LanAuthResult(True, data["ConnectionId"], verb, data)
        except Exception as exc:  # noqa: BLE001
            return LanAuthResult(False, None, verb, last, error=f"{type(exc).__name__}: {exc}")
    return LanAuthResult(False, None, last_verb, last)
