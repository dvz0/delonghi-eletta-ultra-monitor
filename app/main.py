"""Eletta Ultra monitor — FastAPI + static web UI."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .monitor import MonitorService

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "frontend" / "dist"
settings = get_settings()
monitor = MonitorService(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()

    async def loop() -> None:
        # Initial refresh; failures stay in snapshot.error fields
        await monitor.refresh()
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=max(30, settings.refresh_seconds))
            except TimeoutError:
                await monitor.refresh()

    task = asyncio.create_task(loop())
    yield
    stop.set()
    await task


app = FastAPI(title="Eletta Monitor", version="0.1.0", lifespan=lifespan)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}


@app.get("/api/snapshot")
async def snapshot() -> dict:
    return monitor.snapshot.to_public_dict()


@app.post("/api/refresh")
async def refresh() -> dict:
    snap = await monitor.refresh()
    return snap.to_public_dict()


@app.get("/", response_model=None)
async def index() -> FileResponse | HTMLResponse:
    page = DIST_DIR / "index.html"
    if not page.is_file():
        return HTMLResponse(
            "UI is not built. From frontend/, run npm ci && npm run build.",
            status_code=503,
        )
    return FileResponse(page)


if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8787, reload=False)


if __name__ == "__main__":
    run()
