"""OpenSky OAuth2 client credentials authentication."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
)
# Refresh this long before expiry, so a request never carries a token that expires in flight
REFRESH_MARGIN_S = 60.0


@dataclass(frozen=True)
class ClientCredentials:
    """OpenSky API client credentials."""

    client_id: str
    client_secret: str = field(repr=False)


def load_credentials(path: Path) -> ClientCredentials:
    """Load OpenSky client credentials from a credentials.json file."""
    cred = json.loads(path.read_text(encoding="utf-8"))
    return ClientCredentials(client_id=cred["clientId"], client_secret=cred["clientSecret"])


class TokenProvider:
    """Fetch an OpenSky access token and cache it until shortly before it expires."""

    def __init__(
        self,
        credentials: ClientCredentials,
        http_client: httpx.Client,
        clock: Callable[[], float] = time.monotonic,
        token_url: str = TOKEN_URL,
        refresh_margin_s: float = REFRESH_MARGIN_S,
    ) -> None:
        self._credentials = credentials
        self._http = http_client
        self._clock = clock
        self._token_url = token_url
        self._refresh_margin_s = refresh_margin_s
        self._token: str | None = None
        self._expires_at_s = 0.0

    def get_token(self) -> str:
        """Return a valid access token, fetching a new one if needed."""
        if self._token is not None and self._clock() < self._expires_at_s - self._refresh_margin_s:
            return self._token
        return self._fetch_token()

    def invalidate(self) -> None:
        """Forget the cached token, e.g. after the API answered 401."""
        self._token = None

    def _fetch_token(self) -> str:
        """Request a new token from the auth server and cache it."""
        requested_at_s = self._clock()
        response = self._http.post(
            self._token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self._credentials.client_id,
                "client_secret": self._credentials.client_secret,
            },
        )
        response.raise_for_status()
        payload = response.json()
        token: str = payload["access_token"]
        self._token = token
        self._expires_at_s = requested_at_s + float(payload["expires_in"])
        return token
