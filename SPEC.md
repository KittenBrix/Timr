# Timr — Spec

A self-hosted time tracker ("simple Clockify"). Two deliverables:

1. **`timr-api`** — FastAPI + SQLite backend.
2. **`timr-client`** — Tauri 2.0 app (Vue 3 + TypeScript) producing:
   - Desktop menubar/tray apps: macOS, Windows, Linux.
   - Mobile apps: iOS, Android (main screen doubles as the punch in/out UI).

---

## 1. Data model (SQLite)

### `users`
| column | type | notes |
|---|---|---|
| id | INTEGER PK | |
| username | TEXT UNIQUE NOT NULL | |
| password_hash | TEXT NOT NULL | Argon2id |
| tokens_valid_after | INTEGER NOT NULL DEFAULT 0 | unix epoch; see §2 |
| created_at | INTEGER NOT NULL | unix epoch |

### `projects`
| column | type | notes |
|---|---|---|
| id | INTEGER PK | |
| user_id | INTEGER NOT NULL FK → users.id | owner; no sharing |
| name | TEXT NOT NULL | unique per user |
| created_at | INTEGER NOT NULL | |
| archived_at | INTEGER NULL | soft-archive, hidden from picker; still shown in history |

Deleting a project **cascades** and deletes all of its events (`ON DELETE CASCADE`). Archiving is the recommended way to retire a project without losing history; hard delete is available via the API for users who explicitly want the cascade.

### `events` (time entries)
| column | type | notes |
|---|---|---|
| id | INTEGER PK | |
| user_id | INTEGER NOT NULL FK → users.id | |
| project_id | INTEGER NOT NULL FK → projects.id ON DELETE CASCADE | |
| description | TEXT NOT NULL DEFAULT '' | |
| start_time | INTEGER NOT NULL | unix epoch (UTC seconds) |
| end_time | INTEGER NULL | **NULL = currently active/punched-in** |
| created_at | INTEGER NOT NULL | |
| updated_at | INTEGER NOT NULL | |

