import time

from jose import JWTError

from app import auth as auth_mod
from tests.conftest import auth_headers, login, register


def test_register_login_and_me(client):
    register(client, "alice", "hunter2")
    data = login(client, "alice", "hunter2", device_name="Test Device")
    token = data["token"]
    assert "jti" in data

    resp = client.get("/auth/me", headers=auth_headers(token))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["username"] == "alice"
    assert "id" in body and "created_at" in body


def test_me_without_token_is_401(client):
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_duplicate_username_rejected(client):
    register(client, "alice", "hunter2")
    resp = client.post("/auth/register", json={"username": "alice", "password": "x"})
    assert resp.status_code == 409


def test_wrong_password_rejected(client):
    register(client, "alice", "hunter2")
    resp = client.post(
        "/auth/login", json={"username": "alice", "password": "wrong-password"}
    )
    assert resp.status_code == 401

    resp = client.post(
        "/auth/login", json={"username": "nobody", "password": "whatever"}
    )
    assert resp.status_code == 401


def test_revoke_single_session_does_not_affect_others(client):
    register(client, "alice", "hunter2")
    d1 = login(client, "alice", "hunter2", device_name="device-1")
    d2 = login(client, "alice", "hunter2", device_name="device-2")

    # revoke device-1's session using device-2's (still-valid) credentials
    resp = client.delete(
        f"/auth/sessions/{d1['jti']}", headers=auth_headers(d2["token"])
    )
    assert resp.status_code == 204

    # device-1's token is now dead
    resp = client.get("/auth/me", headers=auth_headers(d1["token"]))
    assert resp.status_code == 401

    # device-2's token still works
    resp = client.get("/auth/me", headers=auth_headers(d2["token"]))
    assert resp.status_code == 200


def test_revoke_nonexistent_or_foreign_session_is_404(client):
    register(client, "alice", "hunter2")
    d1 = login(client, "alice", "hunter2")
    register(client, "bob", "hunter2")
    d2 = login(client, "bob", "hunter2")

    # alice cannot revoke bob's session
    resp = client.delete(f"/auth/sessions/{d2['jti']}", headers=auth_headers(d1["token"]))
    assert resp.status_code == 404

    resp = client.delete("/auth/sessions/does-not-exist", headers=auth_headers(d1["token"]))
    assert resp.status_code == 404


def test_revoke_all_invalidates_every_session(client):
    register(client, "alice", "hunter2")
    d1 = login(client, "alice", "hunter2", device_name="device-1")
    # Ensure a strictly-later wall-clock second so tokens_valid_after (set
    # by revoke-all below) is strictly greater than d1/d2's `iat`, given the
    # spec's validity rule is `iat >= tokens_valid_after` (second-resolution
    # unix epoch per spec; without this gap the two calls could land in the
    # same second and the equality would keep the old token alive).
    time.sleep(1.1)
    d2 = login(client, "alice", "hunter2", device_name="device-2")
    time.sleep(1.1)

    resp = client.post("/auth/sessions/revoke-all", headers=auth_headers(d2["token"]))
    assert resp.status_code == 204

    for tok in (d1["token"], d2["token"]):
        resp = client.get("/auth/me", headers=auth_headers(tok))
        assert resp.status_code == 401

    # a fresh login works again
    d3 = login(client, "alice", "hunter2")
    resp = client.get("/auth/me", headers=auth_headers(d3["token"]))
    assert resp.status_code == 200


def test_sessions_listing_shows_is_current(client):
    register(client, "alice", "hunter2")
    d1 = login(client, "alice", "hunter2", device_name="device-1")
    d2 = login(client, "alice", "hunter2", device_name="device-2")

    resp = client.get("/auth/sessions", headers=auth_headers(d2["token"]))
    assert resp.status_code == 200
    sessions = resp.json()
    assert len(sessions) == 2
    current = [s for s in sessions if s["is_current"]]
    assert len(current) == 1
    assert current[0]["jti"] == d2["jti"]
    device_names = {s["device_name"] for s in sessions}
    assert device_names == {"device-1", "device-2"}


def test_api_secret_rotation_invalidates_tokens_at_verification_level():
    """Simulates rotating API_SECRET: a token signed with the old secret
    must fail signature verification against the new one."""
    token, jti, iat = auth_mod.create_token(user_id=1, secret="old-secret")

    # still verifies fine against the secret it was signed with
    payload = auth_mod.decode_token(token, secret="old-secret")
    assert payload["sub"] == "1"

    # after "rotation", verifying against the new secret fails
    try:
        auth_mod.decode_token(token, secret="new-secret-after-rotation")
        assert False, "expected JWTError after secret rotation"
    except JWTError:
        pass
