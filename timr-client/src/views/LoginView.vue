<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { useAppStore } from "../stores/app";
import { ApiError } from "../api/types";

const store = useAppStore();
const router = useRouter();

const mode = ref<"login" | "register">("login");
const username = ref("");
const password = ref("");
const busy = ref(false);
const error = ref("");

function friendlyError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 401) return "Invalid username or password.";
    if (e.status === 409) return "That username is already taken.";
    const body = e.body as { detail?: string } | undefined;
    if (body?.detail) return body.detail;
  }
  return "Something went wrong. Check your connection and try again.";
}

async function submit() {
  error.value = "";
  if (!username.value.trim() || !password.value) {
    error.value = "Enter a username and password.";
    return;
  }
  busy.value = true;
  try {
    if (mode.value === "register") {
      await store.register(username.value.trim(), password.value);
    } else {
      await store.login(username.value.trim(), password.value);
    }
    router.replace({ name: "main" });
  } catch (e) {
    error.value = friendlyError(e);
  } finally {
    busy.value = false;
  }
}

function changeBackend() {
  router.push({ name: "connect" });
}
</script>

<template>
  <main class="screen">
    <h1>{{ mode === "login" ? "Log in" : "Register" }}</h1>

    <input v-model="username" type="text" placeholder="Username" data-testid="username" autocomplete="username" />
    <input
      v-model="password"
      type="password"
      placeholder="Password"
      data-testid="password"
      autocomplete="current-password"
      @keyup.enter="submit"
    />

    <button :disabled="busy" data-testid="submit" @click="submit">
      {{ busy ? "Please wait…" : mode === "login" ? "Log in" : "Register" }}
    </button>

    <button class="link" @click="mode = mode === 'login' ? 'register' : 'login'">
      {{ mode === "login" ? "Need an account? Register" : "Have an account? Log in" }}
    </button>

    <p v-if="error" class="error">{{ error }}</p>

    <button class="link" @click="changeBackend">Change backend URL</button>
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
.link {
  background: none;
  border: none;
  color: #396cd8;
  padding: 0.2rem;
}
.error {
  color: #d33;
}
</style>
