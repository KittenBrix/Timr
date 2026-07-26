# timr-api

FastAPI + SQLite backend for Timr, implemented per `../SPEC.md` sections 1
(data model), 2 (auth design), 3 (API surface), and 6 (out of scope).

## Setup

```bash
cd timr-api
pyenv shell 3.12.10   # or otherwise ensure a 3.12 interpreter is on PATH
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## Running the server

`API_SECRET` is required at startup (no default is baked into the code):

```bash
export API_SECRET="some-long-random-string"
./.venv/bin/uvicorn app.main:app --reload
```

The server listens on `http://127.0.0.1:8000` by default. SQLite schema
(`users`, `projects`, `events`, `sessions`, plus the
`ix_one_active_event` partial unique index) is created automatically on
startup via idempotent `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT
EXISTS` statements — no migration tool needed for this schema (see spec
section 7).

By default the DB file is `timr.db` in the working directory. Override
with the `TIMR_DB_PATH` env var (this is also how the test suite isolates
each test into its own temp file).

`GET /healthz` returns `{"status": "ok"}` and is unauthenticated — it's
what the client pings to validate a backend URL before saving it.

## Running tests

```bash
./.venv/bin/pytest
```

The suite sets its own `API_SECRET` and gives every test function a fresh
temporary SQLite file, so it never touches a real `timr.db`.

## Project layout

```
app/
  main.py            FastAPI app, lifespan (schema init), /healthz
  db.py              schema DDL + connection/dependency management
  auth.py            password hashing, JWT issuing/verification, auth deps
  schemas.py         Pydantic request/response models
  routers/
    auth.py          /auth/*
    projects.py      /projects*
    events.py        /events*  (including punch-in/punch-out/active)
tests/
  conftest.py        TestClient fixture + register/login helpers
  test_auth.py
  test_projects.py
  test_events.py
```

## Notes / judgment calls

- **Cross-user access returns 404, not 403**, consistently for both
  projects and events, so a user can't distinguish "doesn't exist" from
  "exists but isn't yours."
- **Cascade delete** is implemented via SQLite's native
  `ON DELETE CASCADE` on `events.project_id`, which requires
  `PRAGMA foreign_keys = ON` per-connection (set in `app.db.get_connection`)
  — SQLite has FK enforcement off by default otherwise.
- **`PATCH /events/{id}` end_time tri-state**: to allow explicitly clearing
  `end_time` back to `NULL` (re-activating an entry) as distinct from "not
  supplied, leave alone," the handler checks Pydantic's
  `model_fields_set` rather than just `is not None`.
- **Revoke-all vs. same-second races**: the spec's validity rule is
  `iat >= tokens_valid_after`, both integer unix-epoch seconds. A token
  issued in the same wall-clock second as a subsequent revoke-all would,
  per the letter of that rule, remain valid (`iat == tokens_valid_after`).
  This is an inherent artifact of second-resolution timestamps rather
  than a bug in the implementation; the test for this waits slightly over
  a second between login and revoke-all to avoid the tie deterministically
  rather than changing the timestamp semantics.
- `SQLAlchemy` is in `requirements.txt` (it was on the requested install
  list) but unused — the schema is simple enough that raw `sqlite3` with
  hand-written DDL/SQL was more direct and made the exact partial unique
  index straightforward to express verbatim.
