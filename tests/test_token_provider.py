"""Tests for TokenProvider: no network, fake auth server and fake clock."""

import httpx
import pytest

from airspace_monitor.ingest.auth import ClientCredentials, TokenProvider

CREDS = ClientCredentials(client_id="my-id", client_secret="my-secret")


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now_s = 0.0

    def __call__(self) -> float:
        return self.now_s


def make_auth_server(
    status_code: int = 200, expires_in_s: int = 1800
) -> tuple[httpx.Client, list[httpx.Request]]:
    """Return an HTTP client backed by a fake auth server, plus the list of requests it got."""
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        if status_code != 200:
            return httpx.Response(status_code)
        body = {"access_token": f"token-{len(received)}", "expires_in": expires_in_s}
        return httpx.Response(200, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return client, received


def test_first_call_fetches_token() -> None:
    client, received = make_auth_server()
    provider = TokenProvider(CREDS, client, clock=FakeClock())

    token = provider.get_token()

    assert token == "token-1"
    assert len(received) == 1


def test_valid_token_is_reused() -> None:
    client, received = make_auth_server()
    clock = FakeClock()
    provider = TokenProvider(CREDS, client, clock=clock)

    provider.get_token()
    clock.now_s = 600.0
    token = provider.get_token()

    assert token == "token-1"
    assert len(received) == 1


def test_token_is_refreshed_inside_margin() -> None:
    client, received = make_auth_server(expires_in_s=1800)
    clock = FakeClock()
    provider = TokenProvider(CREDS, client, clock=clock, refresh_margin_s=60.0)
    provider.get_token()

    clock.now_s = 1739.0
    assert provider.get_token() == "token-1"

    clock.now_s = 1740.0
    assert provider.get_token() == "token-2"
    assert len(received) == 2


def test_invalidate_forces_new_token() -> None:
    client, received = make_auth_server()
    provider = TokenProvider(CREDS, client, clock=FakeClock())
    provider.get_token()

    provider.invalidate()
    token = provider.get_token()

    assert token == "token-2"
    assert len(received) == 2


def test_sends_client_credentials_as_form() -> None:
    client, received = make_auth_server()
    provider = TokenProvider(CREDS, client, clock=FakeClock())

    provider.get_token()

    request = received[0]
    body = request.content.decode()
    assert request.method == "POST"
    assert request.headers["content-type"] == "application/x-www-form-urlencoded"
    assert "grant_type=client_credentials" in body
    assert "client_id=my-id" in body
    assert "client_secret=my-secret" in body


def test_auth_error_raises() -> None:
    client, _ = make_auth_server(status_code=401)
    provider = TokenProvider(CREDS, client, clock=FakeClock())

    with pytest.raises(httpx.HTTPStatusError):
        provider.get_token()
