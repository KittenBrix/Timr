import { ApiError } from "./types";
import type {
  Event,
  LoginResponse,
  Project,
  RegisterResponse,
  Session,
  User,
} from "./types";

export type FetchLike = typeof fetch;

export interface EventsQuery {
  project_id?: number;
  q?: string;
  since?: number;
  until?: number;
  active_only?: boolean;
}

/**
 * Thin REST client for the timr-api backend described in SPEC.md §3.
 *
 * Takes a `fetch`-compatible function as a dependency (defaults to the
 * global `fetch`) rather than importing `@tauri-apps/plugin-http` directly,
 * so it can be unit tested with a plain mock in Node/Vitest without needing
 * a Tauri runtime. In the actual app, wire it up with the plugin's `fetch`
 * (see src/stores/app.ts) which bypasses the webview's CORS/CSP
 * restrictions for arbitrary user-configured backend hosts.
 */
export class ApiClient {
  baseUrl: string;
  token: string | null;
  private fetchImpl: FetchLike;

  constructor(baseUrl: string, token: string | null = null, fetchImpl: FetchLike = fetch) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.token = token;
    this.fetchImpl = fetchImpl;
  }

  setToken(token: string | null) {
    this.token = token;
  }

  private async request<T>(
    method: string,
    path: string,
    opts: { body?: unknown; query?: Record<string, unknown>; expectNoContent?: boolean } = {},
  ): Promise<T> {
    let url = `${this.baseUrl}${path}`;
    if (opts.query) {
      const params = new URLSearchParams();
      for (const [k, v] of Object.entries(opts.query)) {
        if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
      }
      const qs = params.toString();
      if (qs) url += `?${qs}`;
    }

    const headers: Record<string, string> = {};
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    if (this.token) headers["Authorization"] = `Bearer ${this.token}`;

    const res = await this.fetchImpl(url, {
      method,
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });

    if (res.status === 204) {
      return undefined as unknown as T;
    }

    let json: unknown = undefined;
    const text = await res.text();
    if (text) {
      try {
        json = JSON.parse(text);
      } catch {
        json = text;
      }
    }

    if (!res.ok) {
      throw new ApiError(res.status, json, `${method} ${path} -> ${res.status}`);
    }

    return json as T;
  }

  healthz(): Promise<unknown> {
    return this.request("GET", "/healthz");
  }

  register(username: string, password: string): Promise<RegisterResponse> {
    return this.request("POST", "/auth/register", { body: { username, password } });
  }

  login(username: string, password: string, device_name?: string): Promise<LoginResponse> {
    return this.request("POST", "/auth/login", { body: { username, password, device_name } });
  }

  me(): Promise<User> {
    return this.request("GET", "/auth/me");
  }

  sessions(): Promise<Session[]> {
    return this.request("GET", "/auth/sessions");
  }

  revokeSession(jti: string): Promise<void> {
    return this.request("DELETE", `/auth/sessions/${encodeURIComponent(jti)}`);
  }

  revokeAllSessions(): Promise<void> {
    return this.request("POST", "/auth/sessions/revoke-all");
  }

  listProjects(includeArchived = false): Promise<Project[]> {
    return this.request("GET", "/projects", { query: { include_archived: includeArchived } });
  }

  createProject(name: string): Promise<Project> {
    return this.request("POST", "/projects", { body: { name } });
  }

  getProject(id: number): Promise<Project> {
    return this.request("GET", `/projects/${id}`);
  }

  updateProject(id: number, patch: { name?: string; archived?: boolean }): Promise<Project> {
    return this.request("PATCH", `/projects/${id}`, { body: patch });
  }

  deleteProject(id: number): Promise<void> {
    return this.request("DELETE", `/projects/${id}`);
  }

  listEvents(query: EventsQuery = {}): Promise<Event[]> {
    return this.request("GET", "/events", { query: query as Record<string, unknown> });
  }

  createEvent(body: {
    project_id: number;
    description: string;
    start_time?: number;
    end_time?: number;
  }): Promise<Event> {
    return this.request("POST", "/events", { body });
  }

  getEvent(id: number): Promise<Event> {
    return this.request("GET", `/events/${id}`);
  }

  updateEvent(
    id: number,
    patch: { project_id?: number; description?: string; start_time?: number; end_time?: number },
  ): Promise<Event> {
    return this.request("PATCH", `/events/${id}`, { body: patch });
  }

  deleteEvent(id: number): Promise<void> {
    return this.request("DELETE", `/events/${id}`);
  }

  /** Returns null on 204 No Content (no active event), per spec §3. */
  async activeEvent(): Promise<Event | null> {
    const result = await this.request<Event | undefined>("GET", "/events/active");
    return result ?? null;
  }

  punchIn(project_id: number, description: string): Promise<Event> {
    return this.request("POST", "/events/punch-in", { body: { project_id, description } });
  }

  punchOut(): Promise<Event> {
    return this.request("POST", "/events/punch-out");
  }
}
