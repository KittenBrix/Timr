import sqlite3
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.auth import get_current_user_id
from app.db import get_db
from app.schemas import EventCreate, EventOut, EventUpdate, PunchInRequest

router = APIRouter(prefix="/events", tags=["events"])


def _project_owned(project_id: int, user_id: int, db) -> None:
    row = db.execute(
        "SELECT id FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="project not found")


def _get_owned_event(event_id: int, user_id: int, db):
    row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None or row["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="event not found")
    return row


# NOTE: literal-path routes (/active, /punch-in, /punch-out) are declared
# before the parameterized /{event_id} routes further down so they take
# precedence in route matching.


@router.get("", response_model=list[EventOut])
def list_events(
    project_id: Optional[int] = None,
    q: Optional[str] = None,
    since: Optional[int] = None,
    until: Optional[int] = None,
    active_only: Optional[bool] = None,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    clauses = ["user_id = ?"]
    params: list = [user_id]
    if project_id is not None:
        clauses.append("project_id = ?")
        params.append(project_id)
    if q:
        clauses.append("description LIKE ?")
        params.append(f"%{q}%")
    if since is not None:
        clauses.append("start_time >= ?")
        params.append(since)
    if until is not None:
        clauses.append("start_time <= ?")
        params.append(until)
    if active_only:
        clauses.append("end_time IS NULL")
    sql = "SELECT * FROM events WHERE " + " AND ".join(clauses) + " ORDER BY start_time DESC"
    rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.get("/active")
def get_active_event(
    user_id: int = Depends(get_current_user_id), db=Depends(get_db)
):
    row = db.execute(
        "SELECT * FROM events WHERE user_id = ? AND end_time IS NULL", (user_id,)
    ).fetchone()
    if row is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return dict(row)


@router.post("/punch-in", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def punch_in(
    body: PunchInRequest,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    _project_owned(body.project_id, user_id, db)
    existing = db.execute(
        "SELECT id FROM events WHERE user_id = ? AND end_time IS NULL", (user_id,)
    ).fetchone()
    if existing is not None:
        raise HTTPException(status_code=409, detail="an active event already exists")
    now = int(time.time())
    try:
        cur = db.execute(
            "INSERT INTO events "
            "(user_id, project_id, description, start_time, end_time, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, NULL, ?, ?)",
            (user_id, body.project_id, body.description, now, now, now),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        # Race: another request punched in between our check and insert;
        # the DB-level partial unique index is the real backstop here.
        raise HTTPException(status_code=409, detail="an active event already exists")
    row = db.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.post("/punch-out", response_model=EventOut)
def punch_out(user_id: int = Depends(get_current_user_id), db=Depends(get_db)):
    row = db.execute(
        "SELECT * FROM events WHERE user_id = ? AND end_time IS NULL", (user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=409, detail="no active event")
    now = int(time.time())
    db.execute(
        "UPDATE events SET end_time = ?, updated_at = ? WHERE id = ?",
        (now, now, row["id"]),
    )
    db.commit()
    updated = db.execute("SELECT * FROM events WHERE id = ?", (row["id"],)).fetchone()
    return dict(updated)


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    body: EventCreate,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    _project_owned(body.project_id, user_id, db)
    now = int(time.time())
    start_time = body.start_time if body.start_time is not None else now
    end_time = body.end_time
    try:
        cur = db.execute(
            "INSERT INTO events "
            "(user_id, project_id, description, start_time, end_time, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, body.project_id, body.description, start_time, end_time, now, now),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="an active event already exists")
    row = db.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.get("/{event_id}", response_model=EventOut)
def get_event(
    event_id: int, user_id: int = Depends(get_current_user_id), db=Depends(get_db)
):
    row = _get_owned_event(event_id, user_id, db)
    return dict(row)


@router.patch("/{event_id}", response_model=EventOut)
def update_event(
    event_id: int,
    body: EventUpdate,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    row = _get_owned_event(event_id, user_id, db)
    if body.project_id is not None:
        _project_owned(body.project_id, user_id, db)

    fields_set = body.model_fields_set
    project_id = body.project_id if body.project_id is not None else row["project_id"]
    description = body.description if body.description is not None else row["description"]
    start_time = body.start_time if body.start_time is not None else row["start_time"]
    # end_time needs tri-state handling: absent (keep), explicit null (clear
    # / mark active), explicit int (set) -- a plain `is not None` check would
    # make it impossible to ever clear end_time back to active via PATCH.
    end_time = body.end_time if "end_time" in fields_set else row["end_time"]
    now = int(time.time())
    try:
        db.execute(
            "UPDATE events SET project_id = ?, description = ?, start_time = ?, "
            "end_time = ?, updated_at = ? WHERE id = ?",
            (project_id, description, start_time, end_time, now, event_id),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="an active event already exists")
    updated = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return dict(updated)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: int, user_id: int = Depends(get_current_user_id), db=Depends(get_db)
):
    _get_owned_event(event_id, user_id, db)
    db.execute("DELETE FROM events WHERE id = ?", (event_id,))
    db.commit()
    return None
