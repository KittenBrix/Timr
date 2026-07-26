import time

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user_id
from app.db import get_db
from app.schemas import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


def _get_owned_project(project_id: int, user_id: int, db):
    row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None or row["user_id"] != user_id:
        # 404 (not 403) for cross-user access, consistently, so existence of
        # another user's project id is never leaked.
        raise HTTPException(status_code=404, detail="project not found")
    return row


@router.get("", response_model=list[ProjectOut])
def list_projects(
    include_archived: bool = False,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    if include_archived:
        rows = db.execute(
            "SELECT * FROM projects WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM projects WHERE user_id = ? AND archived_at IS NULL "
            "ORDER BY id",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    existing = db.execute(
        "SELECT id FROM projects WHERE user_id = ? AND name = ?",
        (user_id, body.name),
    ).fetchone()
    if existing is not None:
        raise HTTPException(status_code=409, detail="project name already exists")
    now = int(time.time())
    cur = db.execute(
        "INSERT INTO projects (user_id, name, created_at, archived_at) "
        "VALUES (?, ?, ?, NULL)",
        (user_id, body.name, now),
    )
    db.commit()
    row = db.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int, user_id: int = Depends(get_current_user_id), db=Depends(get_db)
):
    row = _get_owned_project(project_id, user_id, db)
    return dict(row)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    body: ProjectUpdate,
    user_id: int = Depends(get_current_user_id),
    db=Depends(get_db),
):
    row = _get_owned_project(project_id, user_id, db)

    name = row["name"]
    if body.name is not None and body.name != row["name"]:
        dup = db.execute(
            "SELECT id FROM projects WHERE user_id = ? AND name = ? AND id != ?",
            (user_id, body.name, project_id),
        ).fetchone()
        if dup is not None:
            raise HTTPException(status_code=409, detail="project name already exists")
        name = body.name

    if body.archived is None:
        archived_at = row["archived_at"]
    elif body.archived:
        archived_at = row["archived_at"] or int(time.time())
    else:
        archived_at = None

    db.execute(
        "UPDATE projects SET name = ?, archived_at = ? WHERE id = ?",
        (name, archived_at, project_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return dict(updated)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int, user_id: int = Depends(get_current_user_id), db=Depends(get_db)
):
    _get_owned_project(project_id, user_id, db)
    # ON DELETE CASCADE (with PRAGMA foreign_keys=ON, set per-connection in
    # app.db.get_connection) removes the project's events automatically.
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    db.commit()
    return None
