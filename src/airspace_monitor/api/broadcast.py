"""Live mode: one OpenSky poller, many browser tabs. Every snapshot goes to all of them."""

from typing import Any, Protocol

from fastapi import WebSocketDisconnect


class Client(Protocol):
    """Anything with send_json(), e.g. a FastAPI WebSocket, or a fake one in tests."""

    async def send_json(self, data: Any) -> None: ...


class Broadcaster:
    """Keeps the connected clients and sends each published message to all of them."""

    def __init__(self) -> None:
        self._clients: set[Client] = set()
        self.latest: dict[str, Any] | None = None

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def add(self, client: Client) -> None:
        """Start sending to `client`; a tab that opens mid-session sees the map at once."""
        self._clients.add(client)
        if self.latest is not None:
            await client.send_json(self.latest)

    def remove(self, client: Client) -> None:
        """Stop sending to `client` (its tab was closed)."""
        self._clients.discard(client)

    async def publish(self, message: dict[str, Any]) -> None:
        """Send `message` to every client; a client whose tab is gone is dropped."""
        self.latest = message
        # Loop over a copy: dropping a client must not change the set we are looping over.
        for client in list(self._clients):
            try:
                await client.send_json(message)
            except (WebSocketDisconnect, RuntimeError):
                self.remove(client)
