<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useAppStore } from "../stores/app";
import type { Event } from "../api/types";

const store = useAppStore();

const events = ref<Event[]>([]);
const projectFilter = ref<number | "">("");
const query = ref("");
const busy = ref(false);
const error = ref("");
const editing = ref<Event | null>(null);
const editDescription = ref("");
const editProjectId = ref<number | null>(null);

async function load() {
  busy.value = true;
  error.value = "";
  try {
    events.value = await store.api.listEvents({
      project_id: projectFilter.value === "" ? undefined : projectFilter.value,
      q: query.value || undefined,
    });
  } catch {
    error.value = "Couldn't load history.";
  } finally {
    busy.value = false;
  }
}

onMounted(async () => {
  await store.loadProjects(true);
  await load();
});

function projectName(id: number) {
  return store.projects.find((p) => p.id === id)?.name ?? `#${id}`;
}

function fmt(ts: number | null) {
  if (ts === null) return "—";
  return new Date(ts * 1000).toLocaleString();
}

function startEdit(ev: Event) {
  editing.value = ev;
  editDescription.value = ev.description;
  editProjectId.value = ev.project_id;
}

async function saveEdit() {
  if (!editing.value) return;
  busy.value = true;
  try {
    await store.api.updateEvent(editing.value.id, {
      description: editDescription.value,
      project_id: editProjectId.value ?? undefined,
    });
    editing.value = null;
    await load();
  } catch {
    error.value = "Couldn't save the edit.";
  } finally {
    busy.value = false;
  }
}

async function remove(ev: Event) {
  busy.value = true;
  try {
    await store.api.deleteEvent(ev.id);
    await load();
  } catch {
    error.value = "Couldn't delete that entry.";
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <main class="screen">
    <h1>History</h1>

    <div class="filters">
      <select v-model="projectFilter" @change="load">
        <option value="">All projects</option>
        <option v-for="p in store.projects" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <input v-model="query" placeholder="Search description…" @keyup.enter="load" @change="load" />
    </div>

    <ul class="events">
      <li v-for="ev in events" :key="ev.id" class="event-row">
        <template v-if="editing?.id === ev.id">
          <select v-model.number="editProjectId">
            <option v-for="p in store.projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <input v-model="editDescription" />
          <button :disabled="busy" @click="saveEdit">Save</button>
          <button @click="editing = null">Cancel</button>
        </template>
        <template v-else>
          <div>
            <strong>{{ projectName(ev.project_id) }}</strong>
            <span v-if="ev.description"> — {{ ev.description }}</span>
            <div class="muted">{{ fmt(ev.start_time) }} → {{ fmt(ev.end_time) }}</div>
          </div>
          <div class="row-actions">
            <button @click="startEdit(ev)">Edit</button>
            <button class="danger" :disabled="busy" @click="remove(ev)">Delete</button>
          </div>
        </template>
      </li>
    </ul>

    <p v-if="error" class="error">{{ error }}</p>
  </main>
</template>

<style scoped>
.screen {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1.25rem;
  max-width: 560px;
  margin: 0 auto;
  width: 100%;
}
.filters {
  display: flex;
  gap: 0.5rem;
}
.events {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.event-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.5rem;
  border: 1px solid rgba(127, 127, 127, 0.3);
  border-radius: 8px;
}
.row-actions {
  display: flex;
  gap: 0.4rem;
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
