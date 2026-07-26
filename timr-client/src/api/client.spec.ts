import { describe, expect, it, vi } from "vitest";
import { ApiClient } from "./client";
import { ApiError } from "./types";

function mockResponse(status: number, body?: unknown): Response {
  const text = body === undefined ? "" : JSON.stringify(body);
  return {
    status,
    ok: status >= 200 && status < 300,
    text: async () => text,
  } as unknown as Response;
}

describe("ApiClient", () => {
  it("sends Authorization header when a token is set, and none when it isn't", async () => {
    const calls: RequestInit[] = [];
    const fetchImpl = vi.fn(async (_url: string, init: RequestInit) => {
      calls.push(init);
      return mockResponse(200, { id: 1, username: "a", created_at: 0 });
    });

    const client = new ApiClient("http://api.test", "tok123", fetchImpl as unknown as typeof fetch);
    await client.me();
    expect((calls[0].headers as Record<string, string>)["Authorization"]).toBe("Bearer tok123");

    client.setToken(null);
    await client.me();
    expect((calls[1].headers as Record<string, string>)["Authorization"]).toBeUndefined();
  });

  it("strips trailing slashes from the base URL and builds query strings", async () => {
    const urls: string[] = [];
    const fetchImpl = vi.fn(async (url: string) => {
      urls.push(url);
      return mockResponse(200, []);
    });
    const client = new ApiClient("http://api.test/", null, fetchImpl as unknown as typeof fetch);
    await client.listEvents({ project_id: 5, q: "foo bar" });
    expect(urls[0]).toBe("http://api.test/events?project_id=5&q=foo+bar");
  });

  it("activeEvent() returns null on 204 No Content", async () => {
    const fetchImpl = vi.fn(async () => mockResponse(204));
    const client = new ApiClient("http://api.test", "tok", fetchImpl as unknown as typeof fetch);
    const result = await client.activeEvent();
    expect(result).toBeNull();
  });

  it("activeEvent() returns the event on 200", async () => {
    const event = {
      id: 1,
      user_id: 1,
      project_id: 1,
      description: "",
      start_time: 100,
      end_time: null,
      created_at: 100,
      updated_at: 100,
    };
    const fetchImpl = vi.fn(async () => mockResponse(200, event));
    const client = new ApiClient("http://api.test", "tok", fetchImpl as unknown as typeof fetch);
    const result = await client.activeEvent();
    expect(result).toEqual(event);
  });

  it("throws ApiError with status+body on non-2xx responses", async () => {
    const fetchImpl = vi.fn(async () => mockResponse(409, { detail: "already punched in" }));
    const client = new ApiClient("http://api.test", "tok", fetchImpl as unknown as typeof fetch);
    await expect(client.punchIn(1, "x")).rejects.toMatchObject({
      status: 409,
      body: { detail: "already punched in" },
    });
  });

  it("propagates a real ApiError instance (instanceof check works)", async () => {
    const fetchImpl = vi.fn(async () => mockResponse(401, {}));
    const client = new ApiClient("http://api.test", "tok", fetchImpl as unknown as typeof fetch);
    try {
      await client.me();
      expect.unreachable();
    } catch (e) {
      expect(e).toBeInstanceOf(ApiError);
      expect((e as ApiError).status).toBe(401);
    }
  });

  it("login posts device_name and returns token/jti", async () => {
    let capturedBody = "";
    const fetchImpl = vi.fn(async (_url: string, init: RequestInit) => {
      capturedBody = init.body as string;
      return mockResponse(200, { token: "jwt-abc", jti: "uuid-1" });
    });
    const client = new ApiClient("http://api.test", null, fetchImpl as unknown as typeof fetch);
    const result = await client.login("alice", "pw", "MacBook — menubar");
    expect(JSON.parse(capturedBody)).toEqual({
      username: "alice",
      password: "pw",
      device_name: "MacBook — menubar",
    });
    expect(result).toEqual({ token: "jwt-abc", jti: "uuid-1" });
  });
});
