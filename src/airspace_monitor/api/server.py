"""Web server for the map: serves the page and pushes snapshots over a WebSocket.

Replay a recording:  python -m airspace_monitor.api.server data/sessions/<session> --speed 10
Live from OpenSky:   python -m airspace_monitor.api.server --live --minutes 5
"""

import argparse
import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd
import uvicorn
from fastapi import APIRouter, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from airspace_monitor.anomaly.rules import AnomalyEvent
from airspace_monitor.api.alarms import known_at_s, session_alarms
from airspace_monitor.api.broadcast import Broadcaster
from airspace_monitor.api.messages import alarm_to_message, snapshot_to_message
from airspace_monitor.ingest.auth import TokenProvider, load_credentials
from airspace_monitor.ingest.opensky import TURKEY_BBOX, OpenSkyClient
from airspace_monitor.ingest.record import (
    POLL_INTERVAL_S,
    REQUEST_TIMEOUT_S,
    SESSIONS_DIR,
    StatesSource,
    record_session,
)
from airspace_monitor.ingest.replay import iter_snapshots
from airspace_monitor.ingest.storage import read_session

logger = logging.getLogger(__name__)

# web/ is at the repository root, three folders above this file (src/airspace_monitor/api/).
WEB_DIR = Path(__file__).resolve().parents[3] / "web"
# 10x: one recorded hour plays in 6 minutes, and the map still updates about once a second.
DEFAULT_SPEED = 10.0
# Live sessions are short on purpose: 60 min x 6 polls x 3 credits = 1080 of the 4000 daily.
DEFAULT_LIVE_MINUTES = 60.0


@dataclass(frozen=True)
class LiveConfig:
    """What live mode needs: where the data comes from, where it is saved, for how long."""

    source: StatesSource
    session_dir: Path
    duration_s: float
    poll_interval_s: float = POLL_INTERVAL_S


# The routes live on a router; create_app() builds a fresh app around them, so every test
# (and every run) gets its own app.state instead of sharing one global app.
router = APIRouter()


@router.get("/")
def index() -> FileResponse:
    """Serve the map page."""
    return FileResponse(WEB_DIR / "index.html")


@router.get("/health")
def health() -> dict[str, str]:
    """Tell a caller (or a monitoring tool) that the server is up."""
    return {"status": "ok"}


@router.websocket("/ws")
async def stream(websocket: WebSocket) -> None:
    """Tell the browser which mode we are in, then send it snapshots."""
    await websocket.accept()
    broadcaster: Broadcaster | None = websocket.app.state.broadcaster
    mode = "replay" if broadcaster is None else "live"
    try:
        await websocket.send_json({"type": "hello", "mode": mode})
        if broadcaster is None:
            await stream_replay(websocket)
        else:
            await broadcaster.add(websocket)
            # The browser sends nothing; waiting for a message is how we notice it leave.
            while True:
                await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info("Browser disconnected")
    finally:
        if broadcaster is not None:
            broadcaster.remove(websocket)


async def stream_replay(websocket: WebSocket) -> None:
    """Replay the loaded session to one browser: each snapshot, then the alarms known by then."""
    frame = websocket.app.state.frame
    speed = websocket.app.state.speed
    alarms: list[AnomalyEvent] = websocket.app.state.alarms
    next_alarm = 0
    previous_s: int | None = None
    for snapshot_time_s, rows in iter_snapshots(frame):
        if previous_s is not None and speed > 0:
            await asyncio.sleep((snapshot_time_s - previous_s) / speed)
        await websocket.send_json(snapshot_to_message(snapshot_time_s, rows))
        # After the snapshot, so the map already shows the aircraft an alarm points at.
        # alarms is sorted by known_at_s: nothing is sent before a live system could know it.
        while next_alarm < len(alarms) and known_at_s(alarms[next_alarm]) <= snapshot_time_s:
            await websocket.send_json(alarm_to_message(alarms[next_alarm]))
            next_alarm += 1
        previous_s = snapshot_time_s
    await websocket.send_json({"type": "end"})


