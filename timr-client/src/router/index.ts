import { createRouter, createWebHistory } from "vue-router";
import { useAppStore } from "../stores/app";

const routes = [
  { path: "/", redirect: "/main" },
  { path: "/connect", name: "connect", component: () => import("../views/ConnectView.vue") },
  { path: "/login", name: "login", component: () => import("../views/LoginView.vue") },
  { path: "/main", name: "main", component: () => import("../views/MainView.vue") },
  { path: "/sessions", name: "sessions", component: () => import("../views/SessionsView.vue") },
  { path: "/history", name: "history", component: () => import("../views/HistoryView.vue") },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach((to) => {
  const store = useAppStore();
  const { screen } = store.derived;

  // Sessions is reachable any time it's logged in (it's also where the
  // backend URL can be changed, per spec §4 item 4), but gate the rest on
  // the state machine's current screen.
  if (screen === "connect" && to.name !== "connect") return { name: "connect" };
  if (screen === "login" && to.name !== "login" && to.name !== "connect") return { name: "login" };
  if (screen === "main" && (to.name === "connect" || to.name === "login")) return { name: "main" };
  return true;
});
