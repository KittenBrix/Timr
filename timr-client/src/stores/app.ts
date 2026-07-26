import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { invoke } from "@tauri-apps/api/core";
import { fetch as tauriFetch } from "@tauri-apps/plugin-http";
import { load, type Store } from "@tauri-apps/plugin-store";
import { platform, hostname } from "@tauri-apps/plugin-os";

import { ApiClient } from "../api/client";
import type { Event, Project, Session, User } from "../api/types";
import { ApiError } from "../api/types";
import { deriveState, type DerivedState } from "../lib/stateMachine";
import { deriveDeviceName } from "../lib/device";

const CONFIG_STORE_FILE = "config.json";
const BACKEND_URL_KEY = "backendUrl";

let configStorePromise: Promise<Store> | null = null;
function configStore(): Promise<Store> {
  if (!configStorePromise) configStorePromise = load(CONFIG_STORE_FILE, { autoSave: false });
  return configStorePromise;
}

export const useAppStore = defineStore("app", () => {
  const backendUrl = ref<string | null>(null);
  const token = ref<string | null>(null);
  const authValid = ref<boolean | undefined>(undefined);
  const activeEvent = ref<Event | null | undefined>(undefined);
  const user = ref<User | null>(null);
  const projects = ref<Project[]>([]);
  const sessions = ref<Session[]>([]);
  const bootstrapped = ref(false);

  const api = computed(() => new ApiClient(backendUrl.value ?? "", token.value, tauriFetch as unknown as typeof fetch));

  const derived = computed<DerivedState>(() =>
    deriveState({
      backendUrl: backendUrl.value,
      token: token.value,
      authValid: authValid.value,
      activeEvent: activeEvent.value,
    }),
  );

  async function syncTrayIcon() {
    try {
      await invoke("set_tray_icon_state", { state: derived.value.icon });
    } catch {
      // Non-fatal (e.g. running in a browser dev context without Tauri).
    }
  }

  async function deviceName(): Promise<string> {
    try {
      const p = await platform();
      let host: string | null = null;
      try {
        host = await hostname();
      } catch {
        host = null;
      }
      return deriveDeviceName({ platform: p, hostname: host });
    } catch {
      return "Unknown device";
    }
  }

  async function loadConfig() {
    const store = await configStore();
    const saved = await store.get<string>(BACKEND_URL_KEY);
    backendUrl.value = saved ?? null;
  }

  async function saveBackendUrl(url: string) {
    const store = await configStore();
    await store.set(BACKEND_URL_KEY, url);
    await store.save();
    backendUrl.value = url;
  }

  async function checkHealthz(url: string): Promise<boolean> {
    const client = new ApiClient(url, null, tauriFetch as unknown as typeof fetch);
    try {
      await client.healthz();
      return true;
    } catch {
      return false;
    }
  }

  async function loadToken() {
    try {
      token.value = (await invoke<string | null>("secure_get_token")) ?? null;
    } catch {
      token.value = null;
    }
  }

  async function storeToken(newToken: string) {
    token.value = newToken;
    try {
      await invoke("secure_set_token", { token: newToken });
    } catch {
      // best-effort; in-memory token still works for this session
    }
  }

  async function clearToken() {
    token.value = null;
    authValid.value = undefined;
    activeEvent.value = undefined;
    user.value = null;
    try {
      await invoke("secure_delete_token");
    } catch {
      /* ignore */
    }
  }

  /** Runs the spec §4 bootstrap check chain: GET /auth/me, then GET /events/active. */
  async function refreshAuthAndActiveEvent() {
    if (!token.value) return;
    try {
      user.value = await api.value.me();
      authValid.value = true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        await clearToken();
        await syncTrayIcon();
        return;
      }
      // Network/other error: leave authValid as-is (unknown), don't punish
      // the user for a transient outage.
      await syncTrayIcon();
      return;
    }

    try {
      activeEvent.value = await api.value.activeEvent();
    } catch {
      activeEvent.value = undefined;
    }
    await syncTrayIcon();
  }

  async function bootstrap() {
    await loadConfig();
    if (backendUrl.value) {
      await loadToken();
      if (token.value) {
        await refreshAuthAndActiveEvent();
      } else {
        await syncTrayIcon();
      }
    } else {
      await syncTrayIcon();
    }
    bootstrapped.value = true;
  }

  async function register(username: string, password: string) {
    await api.value.register(username, password);
    await login(username, password);
  }

  async function login(username: string, password: string) {
    const device_name = await deviceName();
    const result = await api.value.login(username, password, device_name);
    await storeToken(result.token);
    await refreshAuthAndActiveEvent();
  }

  async function logoutLocal() {
    await clearToken();
    await syncTrayIcon();
  }

  async function loadProjects(includeArchived = false) {
    projects.value = await api.value.listProjects(includeArchived);
  }

  async function createProject(name: string): Promise<Project> {
    const p = await api.value.createProject(name);
    projects.value = [...projects.value, p];
    return p;
  }

  async function punchIn(project_id: number, description: string) {
    try {
      const event = await api.value.punchIn(project_id, description);
      activeEvent.value = event;
      await syncTrayIcon();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        // Raced with another device / double-click: re-sync instead of
        // surfacing a raw error (spec §5).
        activeEvent.value = await api.value.activeEvent();
        await syncTrayIcon();
        return;
      }
      if (e instanceof ApiError && e.status === 401) {
        await clearToken();
        await syncTrayIcon();
      }
      throw e;
    }
  }

  async function punchOut() {
    try {
      const event = await api.value.punchOut();
      activeEvent.value = null;
      await syncTrayIcon();
      return event;
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        activeEvent.value = await api.value.activeEvent();
        await syncTrayIcon();
        return;
      }
      if (e instanceof ApiError && e.status === 401) {
        await clearToken();
        await syncTrayIcon();
      }
      throw e;
    }
  }

  async function loadSessions() {
    sessions.value = await api.value.sessions();
  }

  async function revokeSession(jti: string) {
    await api.value.revokeSession(jti);
    sessions.value = sessions.value.filter((s) => s.jti !== jti);
  }

  async function revokeAll() {
    await api.value.revokeAllSessions();
    await logoutLocal();
  }

  return {
    backendUrl,
    token,
    authValid,
    activeEvent,
    user,
    projects,
    sessions,
    bootstrapped,
    api,
    derived,
    bootstrap,
    loadConfig,
    saveBackendUrl,
    checkHealthz,
    refreshAuthAndActiveEvent,
    register,
    login,
    logoutLocal,
    loadProjects,
    createProject,
    punchIn,
    punchOut,
    loadSessions,
    revokeSession,
    revokeAll,
    syncTrayIcon,
  };
});
