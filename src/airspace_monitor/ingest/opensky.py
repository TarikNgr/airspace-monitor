"""OpenSky REST client for the /states/all endpoint."""

import logging
from typing import Any

import httpx

from airspace_monitor.ingest.auth import TokenProvider

logger = logging.getLogger(__name__)

STATES_URL = "https://opensky-network.org/api/states/all"
# Bounding box covering Turkey, in degrees (about 114 deg^2, costs 3 credits per query)
TURKEY_BBOX = {"lamin": 36.0, "lomin": 26.0, "lamax": 42.0, "lomax": 45.0}
REMAINING_CREDITS_HEADER = "X-Rate-Limit-Remaining"
RETRY_AFTER_HEADER = "X-Rate-Limit-Retry-After-Seconds"


class CreditsExhaustedError(Exception):
    """OpenSky answered 429: the credit quota for /states is used up."""

    def __init__(self, retry_after_s: float | None) -> None:
        wait = "an unknown time" if retry_after_s is None else f"{retry_after_s:.0f} s"
        super().__init__(f"OpenSky credits exhausted; retry after {wait}")
        self.retry_after_s = retry_after_s


def parse_retry_after_s(response: httpx.Response) -> float | None:
    """Return the wait time OpenSky sent with a 429, or None if missing or not a number."""
    value = response.headers.get(RETRY_AFTER_HEADER)
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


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

        Raises:
            CreditsExhaustedError: OpenSky answered 429 (credit quota used up).
            httpx.HTTPStatusError: any other error status, including a second 401.
        """
        response = self._request_states(bbox)
        if response.status_code == httpx.codes.UNAUTHORIZED:
            logger.warning("OpenSky answered 401; refreshing the token and retrying once")
            self._tokens.invalidate()
            response = self._request_states(bbox)
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            raise CreditsExhaustedError(parse_retry_after_s(response))
        response.raise_for_status()
        logger.info("OpenSky credits remaining: %s", response.headers.get(REMAINING_CREDITS_HEADER))
        data: dict[str, Any] = response.json()
        return data

    def _request_states(self, bbox: dict[str, float]) -> httpx.Response:
        """Send one /states/all request with the current token."""
        headers = {"Authorization": f"Bearer {self._tokens.get_token()}"}
        return self._http.get(self._states_url, headers=headers, params=bbox)
