"""OpenSky REST client for the /states/all endpoint."""

import logging
from typing import Any

import httpx

from airspace_monitor.ingest.auth import TokenProvider

logger = logging.getLogger(__name__)

STATES_URL = "https://opensky-network.org/api/states/all"
# Bounding box covering Turkey, in degrees (about 114 deg^2, costs 3 credits per query)
TURKEY_BBOX = {"lamin": 36.0, "lomin": 26.0, "lamax": 42.0, "lomax": 45.0}


class OpenSkyClient:
    """Fetch aircraft state vectors from the OpenSky REST API."""

    def __init__(
        self,
        token_provider: TokenProvider,
        http_client: httpx.Client,
        states_url: str = STATES_URL,
    ) -> None:
        self._tokens = token_provider
        self._http = http_client
        self._states_url = states_url

    def get_states(self, bbox: dict[str, float]) -> dict[str, Any]:
        """Return the raw /states/all response for the given bounding box.

        On 401 the cached token is dropped and the request is retried once.
        """
        response = self._request_states(bbox)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            logger.warning("OpenSky answered 401; refreshing the token and retrying once")
            self._tokens.invalidate()
            response = self._request_states(bbox)
        response.raise_for_status()
        logger.info("OpenSky credits remaining: %s", response.headers.get("X-Rate-Limit-Remaining"))
        data: dict[str, Any] = response.json()
        return data

    def _request_states(self, bbox: dict[str, float]) -> httpx.Response:
        """Send one /states/all request with the current token."""
        headers = {"Authorization": f"Bearer {self._tokens.get_token()}"}
        return self._http.get(self._states_url, headers=headers, params=bbox)
