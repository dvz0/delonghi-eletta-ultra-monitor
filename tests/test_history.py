from app.history import HistoryStore, KEEP
from app.monitor import Snapshot


def test_history_records_a_change_once(tmp_path):
    store = HistoryStore(str(tmp_path))
    idle = Snapshot(updated_at=10, lan_ok=True, cloud_ok=True, status={"Status": "Idle", "CurrMode": 7})
    again = Snapshot(updated_at=20, lan_ok=True, cloud_ok=True, status={"Status": "Idle", "CurrMode": 7})
    down = Snapshot(updated_at=30, lan_ok=False, cloud_ok=True, status={"Status": "Idle", "CurrMode": 7})

    assert len(store.record(idle)) == 1
    assert len(store.record(again)) == 1
    rows = store.record(down)
    assert [row["lan"] for row in rows] == [False, True]
    assert rows[0]["t"] == 30_000
    assert rows[0]["state"] == "Idle"
    assert rows[0]["mode"] == 7


def test_history_keeps_the_latest_forty(tmp_path):
    store = HistoryStore(str(tmp_path))
    rows = []
    for index in range(KEEP + 5):
        snap = Snapshot(
            updated_at=index + 1,
            lan_ok=True,
            cloud_ok=True,
            status={"Status": f"S{index}", "CurrMode": index},
        )
        rows = store.record(snap)
    assert len(rows) == KEEP
    assert rows[0]["state"] == f"S{KEEP + 4}"
