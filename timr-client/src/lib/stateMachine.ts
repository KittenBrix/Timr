import type { Event } from "../api/types";

export type TrayIconState = "red" | "gray" | "green";
export type Screen = "connect" | "login" | "main";
export type PunchButton = "begin" | "stop" | null;

export interface DerivedState {
  screen: Screen;
  icon: TrayIconState;
  button: PunchButton;
  activeEvent: Event | null;
}

/**
 * Pure inputs describing where we are in the async bootstrap/foreground
 * check chain (spec §5). `undefined` means "not yet checked" (still
 * loading); `null`/`false` means "checked, and it's absent/invalid".
 */
export interface StateInputs {
  backendUrl: string | null;
  token: string | null;
  /** Result of GET /auth/me: true = 200 OK, false = 401, undefined = not checked yet (or not applicable). */
  authValid: boolean | undefined;
  /** Result of GET /events/active: an Event, null = 204 (none active), undefined = not checked yet. */
  activeEvent: Event | null | undefined;
}

/**
 * Implements the state machine from SPEC.md §5 verbatim:
 *
 *   No backend URL saved        -> screen: "Connect", icon: red
 *   Backend URL saved, no token -> screen: "Login/Register", icon: red
 *   Token present, /auth/me 401 -> clear token, screen: "Login/Register", icon: red
 *   Token present, /auth/me 200:
 *       GET /events/active -> 204 No Content : icon: grayscale, button: "Begin"
 *       GET /events/active -> 200 {event}    : icon: green,     button: "Stop"
 *
 * While `authValid`/`activeEvent` are still `undefined` (checks in flight),
 * we optimistically stay on the "main" screen with a gray icon and no
 * button decision yet, rather than flashing back to login for a network
 * round trip. Callers should treat `button === null` as "still loading."
 */
export function deriveState(inputs: StateInputs): DerivedState {
  if (!inputs.backendUrl) {
    return { screen: "connect", icon: "red", button: null, activeEvent: null };
  }

  if (!inputs.token) {
    return { screen: "login", icon: "red", button: null, activeEvent: null };
  }

  if (inputs.authValid === false) {
    return { screen: "login", icon: "red", button: null, activeEvent: null };
  }

  // Token present; auth/me either OK or not-yet-checked. Decide icon/button
  // from activeEvent if we know it; otherwise show a neutral loading state.
  if (inputs.activeEvent === undefined) {
    return { screen: "main", icon: "gray", button: null, activeEvent: null };
  }

  if (inputs.activeEvent === null) {
    return { screen: "main", icon: "gray", button: "begin", activeEvent: null };
  }

  return { screen: "main", icon: "green", button: "stop", activeEvent: inputs.activeEvent };
}
