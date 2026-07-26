from typing import Optional

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    username: str
    password: str


class RegisterResponse(BaseModel):
    user_id: int


class LoginRequest(BaseModel):
    username: str
    password: str
    device_name: Optional[str] = None


class LoginResponse(BaseModel):
    token: str
    jti: str


class SessionOut(BaseModel):
    jti: str
    device_name: Optional[str] = None
    created_at: int
    is_current: bool


class MeOut(BaseModel):
    id: int
    username: str
    created_at: int


class ProjectCreate(BaseModel):
    name: str


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    archived: Optional[bool] = None


class ProjectOut(BaseModel):
    id: int
    user_id: int
    name: str
    created_at: int
    archived_at: Optional[int] = None


class EventCreate(BaseModel):
    project_id: int
    description: str = ""
    start_time: Optional[int] = None
    end_time: Optional[int] = None


class EventUpdate(BaseModel):
    project_id: Optional[int] = None
    description: Optional[str] = None
    start_time: Optional[int] = None
    end_time: Optional[int] = None


class EventOut(BaseModel):
    id: int
    user_id: int
    project_id: int
    description: str
    start_time: int
    end_time: Optional[int] = None
    created_at: int
    updated_at: int


class PunchInRequest(BaseModel):
    project_id: int
    description: str = ""
