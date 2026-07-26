/**
 * Derives a human-readable device_name for POST /auth/login, per spec §4:
 * "device_name set to a platform-derived label (e.g. os.hostname() on
 * desktop, device model on mobile)."
 *
 * Takes the already-resolved OS-plugin values as plain arguments (rather
 * than importing @tauri-apps/plugin-os directly) so this stays pure and
 * unit-testable; the caller (stores/app.ts) does the async plugin calls.
 */
export function deriveDeviceName(params: {
  platform: string; // "macos" | "windows" | "linux" | "ios" | "android"
  hostname?: string | null;
}): string {
  const { platform, hostname } = params;
  switch (platform) {
    case "macos":
      return hostname ? `${hostname} — menubar` : "Mac — menubar";
    case "windows":
      return hostname ? `${hostname} — tray` : "Windows — tray";
    case "linux":
      return hostname ? `${hostname} — tray` : "Linux — tray";
    case "ios":
      return "iPhone/iPad";
    case "android":
      return "Android device";
    default:
      return hostname ?? "Unknown device";
  }
}