**Invariant:** a user may have at most one `events` row with `end_time IS NULL` at a time. Enforced at the application layer inside a transaction (SQLite doesn't easily express "at most one NULL" as a partial unique index pre-3.8, but modern SQLite supports `CREATE UNIQUE INDEX ix_one_active_event ON events(user_id) WHERE end_time IS NULL;` — use this as a DB-level backstop in addition to the app-level check).

### `revoked_tokens`
| column | type | notes |
|---|---|---|
| jti | TEXT PK | JWT id (uuid4), revoked individually |
| user_id | INTEGER NOT NULL FK → users.id | |
| revoked_at | INTEGER NOT NULL | |

---

## 2. Auth design

- JWT signed **HS256** with server-side `API_SECRET` (env var).
- Claims: `sub` (user id), `jti` (uuid4, unique per issued token), `iat`.
- **No `exp`** — tokens are permanent by design ("permanent JWT"), until revoked.
- On every authenticated request, the API checks, in order:
  1. Signature valid against current `API_SECRET`. If `API_SECRET` is rotated, **every** existing token fails signature verification immediately — this is the "global kill switch."
  2. `jti` not present in `revoked_tokens` — supports **per-token** revocation (e.g. "log out this device").
  3. `iat >= users.tokens_valid_after` — supports **per-user, all-devices** revocation ("revoke all my sessions") without needing to enumerate every issued `jti`.
- **Login** (`POST /auth/login`, username+password) issues a brand-new token every time (new `jti`). Multiple tokens per user can be valid simultaneously — one per device (phone, mac, windows, etc.), consistent with the app being installed across devices concurrently.
- **List sessions** (`GET /auth/sessions`) returns the user's non-revoked `jti`s with `iat` and (client-supplied, see below) a device label, so a user can see what's logged in.
- **Revoke one** (`DELETE /auth/sessions/{jti}`) inserts into `revoked_tokens`.
- **Revoke all** (`POST /auth/sessions/revoke-all`) sets `users.tokens_valid_after = now()`.
- Login requests may optionally include a `device_name` string (e.g. "MacBook Pro — menubar", "iPhone 15") to make the sessions list meaningful; store it alongside `revoked_tokens`'-adjacent bookkeeping — add a `sessions` table instead of inferring purely from JWTs if we want device names to persist even for unrevoked/active tokens (recommended — see below).

**Revised for clarity — use a `sessions` table instead of a bare `revoked_tokens` table**, since we need to list active sessions with metadata, not just revoked ones:

### `sessions` (replaces `revoked_tokens` above)
| column | type | notes |
|---|---|---|
| jti | TEXT PK | |
| user_id | INTEGER NOT NULL FK → users.id | |
| device_name | TEXT NULL | client-supplied label at login |
| created_at | INTEGER NOT NULL | |
| revoked_at | INTEGER NULL | NULL = still active |

A token is valid iff: signature checks out AND `sessions.revoked_at IS NULL` for its `jti` AND `iat >= users.tokens_valid_after`.

- Password hashing: **Argon2id** (via `passlib` or `argon2-cffi`).
- Registration is open (`POST /auth/register`, username + password) — no invite gating, no admin approval, per your call.

---

## 3. API surface (FastAPI)

All authenticated routes require `Authorization: Bearer <jwt>`.

```
POST   /auth/register              {username, password} -> {user_id}
POST   /auth/login                 {username, password, device_name?} -> {token, jti}
GET    /auth/sessions              -> [{jti, device_name, created_at, is_current}]
DELETE /auth/sessions/{jti}        -> 204
POST   /auth/sessions/revoke-all   -> 204   (revokes every session incl. the caller's)
GET    /auth/me                    -> {id, username, created_at}

GET    /projects                   ?include_archived=false -> [Project]
POST   /projects                   {name} -> Project
GET    /projects/{id}              -> Project
PATCH  /projects/{id}              {name?, archived?} -> Project
DELETE /projects/{id}              -> 204   (cascades to events)

GET    /events                     ?project_id=&q=&since=&until=&active_only=  -> [Event]
POST   /events                     {project_id, description, start_time?, end_time?} -> Event   (manual create; full CRUD)
GET    /events/{id}                -> Event
PATCH  /events/{id}                {project_id?, description?, start_time?, end_time?} -> Event  (manual edit/correction)
DELETE /events/{id}                -> 204

GET    /events/active              -> Event | 204 No Content   (the one row with end_time IS NULL, if any)
POST   /events/punch-in            {project_id, description} -> Event   (409 if an active event already exists)
POST   /events/punch-out           -> Event   (409 if no active event exists; sets end_time=now())
```

`GET /events/active` is what the client calls on menubar-popup-open / mobile-app-foreground to decide button state ("Begin" vs "Stop") — see §5.

`q` on `GET /events` filters by substring match on `description`; combined with `project_id` for mobile history filtering.

Full CRUD (`PATCH`/`POST` with explicit `start_time`/`end_time`, `DELETE`) exists for correcting mistakes and is available on all clients, even though the menubar UI itself only ever drives it through punch-in/punch-out.

---

## 4. Client architecture (Tauri 2.0 + Vue 3 + TS)

Single codebase, platform-conditional UI:

- **Desktop (macOS/Windows/Linux):** no regular window by default; a **tray icon** with a popup window (Tauri `tray-icon` + a small always-on-demand webview window), similar to menubar utilities. Closing the popup hides it; the app keeps running in the tray. A "Quit" item in the tray's right-click/context menu exits fully.
- **Mobile (iOS/Android):** a normal full-screen app. Main/home screen = punch in/out (same core widget as desktop popup). A separate "History" tab/screen lists past events with project/description filters (`GET /events`).

### Local storage
- **Backend URL**: plain local config (Tauri app config dir — `tauri-plugin-store` or a simple JSON file), not secret.
- **JWT**: OS-native secure storage via `tauri-plugin-keyring` (Keychain / Windows Credential Manager / libsecret on Linux; iOS Keychain / Android Keystore on mobile).
- On every launch and every popup-open/foreground, if a token is stored, call `GET /auth/me` — 401 clears the stored token and forces re-login; otherwise call `GET /events/active` to sync button state.

### Screens
1. **Connect** — enter/edit backend base URL, "Continue." Validated with a lightweight `GET /healthz` before saving.
2. **Login / Register** — username + password; register calls `POST /auth/register` then logs in; login calls `POST /auth/login` with `device_name` set to a platform-derived label (e.g. `os.hostname()` on desktop, device model on mobile).
3. **Main / Punch** —
   - Project picker (dropdown/select, populated from `GET /projects`, excluding archived unless toggled), with inline "+ New project."
   - Description text field.
   - One big button: **Begin** / **Stop**, state derived from `GET /events/active` (see §5 for icon/button state machine).
   - When active, shows a live-updating elapsed-time readout (client-side ticking clock from `start_time`, no polling needed while open).
4. **Sessions** (settings) — list of active sessions from `GET /auth/sessions`, revoke individually or "log out everywhere." Also where the backend URL can be changed and the current device logged out locally.
5. **History** (mobile only, or optional desktop popup tab) — list from `GET /events`, filterable by project and text search on description; tap to edit (calls `PATCH /events/{id}`) or delete.

### Icon / tray states
Three visual states, driven by connection+auth+active-event status:

| State | When | Asset |
|---|---|---|
| **Attention (red)** | No backend URL saved, OR not logged in, OR stored token rejected (401) | `assets/tray/tray-alert-red.png` |
| **Idle (grayscale)** | Logged in, backend reachable, `GET /events/active` returns no active event | `assets/tray/tray-idle-grayscale.png` |
| **Active (green)** | Logged in, `GET /events/active` returns an event with `end_time IS NULL` | `assets/tray/tray-active-green.png` |

These three PNGs already exist at `assets/tray/*.png` (1024×1024, transparent background, generated from `clock2.png` by re-hueing the neon glow while preserving alpha — grayscale is the source image itself). At build time, run each through `tauri icon` (or a resize step) to produce the small tray-resolution bitmaps each OS needs (macOS menu bar ~22×22@2x, Windows tray ~16/32px, Linux appindicator sizes). The **app icon** (dock/taskbar/home-screen icon, which does not change with state) should be a fixed, opaque-background export suitable for iOS (no alpha allowed) — flatten `clock2.png`'s grayscale variant onto a solid dark background for that one fixed export; the tray icon is the only place the red/gray/green state-swap applies.

State transitions are re-evaluated:
- On app start.
- On tray-popup-open / mobile-app-foreground (calls `GET /events/active`, and `GET /auth/me` first if there's any doubt about token validity).
- Immediately after a successful punch-in/punch-out response (optimistic local update, no need to re-fetch).
- On a 401 from any authenticated call (drop token, flip to red, prompt login).

---

## 5. Punch in/out button state machine

```
No backend URL saved        -> screen: "Connect", icon: red
Backend URL saved, no token -> screen: "Login/Register", icon: red
Token present, /auth/me 401 -> clear token, screen: "Login/Register", icon: red
Token present, /auth/me 200:
    GET /events/active -> 204 No Content : icon: grayscale, button: "Begin"
    GET /events/active -> 200 {event}    : icon: green,     button: "Stop"
```

- **Begin** pressed → require project selected (+ optional description) → `POST /events/punch-in` → on success, button flips to "Stop", icon flips green, elapsed timer starts from server-returned `start_time`.
- **Stop** pressed → `POST /events/punch-out` → on success, button flips to "Begin", icon flips grayscale, timer stops, project/description fields reset for the next entry.
- Both calls are idempotent-safe against the DB-level partial unique index — a 409 from a race (e.g. double-click, or punched in from another device in the interim) triggers a re-sync (`GET /events/active`) rather than a raw error screen.

---

## 6. Out of scope / explicit non-goals (v1)

- No project sharing/teams — projects are strictly per-user.
- No admin role — every user only ever sees their own data.
- No reporting/export/invoicing features (timesheets, CSV export, billing rates) — pure punch in/out + history.
- No offline queueing — mobile/desktop require connectivity to punch in/out (matches "sync to backend on popup open" behavior); local caching of the last-known list of projects for display is fine, but writes are online-only.
- No email, password reset flow, or 2FA in v1 — username/password only, revocation is the safety net if a token leaks.

---

## 7. Open items for repo-generation time (not blocking spec, just implementation choices)

- FastAPI project layout (routers/services/models split), migration tool (Alembic vs. just `CREATE TABLE IF NOT EXISTS` given SQLite + small schema).
- Tauri plugin choices: `tauri-plugin-store` vs. hand-rolled JSON for the backend-URL config; confirm `tauri-plugin-keyring` (or platform equivalent) covers iOS/Android keychain access under Tauri 2.0 mobile.
- CI/build matrix for producing macOS/Windows/Linux desktop bundles + iOS/Android store-ready builds from one Tauri project.
