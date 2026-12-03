"""Shared Pytest fixtures for live FastAPI server lifecycle and API client communication."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import threading
import time
from typing import Any, Generator

import pytest
import requests
import uvicorn

from app.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "network_config.json"
TEST_DATA_PATH = PROJECT_ROOT / "tests" / "test_data.json"


def _find_free_port() -> int:
    """Bind an ephemeral TCP port on localhost and return its port number."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class ApiClient:
    """Reusable HTTP client wrapper around requests.Session for simulator API tests."""

    def __init__(self, base_url: str, api_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Content-Type": "application/json",
                "X-API-Key": api_key,
            }
        )

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self.session.get(f"{self.base_url}{path}", timeout=5, **kwargs)

    def post(self, path: str, json_body: dict | None = None, **kwargs: Any) -> requests.Response:
        return self.session.post(f"{self.base_url}{path}", json=json_body, timeout=5, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> requests.Response:
        return self.session.delete(f"{self.base_url}{path}", timeout=5, **kwargs)

    def close(self) -> None:
        self.session.close()


@pytest.fixture(scope="session")
def network_config() -> dict[str, Any]:
    """Load simulator network_config.json for test assertions."""
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture(scope="session")
def test_data() -> dict[str, Any]:
    """Load external JSON test data."""
    with TEST_DATA_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@pytest.fixture(scope="session")
def live_server_url() -> Generator[str, None, None]:
    """Start the FastAPI simulator on a free localhost port for the test session."""
    port = _find_free_port()
    app = create_app()
    config = uvicorn.Config(app=app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config=config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            resp = requests.get(f"{base_url}/health", timeout=1)
            if resp.status_code == 200:
                break
        except requests.RequestException:
            time.sleep(0.05)
    else:
        server.should_exit = True
        raise RuntimeError("Simulator server failed to become healthy within 10 seconds.")

    yield base_url

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="function")
def api_client(
    live_server_url: str, network_config: dict[str, Any]
) -> Generator[ApiClient, None, None]:
    """Provide an authenticated ApiClient and reset simulator state before each test."""
    api_key = network_config["security"]["api_key"]
    client = ApiClient(base_url=live_server_url, api_key=api_key)
    reset_resp = client.post("/simulator/reset")
    assert reset_resp.status_code == 200
    yield client
    client.close()


@pytest.fixture(scope="function")
def provisioned_channel(api_client: ApiClient) -> dict[str, Any]:
    """Provision a baseline end-to-end channel (NODE-A -> NODE-C at 1550.12 nm)."""
    payload = {
        "channel_id": "CH-BASE-01",
        "wavelength_nm": 1550.12,
        "source_node": "NODE-A",
        "destination_node": "NODE-C",
    }
    resp = api_client.post("/channels/provision", json_body=payload)
    assert resp.status_code == 201
    return resp.json()["channel"]
