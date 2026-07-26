import { describe, expect, it } from "vitest";
import { deriveDeviceName } from "./device";

describe("deriveDeviceName", () => {
  it("labels macOS with hostname + menubar", () => {
    expect(deriveDeviceName({ platform: "macos", hostname: "Brix-MacBook-Pro" })).toBe(
      "Brix-MacBook-Pro — menubar",
    );
  });

  it("falls back to a generic label when hostname is unavailable", () => {
    expect(deriveDeviceName({ platform: "macos", hostname: null })).toBe("Mac — menubar");
  });

  it("labels windows/linux with tray suffix", () => {
    expect(deriveDeviceName({ platform: "windows", hostname: "DESKTOP-1" })).toBe("DESKTOP-1 — tray");
    expect(deriveDeviceName({ platform: "linux", hostname: "workstation" })).toBe("workstation — tray");
  });

  it("labels mobile platforms without a hostname", () => {
    expect(deriveDeviceName({ platform: "ios" })).toBe("iPhone/iPad");
    expect(deriveDeviceName({ platform: "android" })).toBe("Android device");
  });
});
