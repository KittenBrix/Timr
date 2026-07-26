<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { useAppStore } from "../stores/app";

const store = useAppStore();
const router = useRouter();

const busy = ref(false);
const error = ref("");
const backendUrlInput = ref(store.backendUrl ?? "");

onMounted(async () => {
  try {
    await store.loadSessions();
  } catch {
    error.value = "Couldn't load sessions.";
  }
});

function fmt(ts: number) {
  return new Date(ts * 1000).toLocaleString();
}

async function revoke(jti: string) {
  busy.value = true;
  try {
    await store.revokeSession(jti);
  } catch {
    error.value = "Couldn't revoke that session.";
  } finally {
    busy.value = false;
  }
}

async function revokeAllEverywhere() {
  busy.value = true;
  try {
    await store.revokeAll();
    router.replace({ name: "login" });
  } catch {
    error.value = "Couldn't log out everywhere.";
  } finally {
    busy.value = false;
  }
}

async function logoutThisDevice() {
  await store.logoutLocal();
  router.replace({ name: "login" });
}

async function changeBackendUrl() {
  const url = backendUrlInput.value.trim();
  if (!url) return;
  busy.value = true;
  error.value = "";
  try {
    const ok = await store.checkHealthz(url);
    if (!ok) {
      error.value = "Couldn't reach /healthz at that URL.";
      return;
    }
    await store.saveBackendUrl(url);
    await store.logoutLocal();
    router.replace({ name: "login" });
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <main class="screen">
    <h1>Sessions</h1>

    <section>
      <h2>Active sessions</h2>
      <ul class="sessions">
        <li v-for="s in store.sessions" :key="s.jti" class="session-row">
          <div>
            <strong>{{ s.device_name ?? "Unknown device" }}</strong>
            <span v-if="s.is_current" class="badge">this device</span>
            <div class="muted">since {{ fmt(s.created_at) }}</div>
          </div>
          <button :disabled="busy" @click="revoke(s.jti)">Revoke</button>
        </li>
      </ul>
      <button class="danger" :disabled="busy" @click="revokeAllEverywhere">Log out everywhere</button>
      <button :disabled="busy" @click="logoutThisDevice">Log out this device</button>
    </section>

    <section>
      <h2>Backend URL</h2>
      <input v-model="backendUrlInput" placeholder="http://127.0.0.1:8000" />
      <button :disabled="busy" @click="changeBackendUrl">Save &amp; re-login</button>
    </section>

    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>

<style scoped>
.screen {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1.25rem;
  max-width: 480px;
  margin: 0 auto;
}
.sessions {
  list-style: none;
  padding: 0;
  margin: 0 0 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.session-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.5rem;
  border: 1px solid rgba(127, 127, 127, 0.3);
  border-radius: 8px;
}
.badge {
  font-size: 0.7rem;
  background: #2f9e44;
  color: white;
  border-radius: 4px;
  padding: 0.1rem 0.4rem;
  margin-left: 0.5rem;
}
.muted {
  opacity: 0.6;
  font-size: 0.8rem;
}
.danger {
  background: #d33;
  color: white;
}
.error {
  color: #d33;
}
</style>
