import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(webRoot, "..");
const outputDir = process.env.RELANCE_OUTPUT_DIR
  ? path.resolve(process.env.RELANCE_OUTPUT_DIR)
  : path.join(repoRoot, "output");
const fixtureDir = path.join(webRoot, "src", "fixtures", "bundle");
const destDir = path.join(webRoot, "public", "data");

/**
 * Copy pipeline output into public/data when output/projects.json exists.
 * Otherwise copy the labeled fixture bundle so `npm run dev` works before
 * Agents A and B land their files. Always writes _source.json.
 */
export function syncData() {
  const realProjects = path.join(outputDir, "projects.json");
  const useOutput = fs.existsSync(realProjects);
  const sourceDir = useOutput ? outputDir : fixtureDir;
  const source = useOutput ? "output" : "fixture";

  if (!fs.existsSync(sourceDir)) {
    fs.mkdirSync(destDir, { recursive: true });
    fs.writeFileSync(
      path.join(destDir, "_source.json"),
      JSON.stringify(
        {
          source: "fixture",
          error: "Fixture bundle is missing and output/projects.json was not found.",
        },
        null,
        2,
      ),
    );
    return { source: "fixture", copied: false, destDir };
  }

  fs.rmSync(destDir, { recursive: true, force: true });
  fs.mkdirSync(destDir, { recursive: true });
  fs.cpSync(sourceDir, destDir, { recursive: true });
  const costModel = path.join(outputDir, "cost_model.json");
  if (fs.existsSync(costModel)) {
    fs.copyFileSync(costModel, path.join(destDir, "cost_model.json"));
  }
  fs.writeFileSync(
    path.join(destDir, "_source.json"),
    JSON.stringify(
      {
        source,
        synced_at: new Date().toISOString(),
        from: useOutput ? "output/" : "web/src/fixtures/bundle/",
        cost_model: fs.existsSync(costModel),
      },
      null,
      2,
    ),
  );
  return { source, copied: true, destDir };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const result = syncData();
  console.log(`sync-data: ${result.source} -> ${path.relative(webRoot, result.destDir) || "public/data"}`);
}
