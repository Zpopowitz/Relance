import type {
  ArchProject,
  ArchitectureIndex,
  BuildingProgram,
  Catalog,
  ProgramSpace,
  Project,
  ProjectsFile,
  PublishedAllocation,
} from "../types";
import { asRecord, bool, emptyToNull, num, str, stringList } from "./coerce";

export function normalizeProjectsFile(raw: unknown): ProjectsFile {
  const doc = asRecord(raw);
  if (!doc) throw new Error("projects.json is not a JSON object.");
  if (!Array.isArray(doc.projects)) {
    const keys = Object.keys(doc).join(", ") || "(none)";
    throw new Error(`projects.json has no projects array. Top-level keys: ${keys}.`);
  }
  const warnings: string[] = [];
  const seen = new Map<string, number>();
  const projects = doc.projects.map((item, index) => normalizeProject(item, index, seen, warnings));
  const weightRecord = asRecord(doc.weights) ?? {};
  const weights: Record<string, number> = {};
  for (const [key, value] of Object.entries(weightRecord)) weights[key] = num(value);
  const weightSum = Object.values(weights).reduce((total, value) => total + value, 0);
  if (Object.keys(weights).length && Math.abs(weightSum - 1) >= 0.001) {
    warnings.push(`Published weights sum to ${weightSum.toFixed(4)}, not 1. The dashboard renormalizes them before scoring.`);
  }
  if (!projects.length) warnings.push("projects.json contains an empty project list.");
  return {
    generated_at: str(doc.generated_at),
    budget_total_usd: num(doc.budget_total_usd, 605_000_000),
    budget_source: str(doc.budget_source) || "Budget source was not labeled in projects.json.",
    weights,
    projects,
    warnings,
  };
}

function normalizeProject(
  raw: unknown,
  index: number,
  seen: Map<string, number>,
  warnings: string[],
): Project {
  const doc = asRecord(raw) ?? {};
  let projectId = str(doc.project_id);
  if (!projectId) {
    projectId = `missing-id-${index + 1}`;
    warnings.push(`Project at index ${index} has no project_id. It is shown as ${projectId}.`);
  }
  const prior = seen.get(projectId) ?? 0;
  seen.set(projectId, prior + 1);
  if (prior > 0) {
    const unique = `${projectId}~${prior + 1}`;
    warnings.push(`Duplicate project_id ${projectId}. The later row is shown as ${unique}.`);
    projectId = unique;
  }
  const cost = asRecord(doc.cost) ?? {};
  const risk = asRecord(doc.risk) ?? {};
  const factors = Array.isArray(risk.factors) ? risk.factors : [];
  return {
    project_id: projectId,
    project_name: str(doc.project_name) || projectId,
    school_name: str(doc.school_name) || "School not named",
    building_id: emptyToNull(doc.building_id),
    neighborhood: emptyToNull(doc.neighborhood),
    project_type: str(doc.project_type) || "other",
    needs_building_program: bool(doc.needs_building_program),
    cost: {
      total_usd: num(cost.total_usd),
      capital_plan_usd: num(cost.capital_plan_usd),
      estimate_low_usd: num(cost.estimate_low_usd),
      estimate_high_usd: num(cost.estimate_high_usd),
      basis: str(cost.basis),
      sources: stringList(cost.sources),
    },
    risk: {
      score: num(risk.score),
      rank: Math.max(0, Math.round(num(risk.rank))),
      tier: (str(risk.tier) || "low").toLowerCase(),
      factors: factors
        .map((factor, factorIndex) => normalizeFactor(factor, factorIndex, warnings, projectId))
        .filter((factor): factor is Project["risk"]["factors"][number] => factor !== null),
    },
    data_flags: stringList(doc.data_flags),
    brief_path: str(doc.brief_path),
    rank_stability: readStability(doc.rank_stability),
  };
}

function readMembership(raw: unknown): import("../types").StabilityMembership[] {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((item) => {
    if (typeof item === "string") return [{ project_id: item, pct_funded: null, median_rank: null, base_rank: null }];
    const row = asRecord(item);
    if (!row) return [];
    const projectId = str(row.project_id);
    if (!projectId) return [];
    const pct = num(row.pct_funded, NaN);
    const median = num(row.median_rank, NaN);
    const base = num(row.base_rank, NaN);
    return [{
      project_id: projectId,
      pct_funded: Number.isFinite(pct) ? pct : null,
      median_rank: Number.isFinite(median) ? median : null,
      base_rank: Number.isFinite(base) ? base : null,
    }];
  });
}

