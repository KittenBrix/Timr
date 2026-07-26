import { describe, expect, it } from "vitest";
import { deriveState } from "./stateMachine";
import type { Event } from "../api/types";

const sampleEvent: Event = {
  id: 1,
  user_id: 1,
  project_id: 1,
  description: "writing tests",
  start_time: 1_000,
  end_time: null,
  created_at: 1_000,
  updated_at: 1_000,
};

describe("deriveState (spec §5 state machine)", () => {
  it("no backend URL saved -> connect screen, red icon", () => {
    const result = deriveState({
      backendUrl: null,
      token: null,
      authValid: undefined,
      activeEvent: undefined,
    });
    expect(result).toEqual({ screen: "connect", icon: "red", button: null, activeEvent: null });
  });

  it("backend URL saved, no token -> login screen, red icon", () => {
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: null,
      authValid: undefined,
      activeEvent: undefined,
    });
    expect(result).toEqual({ screen: "login", icon: "red", button: null, activeEvent: null });
  });

  it("token present but /auth/me 401 -> login screen, red icon", () => {
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: "abc",
      authValid: false,
      activeEvent: undefined,
    });
    expect(result).toEqual({ screen: "login", icon: "red", button: null, activeEvent: null });
  });

  it("token present, auth/me ok, checks still in flight -> main screen, neutral gray, no button decision", () => {
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: "abc",
      authValid: true,
      activeEvent: undefined,
    });
    expect(result.screen).toBe("main");
    expect(result.icon).toBe("gray");
    expect(result.button).toBeNull();
  });

  it("token present, auth/me ok, no active event -> main screen, grayscale icon, Begin button", () => {
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: "abc",
      authValid: true,
      activeEvent: null,
    });
    expect(result).toEqual({ screen: "main", icon: "gray", button: "begin", activeEvent: null });
  });

  it("token present, auth/me ok, active event -> main screen, green icon, Stop button", () => {
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: "abc",
      authValid: true,
      activeEvent: sampleEvent,
    });
    expect(result).toEqual({
      screen: "main",
      icon: "green",
      button: "stop",
      activeEvent: sampleEvent,
    });
  });

  it("authValid undefined is treated as 'not yet known 401', not forced to login, once token exists", () => {
    // Guards against a regression where an in-flight /auth/me check would
    // briefly bounce the user back to the login screen.
    const result = deriveState({
      backendUrl: "http://localhost:8000",
      token: "abc",
      authValid: undefined,
      activeEvent: undefined,
    });
    expect(result.screen).toBe("main");
  });
});
