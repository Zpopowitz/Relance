import type { Catalog } from "../types";
import { normalizeCostModel } from "./costModel";
import { normalizeEnrichment } from "./enrichment";
import { normalizeAllocation, normalizeArchitecture, normalizeProjectsFile, toCatalog } from "./normalize";

export async function loadCatalog(): Promise<Catalog> {
  const [sourceRes, projectsRes, archRes, allocRes, costRes, enrichRes] = await Promise.all([
    fetch("/data/_source.json", { cache: "no-store" }),
    fetch("/data/projects.json", { cache: "no-store" }),
    fetch("/data/architecture/index.json", { cache: "no-store" }),
    fetch("/data/allocation.json", { cache: "no-store" }),
    fetch("/data/cost_model.json", { cache: "no-store" }),
    fetch("/data/enrichment/buildings_enrichment.json", { cache: "no-store" }),
  ]);
  if (!projectsRes.ok) {
    throw new Error(
      "Could not load project data. From the web folder, run npm install and npm run dev so the data files are copied into place.",
    );
  }
  const sourceJson = sourceRes.ok ? ((await sourceRes.json()) as { source?: string }) : {};
  const source = sourceJson.source === "output" ? "output" : "fixture";
  const projects = normalizeProjectsFile(await projectsRes.json());
  let architecture = null;
  if (archRes.ok) {
    try {
      architecture = normalizeArchitecture(await archRes.json());
    } catch {
      architecture = null;
    }
  }
  let allocation = null;
  if (allocRes.ok) {
    try {
      allocation = normalizeAllocation(await allocRes.json());
    } catch {
      allocation = null;
    }
  }
  const catalog = toCatalog(source, projects, architecture, allocation);
  if (costRes.ok) {
    try {
      catalog.costModel = normalizeCostModel(await costRes.json());
    } catch {
      catalog.costModel = null;
    }
  }
  if (enrichRes.ok) {
    try {
      catalog.enrichment = normalizeEnrichment(await enrichRes.json());
    } catch {
      catalog.enrichment = null;
    }
  }
  return catalog;
}