async def run_live(live: LiveConfig, broadcaster: Broadcaster, stop: threading.Event) -> None:
    """Record from OpenSky in a worker thread and publish every new snapshot to all tabs."""
    loop = asyncio.get_running_loop()

    def on_snapshot(snapshot_time_s: int, rows: pd.DataFrame) -> None:
        # Runs in the worker thread: hand the message over to the server's event loop.
        message = snapshot_to_message(snapshot_time_s, rows)
        asyncio.run_coroutine_threadsafe(broadcaster.publish(message), loop)

    try:
        # record_session is ordinary blocking code (httpx, time.sleep). In a thread it cannot
        # freeze the event loop that serves the page and the WebSockets.
        await asyncio.to_thread(
            record_session,
            live.source,
            TURKEY_BBOX,
            live.session_dir,
            live.duration_s,
            poll_interval_s=live.poll_interval_s,
            on_snapshot=on_snapshot,
            stop=stop,
        )
    except Exception:
        # e.g. the network stayed down after every retry: keep serving, tell the browsers.
        logger.exception("Live polling stopped by an error")
    await broadcaster.publish({"type": "end"})


def create_app(
    frame: pd.DataFrame | None = None,
    speed: float = DEFAULT_SPEED,
    live: LiveConfig | None = None,
    alarms: list[AnomalyEvent] | None = None,
) -> FastAPI:
    """Build the web app: replay `frame` at `speed` (0 = no waiting) with its `alarms`
    (sorted by known_at_s), or go `live` (no alarms yet: the rules need whole histories).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if live is None:
            yield
            return
        stop = threading.Event()
        poller = asyncio.create_task(run_live(live, app.state.broadcaster, stop))
        yield
        # Server is shutting down: stop polling and wait for the last part file to be written.
        stop.set()
        await poller

    app = FastAPI(title="airspace-monitor", lifespan=lifespan)
    app.include_router(router)
    app.state.frame = frame
    app.state.speed = speed
    app.state.alarms = alarms or []
    app.state.broadcaster = Broadcaster() if live is not None else None
    return app


def main() -> None:
    """Command-line entry point: serve the map, replaying a recording or live."""
    parser = argparse.ArgumentParser(description="Serve the map of Turkish airspace.")
    parser.add_argument("session_dir", type=Path, nargs="?", help="recording to replay")
    parser.add_argument("--speed", type=float, default=DEFAULT_SPEED, help="1 = real time")
    parser.add_argument("--live", action="store_true", help="poll OpenSky (uses credits)")
    parser.add_argument("--minutes", type=float, default=DEFAULT_LIVE_MINUTES, help="live only")
    parser.add_argument("--credentials", type=Path, default=Path("credentials.json"))
    parser.add_argument("--port", type=int, default=8000)
    # 127.0.0.1 keeps the server private to this computer. Inside a container it must be
    # 0.0.0.0, or Docker cannot forward the published port to it.
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside a container")
    args = parser.parse_args()
    if args.live == (args.session_dir is not None):
        parser.error("give either a session_dir to replay or --live, not both")
    if args.speed < 0:
        parser.error("--speed must be >= 0")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request is too noisy
    if not args.live:
        frame = read_session(args.session_dir)
        alarms = session_alarms(frame)
        logger.info("%d alarms in this recording", len(alarms))
        serve(create_app(frame, args.speed, alarms=alarms), args.host, args.port)
        return
    session_dir = SESSIONS_DIR / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logger.info("Live for %.0f min, recording to %s", args.minutes, session_dir)
    with httpx.Client(timeout=REQUEST_TIMEOUT_S) as http:
        client = OpenSkyClient(TokenProvider(load_credentials(args.credentials), http), http)
        live = LiveConfig(client, session_dir, duration_s=args.minutes * 60)
        serve(create_app(live=live), args.host, args.port)


def serve(app: FastAPI, host: str, port: int) -> None:
    """Run the web server until Ctrl+C."""
    # The browser always opens 127.0.0.1: Docker forwards it to the container's 0.0.0.0.
    logger.info("Open http://127.0.0.1:%d in a browser", port)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
