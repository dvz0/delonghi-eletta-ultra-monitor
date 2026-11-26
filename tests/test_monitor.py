import asyncio
import base64
import json
import time

from app.cloud import scrub_flat
from app.config import Settings
from app.gigya import jwt_is_fresh
from app.monitor import MonitorService, Snapshot, _derive_alerts


def _token(exp: int) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).rstrip(b"=").decode()
    return f"header.{body}.sig"


def test_alert_codes_are_canonical():
    alerts = _derive_alerts(
        {"alarms.Waste": True, "alarms.Bubble": True, "DecalPerc": 92, "FilterUsagePerc": 10},
    )
    assert alerts == ["waste_full", "high_decal_perc:92", "alarms.Bubble"]


def test_jwt_is_reused_until_the_last_day(monkeypatch):
    calls = {"n": 0}

    def fake_login(email, password, *, preferred_pool="EU"):
        calls["n"] += 1
        return "EU", _token(int(time.time()) + 10 * 24 * 3600)

    monkeypatch.setattr("app.monitor.gigya.login_and_jwt", fake_login)
    service = MonitorService(Settings(mcl_email="a@example.com", mcl_password="secret", mcl_serial="SERIAL"))

    async def run():
        await service._session()
        await service._session()

    asyncio.run(run())
    assert calls["n"] == 1
    assert jwt_is_fresh(service._jwt or "")


def test_jwt_renews_inside_the_last_day(monkeypatch):
    calls = {"n": 0}

    def fake_login(email, password, *, preferred_pool="EU"):
        calls["n"] += 1
        return "EU", _token(int(time.time()) + 10 * 24 * 3600)

    monkeypatch.setattr("app.monitor.gigya.login_and_jwt", fake_login)
    service = MonitorService(Settings(mcl_email="a@example.com", mcl_password="secret", mcl_serial="SERIAL"))
    service._jwt = _token(int(time.time()) + 2 * 3600)
    service._pool = "EU"
    asyncio.run(service._session())
    assert calls["n"] == 1
    assert not jwt_is_fresh(_token(int(time.time()) + 2 * 3600))


def test_serial_and_ble_passcode_stay_out_of_the_api():
    secret_serial = "SECRET-SERIAL-123456789"
    flat = scrub_flat({
        "SN": secret_serial,
        "BlePassCode": "9999",
        "serialNumber": secret_serial,
        "MAC": "aa:bb:cc:dd:ee:ff",
        "Status": "Idle",
    })
    published = json.dumps(flat)
    assert "SN" not in flat
    assert "BlePassCode" not in flat
    assert "serialNumber" not in flat
    assert secret_serial not in published
    assert "9999" not in published
    assert flat["MAC"] == "aa:bb:cc:dd:ee:ff"
    assert flat["Status"] == "Idle"

    thing = "EUPDL01COF000000057115EXTRA"
    snap = Snapshot(serial=secret_serial, machine_name=thing)
    public = json.dumps(snap.to_public_dict())
    assert secret_serial not in public
    assert thing not in public