function readStability(raw: unknown): Project["rank_stability"] {
  const doc = asRecord(raw);
  if (!doc) return null;
  const median = num(doc.median_rank ?? doc.median ?? doc.p50, NaN);
  const p10 = num(doc.p10_rank ?? doc.p10 ?? doc.rank_p10, NaN);
  const p90 = num(doc.p90_rank ?? doc.p90 ?? doc.rank_p90, NaN);
  if (!Number.isFinite(median) || !Number.isFinite(p10) || !Number.isFinite(p90)) return null;
  const spread = p90 - p10;
  const funded = num(doc.pct_funded, NaN);
  const label = str(doc.label ?? doc.stability ?? doc.badge).toLowerCase()
    || (Number.isFinite(funded) && funded >= 95 && spread <= 3 ? "robust" : spread >= 4 || (Number.isFinite(funded) && funded < 95) ? "swing" : "robust");
  return {
    median,
    p10,
    p90,
    label,
    pct_funded: Number.isFinite(funded) ? funded : null,
    pct_in_top10: Number.isFinite(num(doc.pct_in_top10, NaN)) ? num(doc.pct_in_top10) : null,
  };
}

function normalizeFactor(
  raw: unknown,
  index: number,
  warnings: string[],
  projectId: string,
): Project["risk"]["factors"][number] | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const key = str(doc.key) || `factor_${index + 1}`;
  const normalized = num(doc.normalized);
  if (normalized < 0 || normalized > 1) {
    warnings.push(
      `${projectId} factor ${key} has normalized ${normalized}, outside 0–1. Scoring uses the value clamped to that range.`,
    );
  }
  const rawValue = doc.raw_value;
  return {
    key,
    label: str(doc.label) || key,
    weight: num(doc.weight),
    raw_value:
      typeof rawValue === "number" || typeof rawValue === "string" ? rawValue : rawValue == null ? "" : String(rawValue),
    normalized: Math.min(1, Math.max(0, normalized)),
    contribution: num(doc.contribution),
    source_file: str(doc.source_file) || "source not recorded",
    source_is_simulated: bool(doc.source_is_simulated),
    explanation: str(doc.explanation),
  };
}

export function normalizeArchitecture(raw: unknown): ArchitectureIndex {
  const doc = asRecord(raw);
  const projects = doc && Array.isArray(doc.projects) ? doc.projects : [];
  return {
    generated_at: str(doc?.generated_at),
    projects: projects
      .map((item) => normalizeArchProject(item))
      .filter((item): item is ArchProject => item !== null),
  };
}

function normalizeArchProject(raw: unknown): ArchProject | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const projectId = str(doc.project_id);
  if (!projectId) return null;
  const sheets = Array.isArray(doc.sheets) ? doc.sheets : [];
  return {
    project_id: projectId,
    project_name: str(doc.project_name) || projectId,
    school_name: str(doc.school_name),
    building_id: emptyToNull(doc.building_id),
    design_enrollment: doc.design_enrollment == null || doc.design_enrollment === "" ? null : num(doc.design_enrollment),
    grades: str(doc.grades),
    gross_sf: doc.gross_sf == null || doc.gross_sf === "" ? null : num(doc.gross_sf),
    program_path: str(doc.program_path),
    program_md_path: str(doc.program_md_path),
    sheets: sheets
      .map((sheet, index) => {
        const record = asRecord(sheet);
        if (!record) return null;
        const svg = str(record.svg_path ?? record.path);
        if (!svg) return null;
        return {
          sheet_number: str(record.sheet_number ?? record.number) || `Sheet ${index + 1}`,
          title: str(record.title) || "Untitled sheet",
          svg_path: svg,
        };
      })
      .filter((sheet): sheet is ArchProject["sheets"][number] => sheet !== null),
    planset_pdf_path: emptyToNull(doc.planset_pdf_path),
    model_glb: emptyToNull(doc.model_glb),
    render: emptyToNull(doc.render),
    render_cutaway: emptyToNull(doc.render_cutaway),
    walkthrough: emptyToNull(doc.walkthrough ?? doc.walkthrough_mp4 ?? doc.walkthrough_path),
    sources: stringList(doc.sources),
    assumptions: stringList(doc.assumptions),
  };
}

