import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { syncData } from "./scripts/sync-data.mjs";

const root = path.dirname(fileURLToPath(import.meta.url));

function syncOutputPlugin(): Plugin {
  return {
    name: "relance-sync-output",
    buildStart() {
      syncData();
    },
    configureServer(server) {
      const outputDir = path.resolve(root, "../output");
      const projectsFile = path.join(outputDir, "projects.json");
      const stampOf = () => (fs.existsSync(projectsFile) ? fs.statSync(projectsFile).mtimeMs : 0);
      let last = stampOf();
      let pending: ReturnType<typeof setTimeout> | null = null;
      const syncIfChanged = () => {
        const next = stampOf();
        if (next === last) return;
        last = next;
        syncData();
        server.ws.send({ type: "full-reload" });
      };
      try {
        server.watcher.add(outputDir);
      } catch {
        /* output/ may not exist yet */
      }
      const timer = setInterval(syncIfChanged, 4000);
      server.httpServer?.once("close", () => clearInterval(timer));
      server.watcher.on("all", (_event, file) => {
        if (!file.startsWith(outputDir)) return;
        if (pending) clearTimeout(pending);
        pending = setTimeout(syncIfChanged, 300);
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), syncOutputPlugin()],
  server: {
    host: "0.0.0.0",
    port: 5173,
  },
  preview: {
    host: "0.0.0.0",
    port: 4173,
  },
});
