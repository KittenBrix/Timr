<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useAppStore } from "../stores/app";

const store = useAppStore();
const router = useRouter();

const selectedProjectId = ref<number | null>(null);
const description = ref("");
const newProjectName = ref("");
const showNewProject = ref(false);
const busy = ref(false);
const error = ref("");
const now = ref(Date.now());

let ticker: ReturnType<typeof setInterval> | undefined;

onMounted(async () => {
  await store.refreshAuthAndActiveEvent();
  await store.loadProjects();
  if (!selectedProjectId.value && store.projects.length > 0) {
    selectedProjectId.value = store.projects[0].id;
  }
  ticker = setInterval(() => {
    now.value = Date.now();
  }, 1000);
});

onBeforeUnmount(() => {
  if (ticker) clearInterval(ticker);
});

const activeEvent = computed(() => store.derived.activeEvent);
const button = computed(() => store.derived.button);

const elapsed = computed(() => {
  if (!activeEvent.value) return "00:00:00";
  const startMs = activeEvent.value.start_time * 1000;
  const diff = Math.max(0, Math.floor((now.value - startMs) / 1000));
  const h = Math.floor(diff / 3600);
  const m = Math.floor((diff % 3600) / 60);
  const s = diff % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
});

watch(
  () => activeEvent.value,
  (ev) => {
    if (ev) {
      selectedProjectId.value = ev.project_id;
      description.value = ev.description;
    }
  },
  { immediate: true },
);

async function addProject() {
  const name = newProjectName.value.trim();
  if (!name) return;
  busy.value = true;
  error.value = "";
  try {
    const p = await store.createProject(name);
    selectedProjectId.value = p.id;
    newProjectName.value = "";
    showNewProject.value = false;
  } catch {
    error.value = "Couldn't create project.";
  } finally {
    busy.value = false;
  }
}

async function onPunch() {
  error.value = "";
  busy.value = true;
  try {
    if (button.value === "begin") {
      if (!selectedProjectId.value) {
        error.value = "Pick a project first.";
        return;
      }
      await store.punchIn(selectedProjectId.value, description.value);
    } else if (button.value === "stop") {
      await store.punchOut();
      description.value = "";
    }
  } catch {
    error.value = "That didn't go through. Try again.";
  } finally {
    busy.value = false;
  }
}

const isActive = computed(() => button.value === "stop");
</script>

<template>
  <main class="screen">
    <header class="topbar">
      <h1>Timr</h1>
      <div class="nav-links">
        <button class="link" @click="router.push({ name: 'history' })">History</button>
        <button class="link" @click="router.push({ name: 'sessions' })">Settings</button>
      </div>
    </header>

    <label class="field">
      <span>Project</span>
      <select v-model.number="selectedProjectId" :disabled="isActive" data-testid="project-select">
        <option v-for="p in store.projects" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
    </label>

    <button v-if="!isActive" class="link" @click="showNewProject = !showNewProject">
      + New project
    </button>
    <div v-if="showNewProject && !isActive" class="new-project">
      <input v-model="newProjectName" placeholder="Project name" @keyup.enter="addProject" />
      <button :disabled="busy" @click="addProject">Add</button>
    </div>

    <label class="field">
      <span>Description</span>
      <input v-model="description" :disabled="isActive" placeholder="What are you working on?" data-testid="description" />
    </label>

    <div v-if="isActive" class="elapsed" data-testid="elapsed">{{ elapsed }}</div>

    <button
      class="punch-btn"
      :class="{ active: isActive }"
      :disabled="busy || button === null"
      data-testid="punch-btn"
      @click="onPunch"
    >
      {{ button === "stop" ? "Stop" : "Begin" }}
    </button>

    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>

<style scoped>
.screen {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding: 1.25rem;
  max-width: 420px;
  margin: 0 auto;
  width: 100%;
}
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.nav-links {
  display: flex;
  gap: 0.5rem;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  font-size: 0.85rem;
  opacity: 0.85;
}
.new-project {
  display: flex;
  gap: 0.5rem;
}
.elapsed {
  font-size: 2rem;
  font-variant-numeric: tabular-nums;
  text-align: center;
  font-weight: 600;
}
.punch-btn {
  padding: 1rem;
  font-size: 1.1rem;
  font-weight: 700;
  background: #2f9e44;
  color: white;
}
.punch-btn.active {
  background: #d9480f;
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
