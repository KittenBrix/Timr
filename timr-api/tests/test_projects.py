from tests.conftest import auth_headers, register_and_login


def test_project_crud(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)

    resp = client.post("/projects", json={"name": "Timr"}, headers=h)
    assert resp.status_code == 201, resp.text
    project = resp.json()
    assert project["name"] == "Timr"
    assert project["archived_at"] is None
    pid = project["id"]

    resp = client.get("/projects", headers=h)
    assert resp.status_code == 200
    assert [p["id"] for p in resp.json()] == [pid]

    resp = client.get(f"/projects/{pid}", headers=h)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Timr"

    resp = client.patch(f"/projects/{pid}", json={"name": "Timr Renamed"}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Timr Renamed"

    # archive: hidden from default listing, visible with include_archived
    resp = client.patch(f"/projects/{pid}", json={"archived": True}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["archived_at"] is not None

    resp = client.get("/projects", headers=h)
    assert resp.json() == []

    resp = client.get("/projects", params={"include_archived": True}, headers=h)
    assert [p["id"] for p in resp.json()] == [pid]

    # unarchive
    resp = client.patch(f"/projects/{pid}", json={"archived": False}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["archived_at"] is None

    resp = client.delete(f"/projects/{pid}", headers=h)
    assert resp.status_code == 204

    resp = client.get(f"/projects/{pid}", headers=h)
    assert resp.status_code == 404


def test_duplicate_project_name_per_user_rejected(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)
    resp = client.post("/projects", json={"name": "Timr"}, headers=h)
    assert resp.status_code == 201
    resp = client.post("/projects", json={"name": "Timr"}, headers=h)
    assert resp.status_code == 409


def test_delete_project_cascades_to_events(client):
    token, _ = register_and_login(client, "alice")
    h = auth_headers(token)

    pid = client.post("/projects", json={"name": "Timr"}, headers=h).json()["id"]
    ev = client.post(
        "/events",
        json={"project_id": pid, "description": "work", "start_time": 1000, "end_time": 2000},
        headers=h,
    ).json()
    eid = ev["id"]

    resp = client.get(f"/events/{eid}", headers=h)
    assert resp.status_code == 200

    resp = client.delete(f"/projects/{pid}", headers=h)
    assert resp.status_code == 204

    resp = client.get(f"/events/{eid}", headers=h)
    assert resp.status_code == 404


def test_cannot_access_another_users_project(client):
    token_a, _ = register_and_login(client, "alice")
    token_b, _ = register_and_login(client, "bob")
    ha, hb = auth_headers(token_a), auth_headers(token_b)

    pid = client.post("/projects", json={"name": "Alice Project"}, headers=ha).json()["id"]

    resp = client.get(f"/projects/{pid}", headers=hb)
    assert resp.status_code == 404

    resp = client.patch(f"/projects/{pid}", json={"name": "Hijacked"}, headers=hb)
    assert resp.status_code == 404

    resp = client.delete(f"/projects/{pid}", headers=hb)
    assert resp.status_code == 404

    # project untouched from alice's perspective
    resp = client.get(f"/projects/{pid}", headers=ha)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Alice Project"
