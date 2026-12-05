import type { CostModel, CostModelProject, DelaySlice } from "../types";
import { asRecord, bool, emptyToNull, num, str, stringList } from "./coerce";

export function normalizeCostModel(raw: unknown): CostModel | null {
  const doc = asRecord(raw);
  if (!doc || !Array.isArray(doc.projects)) return null;
  const totals = asRecord(doc.totals) ?? {};
  const projects = doc.projects
    .map((item) => normalizeCostProject(item))
    .filter((item): item is CostModelProject => item !== null);
  if (!projects.length) return null;
  return {
    generated_at: str(doc.generated_at),
    description: str(doc.description),
    problems: stringList(doc.data_problems),
    totals: {
      project_count: num(totals.project_count, projects.length),
      capital_plan_usd: num(totals.capital_plan_usd),
      escalated_usd: num(totals.escalated_usd),
      msba_reimbursement_usd: num(totals.msba_reimbursement_usd),
      net_city_cost_usd: num(totals.net_city_cost_usd),
      delay_1yr_usd: num(totals.cost_of_delay_1yr_usd),
      delay_3yr_usd: num(totals.cost_of_delay_3yr_usd),
      delay_3yr_once_usd: num(totals.cost_of_delay_3yr_buildings_once_usd),
      delay_5yr_usd: num(totals.cost_of_delay_5yr_usd),
    },
    uncertainty: readPackageUncertainty(totals.uncertainty),
    projects,
  };
}

function readPackageUncertainty(raw: unknown): CostModel["uncertainty"] {
  const doc = asRecord(raw);
  if (!doc) return null;
  const draws = num(doc.draws, NaN);
  return {
    draws: Number.isFinite(draws) ? draws : null,
    envelope_usd: numberOrNull(doc.envelope_usd),
    gross: readBand(asRecord(doc)?.gross_escalated_usd),
    net: readBand(doc.net_city_cost_usd),
    gross_fy27_only: readBand(asRecord(doc.fy27_budgets_only)?.gross_escalated_usd),
    point_gross: numberOrNull(doc.point_estimate_gross_escalated_usd),
    point_net: numberOrNull(doc.point_estimate_net_city_cost_usd),
    method: str(doc.method),
  };
}

function numberOrNull(value: unknown): number | null {
  const n = num(value, NaN);
  return Number.isFinite(n) ? n : null;
}

function normalizeCostProject(raw: unknown): CostModelProject | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const projectId = str(doc.project_id);
  if (!projectId) return null;
  const delay = asRecord(doc.cost_of_delay_usd) ?? {};
  const byHorizon = asRecord(doc.delay_drivers_by_horizon) ?? {};
  const fallback = slices(doc.delay_drivers);
  return {
    project_id: projectId,
    project_name: str(doc.project_name) || projectId,
    school_name: str(doc.school_name),
    building_id: emptyToNull(doc.building_id),
    neighborhood: emptyToNull(doc.neighborhood),
    project_type: str(doc.project_type) || "other",
    capital_plan_usd: num(doc.capital_plan_usd),
    escalated_usd: num(doc.escalated_usd),
    msba_reimbursement_usd: num(doc.msba_reimbursement_usd),
    msba_reimbursement_rate: num(doc.msba_reimbursement_rate),
    msba_eligible: bool(doc.msba_eligible),
    msba_in_pipeline: bool(doc.msba_in_pipeline),
    net_city_cost_usd: num(doc.net_city_cost_usd),
    delay_1yr_usd: num(delay["1yr"]),
    delay_3yr_usd: num(delay["3yr"]),
    delay_5yr_usd: num(delay["5yr"]),
    delay_3yr_rank: num(doc.cost_of_delay_3yr_rank),
    range: readCostRange(doc.range ?? doc.cost_range),
    delay_range: readBand(asRecord(doc.range)?.cost_of_delay_3yr_usd),
    horizons: {
      "1yr": slices(byHorizon["1yr"]).length ? slices(byHorizon["1yr"]) : [],
      "3yr": slices(byHorizon["3yr"]).length ? slices(byHorizon["3yr"]) : fallback,
      "5yr": slices(byHorizon["5yr"]),
    },
    notes: stringList(doc.notes),
    data_flags: stringList(doc.data_flags),
  };
}

function readBand(raw: unknown): CostModelProject["range"] {
  const doc = asRecord(raw);
  if (!doc) return null;
  const p10 = num(doc.p10 ?? doc.P10 ?? doc.low, NaN);
  const p50 = num(doc.p50 ?? doc.P50 ?? doc.mid ?? doc.median, NaN);
  const p90 = num(doc.p90 ?? doc.P90 ?? doc.high, NaN);
  if (![p10, p50, p90].every(Number.isFinite)) return null;
  return { p10, p50, p90 };
}

function readCostRange(raw: unknown): CostModelProject["range"] {
  const doc = asRecord(raw);
  if (!doc) return null;
  return readBand(doc.net_city_cost_usd) ?? readBand(doc);
}

function slices(value: unknown): DelaySlice[] {
  if (!Array.isArray(value)) return [];
  return value.map((item) => {
    const row = asRecord(item) ?? {};
    return {
      label: str(row.label) || "Other",
      usd: num(row.usd),
      source: str(row.source),
      is_simulated: bool(row.is_simulated),
    };
  });
}

export function sliceTone(label: string): string {
  const text = label.toLowerCase();
  if (text.includes("escalat")) return "escalation";
  if (text.includes("work order") || text.includes("repair")) return "repair";
  if (text.includes("energy")) return "energy";
  if (text.includes("berdo")) return "berdo";
  return "other";
}
