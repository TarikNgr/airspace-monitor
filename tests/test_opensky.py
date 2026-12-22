"""Tests for OpenSkyClient: no network, fake auth and states server."""

import logging

import httpx
import pytest

from airspace_monitor.ingest.auth import ClientCredentials, TokenProvider
from airspace_monitor.ingest.opensky import (
    TURKEY_BBOX,
    CreditsExhaustedError,
    OpenSkyClient,
    parse_retry_after_s,
)

CREDS = ClientCredentials(client_id="my-id", client_secret="my-secret")
STATES_BODY = {"time": 1_700_000_000, "states": []}
NETWORK_ERROR = 0  # fake status: the server raises a connection error instead of answering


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
        if status == NETWORK_ERROR:
            raise httpx.ConnectError("connection refused", request=request)
        if status == 429:
            return httpx.Response(429, headers={"X-Rate-Limit-Retry-After-Seconds": "3600"})
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json=STATES_BODY, headers={"X-Rate-Limit-Remaining": "3997"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, received


def make_client(http: httpx.Client, sleeps: list[float] | None = None) -> OpenSkyClient:
    """Build a client whose sleep() never waits; the waits are recorded in `sleeps`."""
    recorded = sleeps if sleeps is not None else []
    return OpenSkyClient(TokenProvider(CREDS, http), http, sleep=recorded.append)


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
    http, _ = make_opensky_server(states_statuses=[500, 500, 500, 500])

    with pytest.raises(httpx.HTTPStatusError):
        make_client(http).get_states(TURKEY_BBOX)


def count_token_requests(received: list[httpx.Request]) -> int:
    return sum(1 for request in received if request.url.path.endswith("/token"))


def test_401_refreshes_token_and_retries_once() -> None:
    http, received = make_opensky_server(states_statuses=[401, 200])

    data = make_client(http).get_states(TURKEY_BBOX)

    assert data == STATES_BODY
    assert count_token_requests(received) == 2


def test_401_twice_raises_without_looping() -> None:
    http, received = make_opensky_server(states_statuses=[401, 401])

    with pytest.raises(httpx.HTTPStatusError):
        make_client(http).get_states(TURKEY_BBOX)

    assert count_token_requests(received) == 2


def test_429_raises_credits_exhausted_with_wait_time() -> None:
    http, received = make_opensky_server(states_statuses=[429])

    with pytest.raises(CreditsExhaustedError) as error:
        make_client(http).get_states(TURKEY_BBOX)

    assert error.value.retry_after_s == 3600.0
    assert count_token_requests(received) == 1


def test_parse_retry_after_reads_seconds() -> None:
    response = httpx.Response(429, headers={"X-Rate-Limit-Retry-After-Seconds": "120"})

    assert parse_retry_after_s(response) == 120.0


def test_parse_retry_after_missing_header_is_none() -> None:
    assert parse_retry_after_s(httpx.Response(429)) is None


def test_parse_retry_after_garbage_is_none() -> None:
    response = httpx.Response(429, headers={"X-Rate-Limit-Retry-After-Seconds": "soon"})

    assert parse_retry_after_s(response) is None


def test_429_after_401_retry_raises_credits_exhausted() -> None:
    http, _ = make_opensky_server(states_statuses=[401, 429])

    with pytest.raises(CreditsExhaustedError):
        make_client(http).get_states(TURKEY_BBOX)


def test_network_error_is_retried_after_a_wait() -> None:
    http, _ = make_opensky_server(states_statuses=[NETWORK_ERROR, 200])
    sleeps: list[float] = []

    data = make_client(http, sleeps).get_states(TURKEY_BBOX)

    assert data == STATES_BODY
    assert sleeps == [1.0]


def test_server_errors_are_retried_with_growing_waits() -> None:
    http, _ = make_opensky_server(states_statuses=[503, 503, 200])
    sleeps: list[float] = []

    data = make_client(http, sleeps).get_states(TURKEY_BBOX)

    assert data == STATES_BODY
    assert sleeps == [1.0, 2.0]


def test_network_error_raises_after_all_retries() -> None:
    http, _ = make_opensky_server(states_statuses=[NETWORK_ERROR] * 4)
    sleeps: list[float] = []

    with pytest.raises(httpx.ConnectError):
        make_client(http, sleeps).get_states(TURKEY_BBOX)

    assert sleeps == [1.0, 2.0, 4.0]


def test_client_error_is_not_retried() -> None:
    http, _ = make_opensky_server(states_statuses=[404])
    sleeps: list[float] = []

    with pytest.raises(httpx.HTTPStatusError):
        make_client(http, sleeps).get_states(TURKEY_BBOX)

    assert sleeps == []
