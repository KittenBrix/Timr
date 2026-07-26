// Mirrors SPEC.md §1 (data model) / §3 (API surface).

export interface Project {
  id: number;
  user_id: number;
  name: string;
  created_at: number;
  archived_at: number | null;
}

export interface Event {
  id: number;
  user_id: number;
  project_id: number;
  description: string;
  start_time: number;
  end_time: number | null;
  created_at: number;
  updated_at: number;
}

export interface Session {
  jti: string;
  device_name: string | null;
  created_at: number;
  is_current: boolean;
}

export interface User {
  id: number;
  username: string;
  created_at: number;
}

export interface LoginResponse {
  token: string;
  jti: string;
}

export interface RegisterResponse {
  user_id: number;
}

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, body: unknown, message?: string) {
    super(message ?? `API error ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}