export function normalizeProgram(raw: unknown): BuildingProgram {
  const doc = asRecord(raw) ?? {};
  const spacesRaw = Array.isArray(doc.spaces) ? doc.spaces : [];
  const spaces: ProgramSpace[] = spacesRaw.map((item) => {
    const space = asRecord(item) ?? {};
    const count = num(space.count ?? space.qty, 0);
    const nsfEach = num(space.nsf_each ?? space.nsf ?? space.area_nsf);
    const nsfTotal = space.nsf_total == null ? count * nsfEach : num(space.nsf_total);
    return {
      category: str(space.category),
      name: str(space.name) || "Unnamed space",
      count,
      nsf_each: nsfEach,
      nsf_total: nsfTotal,
      notes: str(space.notes),
    };
  });
  const summed = spaces.reduce((total, space) => total + space.nsf_total, 0);
  return {
    project_id: str(doc.project_id),
    design_enrollment: doc.design_enrollment == null || doc.design_enrollment === "" ? null : num(doc.design_enrollment),
    enrollment_is_simulated: bool(doc.enrollment_is_simulated),
    grades: str(doc.grades),
    standard: str(doc.standard),
    spaces,
    total_nsf: doc.total_nsf == null || doc.total_nsf === "" ? summed : num(doc.total_nsf),
    grossing_factor: doc.grossing_factor == null || doc.grossing_factor === "" ? null : num(doc.grossing_factor),
    gross_sf: doc.gross_sf == null || doc.gross_sf === "" ? null : num(doc.gross_sf),
    assumptions: stringList(doc.assumptions),
    sources: stringList(doc.sources),
  };
}

export function normalizeAllocation(raw: unknown): PublishedAllocation | null {
  const doc = asRecord(raw);
  if (!doc || !Array.isArray(doc.funded) || !Array.isArray(doc.deferred)) return null;
  return {
    budget_total_usd: num(doc.budget_total_usd),
    method: str(doc.method),
    funded: doc.funded.map((item) => {
      const row = asRecord(item) ?? {};
      return {
        project_id: str(row.project_id),
        amount_usd: num(row.amount_usd),
        cumulative_usd: num(row.cumulative_usd),
        rank: num(row.rank),
      };
    }),
    deferred: doc.deferred.map((item) => {
      const row = asRecord(item) ?? {};
      return {
        project_id: str(row.project_id),
        amount_usd: num(row.amount_usd),
        rank: num(row.rank),
        reason: str(row.reason),
      };
    }),
    cut_line_rank: num(doc.cut_line_rank),
    unallocated_usd: num(doc.unallocated_usd),
    robust_funded: readMembership(doc.robust_funded),
    swing_projects: readMembership(doc.swing_projects),
  };
}

export function factorMeta(file: ProjectsFile): { order: string[]; labels: Record<string, string> } {
  const order: string[] = [];
  const labels: Record<string, string> = {};
  const seen = new Set<string>();
  const push = (key: string, label?: string) => {
    if (!key || seen.has(key)) {
      if (key && label && !labels[key]) labels[key] = label;
      return;
    }
    seen.add(key);
    order.push(key);
    if (label) labels[key] = label;
  };
  for (const key of Object.keys(file.weights)) push(key);
  for (const project of file.projects) {
    for (const factor of project.risk.factors) push(factor.key, factor.label);
  }
  for (const key of order) {
    if (!labels[key]) labels[key] = key.replaceAll("_", " ");
  }
  return { order, labels };
}

export function toCatalog(
  source: "fixture" | "output",
  file: ProjectsFile,
  architecture: ArchitectureIndex | null,
  allocation: PublishedAllocation | null,
): Catalog {
  const meta = factorMeta(file);
  const architectureById = new Map<string, ArchProject>();
  for (const project of architecture?.projects ?? []) {
    if (!architectureById.has(project.project_id)) architectureById.set(project.project_id, project);
  }
  return {
    source,
    generatedAt: file.generated_at,
    budgetTotal: file.budget_total_usd,
    budgetSource: file.budget_source,
    publishedWeights: file.weights,
    projects: file.projects,
    factorOrder: meta.order,
    factorLabels: meta.labels,
    architectureById,
    publishedAllocation: allocation,
    costModel: null,
    enrichment: null,
    warnings: file.warnings,
  };
}
