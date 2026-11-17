"""Orchestrates Gigya → directory → LAN probe → cloud shadows."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from . import cloud, devices, gigya, lan
from .config import Settings
from .errors import AuthRejected
from .history import HistoryStore


@dataclass
class Snapshot:
    updated_at: float = 0.0
    pool: str = ""
    serial: str = ""
    model: str = ""
    machine_name: str = ""
    lan_ok: bool = False
    lan_auth_verb: str = ""
    lan_connection_id: int | None = None
    lan_error: str | None = None
    cloud_ok: bool = False
    cloud_error: str | None = None
    status: dict[str, Any] = field(default_factory=dict)
    capabilities: dict[str, Any] = field(default_factory=dict)
    statistics: dict[str, Any] = field(default_factory=dict)
    settings_flat: dict[str, Any] = field(default_factory=dict)
    visible_recipes: list[int] = field(default_factory=list)
    shadow_errors: dict[str, str] = field(default_factory=dict)
    raw_shadows: dict[str, Any] = field(default_factory=dict)
    alerts: list[str] = field(default_factory=list)
    control_enabled: bool = False
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "updated_at": self.updated_at,
            "pool": self.pool,
            "serial_redacted": _redact(self.serial),
            "model": self.model,
            "machine_name_redacted": _redact(self.machine_name, keep=12),
            "summary": {
                "state": self.status.get("Status"),
                "mode": self.status.get("CurrMode"),
                "dispensing": self.status.get("BeverageDispensing"),
                "water_ok": not bool(self.status.get("alarms.TankLevel"))
                and self.status.get("peripherals.TankPresence") is not False
                and self.status.get("peripherals.WaterTankLow") is not True,
                "grounds_ok": self.status.get("alarms.Waste") is not True,
                "descale_alarm": self.status.get("alarms.Descale") is True,
            },
            "lan": {
                "ok": self.lan_ok,
                "auth_verb": self.lan_auth_verb,
                "connection_id": self.lan_connection_id,
                "error": self.lan_error,
            },
            "cloud": {
                "ok": self.cloud_ok,
                "error": self.cloud_error,
                "shadow_errors": self.shadow_errors,
            },
            "status": self.status,
            "capabilities": self.capabilities,
            "statistics": self.statistics,
            "settings": self.settings_flat,
            "visible_recipes": self.visible_recipes,
            "alerts": self.alerts,
            "history": self.history,
            "control_enabled": self.control_enabled,
        }


def _redact(value: str, keep: int = 4) -> str:
    if len(value) > keep * 2:
        return f"{value[:keep]}…{value[-keep:]}"
    return value or ""


def _derive_alerts(*maps: dict[str, Any]) -> list[str]:
    """Canonical alert codes. The UI translates them."""
    merged: dict[str, Any] = {}
    for m in maps:
        merged.update(m)
    alerts: list[str] = []
    mapping = {
        "alarms.Filter": "water_filter",
        "alarms.Clean": "clean_required",
        "alarms.NoCoffee": "no_coffee",
        "alarms.Waste": "waste_full",
        "alarms.TankLevel": "water_level",
        "alarms.Descale": "descale_needed",
        "alarms.TankPresence": "water_tank",
        "alarms.General": "general_fault",
        "alarms.GroundFine": "grind_too_fine",
        "peripherals.WaterTankLow": "water_low",
        "DecalPerc": "high_decal_perc",
        "FilterUsagePerc": "high_filter_perc",
        "GroundCntPerc": "grounds_almost_full",
    }
    for key, code in mapping.items():
        val = merged.get(key)
        if key.endswith("Perc"):
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 90:
                shown = int(val) if float(val).is_integer() else val
                alerts.append(f"{code}:{shown}")
            continue
        if val is True or val == "true" or val == 1:
            alerts.append(code)
    for key, val in merged.items():
        if key.startswith("alarms.") and key not in mapping and (val is True or val == "true"):
            alerts.append(key)
    return alerts


class MonitorService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.snapshot = Snapshot()
        self._lock = asyncio.Lock()
        self._jwt: str | None = None
        self._pool: str = settings.mcl_pool or "EU"
        self._machine: devices.CloudMachine | None = None
        self._history = HistoryStore(settings.data_dir)

    def _keep(self, snap: Snapshot) -> Snapshot:
        snap.history = self._history.record(snap)
        self.snapshot = snap
        return snap

    async def refresh(self) -> Snapshot:
        async with self._lock:
            return await self._refresh_unlocked()

    async def _refresh_unlocked(self) -> Snapshot:
        try:
            return await self._build_snapshot()
        except AuthRejected:
            self._jwt = None
            self._machine = None
            try:
                return await self._build_snapshot()
            except AuthRejected as again:
                snap = Snapshot(
                    serial=self.settings.mcl_serial,
                    updated_at=time.time(),
                    control_enabled=self.settings.control_enabled,
                    cloud_error=f"Auth: {again}",
                )
                return self._keep(snap)

    async def _session(self) -> tuple[str, str]:
        if self._jwt and gigya.jwt_is_fresh(self._jwt):
            return self._pool, self._jwt
        pool, jwt = await asyncio.to_thread(
            gigya.login_and_jwt,
            self.settings.mcl_email,
            self.settings.mcl_password,
            preferred_pool=self.settings.mcl_pool or "EU",
        )
        self._jwt = jwt
        self._pool = pool
        return pool, jwt

    async def _build_snapshot(self) -> Snapshot:
        s = self.settings
        snap = Snapshot(
            serial=s.mcl_serial,
            updated_at=time.time(),
            control_enabled=s.control_enabled,
        )
        if not s.mcl_email or not s.mcl_password or not s.mcl_serial:
            snap.cloud_error = "Missing MCL_EMAIL / MCL_PASSWORD / MCL_SERIAL in .env"
            return self._keep(snap)

        try:
            pool, jwt = await self._session()
            snap.pool = pool
        except Exception as exc:  # noqa: BLE001
            snap.cloud_error = f"Gigya: {exc}"
            return self._keep(snap)

        try:
            machine = self._machine
            if machine is None:
                machine = await asyncio.to_thread(devices.find_machine, jwt, s.mcl_serial)
                if machine is not None:
                    self._machine = machine
            if machine is None:
                snap.cloud_error = "Serial not found in /devices (account has no matching machine)"
            else:
                snap.model = machine.model
                snap.machine_name = machine.machine_name
                snap.serial = machine.serial
        except AuthRejected:
            raise
        except Exception as exc:  # noqa: BLE001
            snap.cloud_error = f"Directory: {exc}"

        # The sticker serial is what the LAN handshake accepts. The directory
        # serial can differ and makes the machine answer Response=KO.
        lan_result = await lan.authenticate(s.mcl_host, s.mcl_serial, jwt)
        snap.lan_ok = lan_result.ok
        snap.lan_auth_verb = lan_result.auth_verb
        snap.lan_connection_id = lan_result.connection_id
        snap.lan_error = lan_result.error
        if not lan_result.ok and lan_result.response:
            snap.lan_error = snap.lan_error or str(lan_result.response.get("Response"))

        if snap.machine_name:
            try:
                docs, shadow_errors = await cloud.fetch_shadows(thing_name=snap.machine_name, jwt=jwt)
                snap.shadow_errors = shadow_errors
                snap.raw_shadows = {k: True for k in docs}
                if "MachineStatus" in docs:
                    snap.status = cloud.scrub_flat(cloud.flatten_reported(docs["MachineStatus"]))
                if "MachineCapabilities" in docs:
                    snap.capabilities = cloud.scrub_flat(cloud.flatten_reported(docs["MachineCapabilities"]))
                if "BrewingStatisticsTotals" in docs:
                    snap.statistics = cloud.project_statistics(docs["BrewingStatisticsTotals"])
                if "MachineSettings" in docs:
                    snap.settings_flat = cloud.project_settings(docs["MachineSettings"])
                try:
                    visible_docs, visible_errors = await cloud.fetch_shadows(
                        thing_name=snap.machine_name,
                        jwt=jwt,
                        shadows=("DrinkVisibility",),
                        timeout=25,
                    )
                except AuthRejected:
                    raise
                except Exception as exc:  # noqa: BLE001
                    visible_docs, visible_errors = {}, {"DrinkVisibility": str(exc)}
                shadow_errors.update(visible_errors)
                snap.shadow_errors = shadow_errors
                if "DrinkVisibility" in visible_docs:
                    snap.visible_recipes = cloud.project_visibility(visible_docs["DrinkVisibility"])
                snap.alerts = _derive_alerts(snap.status, snap.statistics, snap.settings_flat)
                snap.cloud_ok = bool(docs)
            except AuthRejected:
                raise
            except Exception as exc:  # noqa: BLE001
                snap.cloud_error = f"Shadows: {exc}"
                snap.cloud_ok = False

        return self._keep(snap)
