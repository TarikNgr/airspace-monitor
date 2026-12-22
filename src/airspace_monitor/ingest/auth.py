"""OpenSky OAuth2 client credentials authentication."""

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ClientCredentials:
    """OpenSky API client credentials."""

    client_id: str
    client_secret: str = field(repr=False)


def load_credentials(path: Path) -> ClientCredentials:
    """Load OpenSky client credentials from a credentials.json file."""
    cred = json.loads(path.read_text(encoding="utf-8"))
    return ClientCredentials(client_id=cred["clientId"], client_secret=cred["clientSecret"])
