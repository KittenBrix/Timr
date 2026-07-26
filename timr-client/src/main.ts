import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import { router } from "./router";
import { useAppStore } from "./stores/app";

const app = createApp(App);
const pinia = createPinia();
app.use(pinia);

const store = useAppStore();
store
  .bootstrap()
  .catch((e) => console.error("bootstrap failed", e))
  .finally(() => {
    app.use(router);
    app.mount("#app");
  });
