"""Tests for OpenSky credential loading."""

from pathlib import Path

import pytest

from airspace_monitor.ingest.auth import ClientCredentials, load_credentials


def test_load_credentials_reads_fields(tmp_path: Path) -> None:
    path = tmp_path / "credentials.json"
    path.write_text('{"clientId": "my-id", "clientSecret": "my-secret"}', encoding="utf-8")

    creds = load_credentials(path)

    assert creds == ClientCredentials(client_id="my-id", client_secret="my-secret")


def test_repr_hides_secret() -> None:
    creds = ClientCredentials(client_id="my-id", client_secret="my-secret")

    text = repr(creds)

    assert "my-secret" not in text
    assert "my-id" in text


def test_load_credentials_missing_key_raises(tmp_path: Path) -> None:
    path = tmp_path / "credentials.json"
    path.write_text('{"clientId": "my-id"}', encoding="utf-8")

    with pytest.raises(KeyError):
        load_credentials(path)


def test_load_credentials_missing_file_raises(tmp_path: Path) -> None:
    path = tmp_path / "does_not_exist.json"

    with pytest.raises(FileNotFoundError):
        load_credentials(path)
