<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { useAppStore } from "../stores/app";

const store = useAppStore();
const router = useRouter();

const url = ref(store.backendUrl ?? "http://127.0.0.1:8000");
const checking = ref(false);
const error = ref("");

async function onContinue() {
  error.value = "";
  const trimmed = url.value.trim();
  if (!trimmed) {
    error.value = "Enter a backend URL.";
    return;
  }
  checking.value = true;
  try {
    const ok = await store.checkHealthz(trimmed);
    if (!ok) {
      error.value = "Couldn't reach /healthz at that URL. Check it and try again.";
      return;
    }
    await store.saveBackendUrl(trimmed);
    await store.syncTrayIcon();
    router.replace({ name: "login" });
  } finally {
    checking.value = false;
  }
}
</script>

<template>
  <main class="screen">
    <h1>Connect to Timr</h1>
    <p class="hint">Enter the base URL of your timr-api backend.</p>
    <input
      v-model="url"
      type="text"
      placeholder="http://127.0.0.1:8000"
      data-testid="backend-url"
      @keyup.enter="onContinue"
    />
    <button :disabled="checking" data-testid="continue" @click="onContinue">
      {{ checking ? "Checking…" : "Continue" }}
    </button>
    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>

<style scoped>
.screen {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding: 1.5rem;
  max-width: 420px;
  margin: 0 auto;
}
.hint {
  opacity: 0.7;
  margin-top: -0.5rem;
}
.error {
  color: #d33;
}
</style>
