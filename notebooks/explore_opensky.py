"""Exploration: fetch an OpenSky token and count aircraft over Turkey."""

import json
from pathlib import Path

import httpx

CREDENTIALS_PATH = Path("credentials.json")
TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
)
STATES_URL = "https://opensky-network.org/api/states/all"
# Bounding box covering Turkey, in degrees (about 114 deg^2, costs 3 credits)
TURKEY_BBOX = {"lamin": 36.0, "lomin": 26.0, "lamax": 42.0, "lomax": 45.0}
# httpx defaults to 5 s; OpenSky /states/all is sometimes slower than that
REQUEST_TIMEOUT_S = 10.0


def main() -> None:
    # A: read credentials, print fields
    cred = json.loads(CREDENTIALS_PATH.read_text())
    print("credential fields:", list(cred.keys()))

    # B: get token, print expires_in
    token_body = {
        "grant_type": "client_credentials",
        "client_id": cred["clientId"],
        "client_secret": cred["clientSecret"],
    }
    token_resp = httpx.post(TOKEN_URL, data=token_body, timeout=REQUEST_TIMEOUT_S)
    token_resp.raise_for_status()
    token_data = token_resp.json()
    token = token_data["access_token"]
    print("token expires in (s):", token_data["expires_in"])

    # C: get states, print remaining credits and aircraft count
    headers = {"Authorization": f"Bearer {token}"}
    states_resp = httpx.get(
        STATES_URL, headers=headers, params=TURKEY_BBOX, timeout=REQUEST_TIMEOUT_S
    )
    states_resp.raise_for_status()
    print("remaining credits:", states_resp.headers.get("X-Rate-Limit-Remaining"))

    # OpenSky returns "states": null (not []) when the box is empty
    states = states_resp.json()["states"] or []
    print("aircraft over Turkey:", len(states))


if __name__ == "__main__":
    main()
