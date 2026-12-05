import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const outfile = "/tmp/relance-default-view.test.mjs";
await esbuild.build({
  absWorkingDir: webRoot,
  entryPoints: ["scripts/default-view.test.ts"],
  bundle: true,
  platform: "node",
  format: "esm",
  outfile,
  external: ["node:*"],
});
const result = spawnSync(process.execPath, ["--test", outfile], {
  stdio: "inherit",
  env: { ...process.env, RELANCE_ROOT: path.resolve(webRoot, "..") },
});
process.exit(result.status ?? 1);
