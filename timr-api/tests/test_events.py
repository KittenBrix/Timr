from tests.conftest import auth_headers, register_and_login


def _make_project(client, headers, name="Timr"):
    return client.post("/projects", json={"name": name}, headers=headers).json()["id"]


def test_active_event_204_when_none(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    resp = client.get("/events/active", headers=h)
    assert resp.status_code == 204
    assert resp.content == b""


def test_punch_in_success_then_conflict(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    pid = _make_project(client, h)

    resp = client.post(
        "/events/punch-in", json={"project_id": pid, "description": "coding"}, headers=h
    )
    assert resp.status_code == 201, resp.text
    event = resp.json()
    assert event["end_time"] is None
    assert event["project_id"] == pid

    # a second punch-in while one is active -> 409
    resp = client.post(
        "/events/punch-in", json={"project_id": pid, "description": "more coding"}, headers=h
    )
    assert resp.status_code == 409


def test_active_event_returned_when_punched_in(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    pid = _make_project(client, h)

    client.post("/events/punch-in", json={"project_id": pid, "description": "coding"}, headers=h)

    resp = client.get("/events/active", headers=h)
    assert resp.status_code == 200
    assert resp.json()["end_time"] is None


def test_punch_out_without_active_event_is_409(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    resp = client.post("/events/punch-out", headers=h)
    assert resp.status_code == 409


def test_punch_out_sets_end_time_and_clears_active(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    pid = _make_project(client, h)

    client.post("/events/punch-in", json={"project_id": pid, "description": "coding"}, headers=h)
    resp = client.post("/events/punch-out", headers=h)
    assert resp.status_code == 200, resp.text
    event = resp.json()
    assert event["end_time"] is not None

    resp = client.get("/events/active", headers=h)
    assert resp.status_code == 204

    # a fresh punch-in now succeeds again
    resp = client.post(
        "/events/punch-in", json={"project_id": pid, "description": "again"}, headers=h
    )
    assert resp.status_code == 201


def test_event_manual_crud(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    pid = _make_project(client, h)

    resp = client.post(
        "/events",
        json={"project_id": pid, "description": "manual entry", "start_time": 100, "end_time": 200},
        headers=h,
    )
    assert resp.status_code == 201
    event = resp.json()
    eid = event["id"]

    resp = client.get(f"/events/{eid}", headers=h)
    assert resp.status_code == 200
    assert resp.json()["description"] == "manual entry"

    resp = client.patch(f"/events/{eid}", json={"description": "edited"}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["description"] == "edited"
    assert resp.json()["start_time"] == 100  # untouched fields preserved

    resp = client.delete(f"/events/{eid}", headers=h)
    assert resp.status_code == 204

    resp = client.get(f"/events/{eid}", headers=h)
    assert resp.status_code == 404


def test_events_filter_by_project_and_query(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    p1 = _make_project(client, h, "Project 1")
    p2 = _make_project(client, h, "Project 2")

    client.post(
        "/events",
        json={"project_id": p1, "description": "writing docs", "start_time": 1, "end_time": 2},
        headers=h,
    )
    client.post(
        "/events",
        json={"project_id": p2, "description": "fixing bugs", "start_time": 3, "end_time": 4},
        headers=h,
    )

    resp = client.get("/events", params={"project_id": p1}, headers=h)
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["description"] == "writing docs"

    resp = client.get("/events", params={"q": "bug"}, headers=h)
    assert len(resp.json()) == 1
    assert resp.json()[0]["description"] == "fixing bugs"


def test_cannot_access_another_users_events(client):
    token_a, _ = register_and_login(client, "alice")
    token_b, _ = register_and_login(client, "bob")
    ha, hb = auth_headers(token_a), auth_headers(token_b)

    pid = _make_project(client, ha)
    ev = client.post(
        "/events",
        json={"project_id": pid, "description": "alice's work", "start_time": 1, "end_time": 2},
        headers=ha,
    ).json()
    eid = ev["id"]

    resp = client.get(f"/events/{eid}", headers=hb)
    assert resp.status_code == 404

    resp = client.patch(f"/events/{eid}", json={"description": "hijacked"}, headers=hb)
    assert resp.status_code == 404

    resp = client.delete(f"/events/{eid}", headers=hb)
    assert resp.status_code == 404

    # bob cannot punch in against alice's project either
    resp = client.post(
        "/events/punch-in", json={"project_id": pid, "description": "x"}, headers=hb
    )
    assert resp.status_code == 404

    # bob's own "active" view is unaffected / empty
    resp = client.get("/events/active", headers=hb)
    assert resp.status_code == 204
