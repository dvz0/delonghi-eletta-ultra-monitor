"""Small SQLite log of status changes. At most 40 rows."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

KEEP = 40


def _signature(snap: Any) -> str:
    payload = {
        "state": snap.status.get("Status") or "",
        "mode": snap.status.get("CurrMode"),
        "dispensing": snap.status.get("BeverageDispensing") or 0,
        "alerts": sorted(snap.alerts),
        "lan": bool(snap.lan_ok),
        "cloud": bool(snap.cloud_ok),
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


class HistoryStore:
    def __init__(self, directory: str) -> None:
        self.path = Path(directory) / "history.db"

    def record(self, snap: Any) -> list[dict[str, Any]]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        signature = _signature(snap)
        with sqlite3.connect(self.path) as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at REAL NOT NULL,
                    state TEXT NOT NULL,
                    mode INTEGER,
                    dispensing INTEGER NOT NULL,
                    alerts TEXT NOT NULL,
                    lan_ok INTEGER NOT NULL,
                    cloud_ok INTEGER NOT NULL,
                    signature TEXT NOT NULL
                )
                """
            )
            latest = db.execute(
                "SELECT signature FROM history ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if latest is None or latest[0] != signature:
                mode = snap.status.get("CurrMode")
                db.execute(
                    """
                    INSERT INTO history (
                        recorded_at, state, mode, dispensing, alerts, lan_ok, cloud_ok, signature
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snap.updated_at,
                        str(snap.status.get("Status") or ""),
                        int(mode) if isinstance(mode, int) and not isinstance(mode, bool) else None,
                        int(snap.status.get("BeverageDispensing") or 0),
                        json.dumps(sorted(snap.alerts)),
                        int(bool(snap.lan_ok)),
                        int(bool(snap.cloud_ok)),
                        signature,
                    ),
                )
                db.execute(
                    """
                    DELETE FROM history
                    WHERE id NOT IN (
                        SELECT id FROM history ORDER BY id DESC LIMIT ?
                    )
                    """,
                    (KEEP,),
                )
            rows = db.execute(
                """
                SELECT recorded_at, state, mode, dispensing, alerts, lan_ok, cloud_ok, signature
                FROM history
                ORDER BY id DESC
                LIMIT ?
                """,
                (KEEP,),
            ).fetchall()
        return [_row(row) for row in rows]


def _row(row: tuple[Any, ...]) -> dict[str, Any]:
    recorded_at, state, mode, dispensing, alerts, lan_ok, cloud_ok, signature = row
    return {
        "t": int(float(recorded_at) * 1000),
        "state": state,
        "mode": mode,
        "dispensing": dispensing,
        "alerts": json.loads(alerts),
        "lan": bool(lan_ok),
        "cloud": bool(cloud_ok),
        "sig": signature,
    }
