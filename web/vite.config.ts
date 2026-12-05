import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { syncData } from "./scripts/sync-data.mjs";

const root = path.dirname(fileURLToPath(import.meta.url));
const dataRoot = path.resolve(root, "public/data");

const dataTypes: Record<string, string> = {
  ".json": "application/json; charset=utf-8",
  ".md": "text/markdown; charset=utf-8",
  ".svg": "image/svg+xml",
  ".pdf": "application/pdf",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".glb": "model/gltf-binary",
  ".mp4": "video/mp4",
  ".webm": "video/webm",
  ".gltf": "model/gltf+json",
};

/** Serve /data from disk. Vite's public-file list is fixed at startup, so files synced later would otherwise fall through to index.html. */
function serveDataPlugin(): Plugin {
  return {
    name: "relance-serve-data",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const raw = req.url?.split("?")[0] ?? "";
        if (!raw.startsWith("/data/")) return next();
        let pathname = raw;
        try {
          pathname = decodeURIComponent(raw);
        } catch {
          return next();
        }
        const file = path.resolve(dataRoot, pathname.slice("/data/".length));
        if (file !== dataRoot && !file.startsWith(dataRoot + path.sep)) return next();
        if (!fs.existsSync(file) || !fs.statSync(file).isFile()) return next();
        const type = dataTypes[path.extname(file).toLowerCase()] ?? "application/octet-stream";
        res.setHeader("Content-Type", type);
        res.setHeader("Cache-Control", "no-cache");
        fs.createReadStream(file).pipe(res);
      });
    },
  };
}

function syncOutputPlugin(): Plugin {
  return {
    name: "relance-sync-output",
    buildStart() {
      syncData();
    },
    configureServer(server) {
      const outputDir = process.env.RELANCE_OUTPUT_DIR
        ? path.resolve(process.env.RELANCE_OUTPUT_DIR)
        : path.resolve(root, "../output");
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

const agentOrigin = `http://127.0.0.1:${process.env.RELANCE_AGENT_PORT || "8787"}`;

export default defineConfig({
  plugins: [react(), serveDataPlugin(), syncOutputPlugin()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": { target: agentOrigin, changeOrigin: true },
      "/family": { target: agentOrigin, changeOrigin: true },
      "/memo": { target: agentOrigin, changeOrigin: true },
    },
  },
  preview: {
    host: "0.0.0.0",
    port: 4173,
    proxy: {
      "/api": { target: agentOrigin, changeOrigin: true },
      "/family": { target: agentOrigin, changeOrigin: true },
      "/memo": { target: agentOrigin, changeOrigin: true },
    },
  },
});
