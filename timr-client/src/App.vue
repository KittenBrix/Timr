<script setup lang="ts">
import { onMounted, ref } from "vue";
import { platform } from "@tauri-apps/plugin-os";
import { useAppStore } from "./stores/app";

const isMobile = ref(false);
const store = useAppStore();

onMounted(async () => {
  try {
    const p = await platform();
    isMobile.value = p === "ios" || p === "android";
  } catch {
    isMobile.value = false;
  }
});
</script>

<template>
  <div class="shell" :class="{ mobile: isMobile }">
    <router-view />

    <nav v-if="isMobile && store.derived.screen === 'main'" class="tabbar">
      <router-link to="/main" class="tab">Punch</router-link>
      <router-link to="/history" class="tab">History</router-link>
      <router-link to="/sessions" class="tab">Settings</router-link>
    </nav>
  </div>
</template>

<style>
:root {
  color-scheme: light dark;
  font-family: -apple-system, Inter, Avenir, Helvetica, Arial, sans-serif;
  font-size: 15px;
  color: #0f0f0f;
  background-color: #f6f6f6;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
}

.shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.tabbar {
  display: flex;
  border-top: 1px solid rgba(127, 127, 127, 0.3);
  margin-top: auto;
}

.tab {
  flex: 1;
  text-align: center;
  padding: 0.9rem 0;
  text-decoration: none;
  color: inherit;
  font-size: 0.85rem;
}

.tab.router-link-active {
  font-weight: 600;
}

button {
  cursor: pointer;
  border-radius: 8px;
  border: 1px solid transparent;
  padding: 0.6em 1.2em;
  font-size: 1em;
  font-weight: 500;
  font-family: inherit;
}

input, select {
  font-family: inherit;
  font-size: 1em;
  padding: 0.5em 0.7em;
  border-radius: 6px;
  border: 1px solid rgba(127, 127, 127, 0.4);
}

@media (prefers-color-scheme: dark) {
  :root {
    color: #f6f6f6;
    background-color: #1e1e22;
  }
}
</style>
