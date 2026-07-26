import os
import uuid

import pytest
from fastapi.testclient import TestClient

# Set before importing the app so app.auth.get_api_secret() has something
# to read; tests are free to monkeypatch/override this per-test too.
os.environ.setdefault("API_SECRET", "test-secret-do-not-use-in-prod")

from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    """A TestClient backed by a fresh, isolated sqlite file per test."""
    db_path = tmp_path / f"test-{uuid.uuid4().hex}.db"
    os.environ["TIMR_DB_PATH"] = str(db_path)
    with TestClient(app) as c:
        yield c


def register(client, username="alice", password="hunter2"):
    resp = client.post("/auth/register", json={"username": username, "password": password})
    assert resp.status_code == 201, resp.text
    return resp.json()["user_id"]


def login(client, username="alice", password="hunter2", device_name=None):
    body = {"username": username, "password": password}
    if device_name is not None:
        body["device_name"] = device_name
    resp = client.post("/auth/login", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def register_and_login(client, username="alice", password="hunter2", device_name=None):
    register(client, username, password)
    data = login(client, username, password, device_name)
    return data["token"], data["jti"]
