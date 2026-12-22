"""Tests for OpenSkyClient: no network, fake auth and states server."""

import logging

import httpx
import pytest

from airspace_monitor.ingest.auth import ClientCredentials, TokenProvider
from airspace_monitor.ingest.opensky import TURKEY_BBOX, OpenSkyClient

CREDS = ClientCredentials(client_id="my-id", client_secret="my-secret")
STATES_BODY = {"time": 1_700_000_000, "states": []}


def make_opensky_server(
    states_statuses: list[int] | None = None,
) -> tuple[httpx.Client, list[httpx.Request]]:
    """Fake OpenSky. /states/all answers with the given status codes, in order."""
    statuses = list(states_statuses or [200])
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "token-1", "expires_in": 1800})
        status = statuses.pop(0)
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json=STATES_BODY, headers={"X-Rate-Limit-Remaining": "3997"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, received


def make_client(http: httpx.Client) -> OpenSkyClient:
    return OpenSkyClient(TokenProvider(CREDS, http), http)


def test_get_states_returns_json() -> None:
    http, _ = make_opensky_server()

    data = make_client(http).get_states(TURKEY_BBOX)

    assert data == STATES_BODY


def test_get_states_sends_bearer_token_and_bbox() -> None:
    http, received = make_opensky_server()

    make_client(http).get_states(TURKEY_BBOX)

    states_request = received[-1]
    assert states_request.headers["Authorization"] == "Bearer token-1"
    assert states_request.url.params["lamin"] == "36.0"
    assert states_request.url.params["lomax"] == "45.0"


def test_get_states_logs_remaining_credits(caplog: pytest.LogCaptureFixture) -> None:
    http, _ = make_opensky_server()

    with caplog.at_level(logging.INFO):
        make_client(http).get_states(TURKEY_BBOX)

    assert "credits remaining: 3997" in caplog.text


def test_get_states_server_error_raises() -> None:
    http, _ = make_opensky_server(states_statuses=[500])

    with pytest.raises(httpx.HTTPStatusError):
        make_client(http).get_states(TURKEY_BBOX)
