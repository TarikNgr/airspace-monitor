"""Web server for the live map: serves the page and pushes snapshots over a WebSocket.

Run: python -m airspace_monitor.api.server data/sessions/<session> --speed 10
"""

import argparse
import asyncio
import logging
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from airspace_monitor.api.messages import snapshot_to_message
from airspace_monitor.ingest.replay import iter_snapshots
from airspace_monitor.ingest.storage import read_session

logger = logging.getLogger(__name__)

# web/ is at the repository root, three folders above this file (src/airspace_monitor/api/).
WEB_DIR = Path(__file__).resolve().parents[3] / "web"
# 10x: one recorded hour plays in 6 minutes, and the map still updates about once a second.
DEFAULT_SPEED = 10.0

app = FastAPI(title="airspace-monitor")


@app.get("/")
def index() -> FileResponse:
    """Serve the map page."""
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    """Tell a caller (or a monitoring tool) that the server is up."""
    return {"status": "ok"}


@app.websocket("/ws")
async def stream_replay(websocket: WebSocket) -> None:
    """Replay the loaded session to one browser, one snapshot message at a time."""
    await websocket.accept()
    frame = websocket.app.state.frame
    speed = websocket.app.state.speed
    previous_s: int | None = None
    try:
        for snapshot_time_s, rows in iter_snapshots(frame):
            if previous_s is not None and speed > 0:
                await asyncio.sleep((snapshot_time_s - previous_s) / speed)
            await websocket.send_json(snapshot_to_message(snapshot_time_s, rows))
            previous_s = snapshot_time_s
        await websocket.send_json({"type": "end"})
    except WebSocketDisconnect:
        logger.info("Browser disconnected")


def main() -> None:
    """Command-line entry point: load a recorded session and serve the map."""
    parser = argparse.ArgumentParser(description="Serve the map, replaying a recorded session.")
    parser.add_argument("session_dir", type=Path, help="e.g. data/sessions/20261222T181800Z")
    parser.add_argument("--speed", type=float, default=DEFAULT_SPEED, help="1 = real time")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.speed < 0:
        parser.error("--speed must be >= 0")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    app.state.frame = read_session(args.session_dir)
    app.state.speed = args.speed
    logger.info("Open http://127.0.0.1:%d in a browser", args.port)
    # 127.0.0.1: reachable only from this computer, not from the rest of the network.
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
