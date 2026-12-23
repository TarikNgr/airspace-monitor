"""Tests for sending live snapshots to every connected browser."""

import asyncio
from typing import Any

from fastapi import WebSocketDisconnect

from airspace_monitor.api.broadcast import Broadcaster


class FakeClient:
    """Remembers what it was sent; a closed one fails like a closed browser tab."""

    def __init__(self, closed: bool = False) -> None:
        self.closed = closed
        self.received: list[dict[str, Any]] = []

    async def send_json(self, data: Any) -> None:
        if self.closed:
            raise WebSocketDisconnect(code=1006)
        self.received.append(data)


def test_publish_reaches_every_client() -> None:
    broadcaster = Broadcaster()
    first, second = FakeClient(), FakeClient()

    async def scenario() -> None:
        await broadcaster.add(first)
        await broadcaster.add(second)
        await broadcaster.publish({"time_s": 100})

    asyncio.run(scenario())

    assert first.received == [{"time_s": 100}]
    assert second.received == [{"time_s": 100}]


def test_new_client_gets_the_latest_message_at_once() -> None:
    broadcaster = Broadcaster()
    late = FakeClient()

    async def scenario() -> None:
        await broadcaster.publish({"time_s": 100})
        await broadcaster.publish({"time_s": 110})
        await broadcaster.add(late)

    asyncio.run(scenario())

    assert late.received == [{"time_s": 110}]


def test_closed_client_is_dropped_and_others_still_receive() -> None:
    broadcaster = Broadcaster()
    closed, open_ = FakeClient(closed=True), FakeClient()

    async def scenario() -> None:
        await broadcaster.add(closed)
        await broadcaster.add(open_)
        await broadcaster.publish({"time_s": 100})

    asyncio.run(scenario())

    assert open_.received == [{"time_s": 100}]
    assert broadcaster.client_count == 1


def test_removed_client_receives_nothing_more() -> None:
    broadcaster = Broadcaster()
    client = FakeClient()

    async def scenario() -> None:
        await broadcaster.add(client)
        broadcaster.remove(client)
        await broadcaster.publish({"time_s": 100})

    asyncio.run(scenario())

    assert client.received == []
