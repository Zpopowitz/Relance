import type { FundingChoice, Project, ProjectOverride, TierName } from "../types";
import { formatWeight } from "./format";

export function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

/** BERDO, flood, and high-needs. The pipeline treats these as one block. */
const ENRICHMENT_KEYS = new Set(["berdo_emissions_gap", "flood_exposure", "deferral_equity"]);

/**
 * Weights that actually score this project.
 * A project with no enrichment reading drops that block and renormalizes the facility weights to 1.
 * A project missing one enrichment reading keeps the facility weights and splits the enrichment share
 * across the readings it has. A missing factor is never scored as zero.
 */
export function effectiveWeights(project: Project, weights: Record<string, number>): Record<string, number> {
  const facility: Record<string, number> = {};
  const enrichment: Record<string, number> = {};
  for (const factor of project.risk.factors) {
    const value = Math.max(0, weights[factor.key] ?? 0);
    if (ENRICHMENT_KEYS.has(factor.key)) enrichment[factor.key] = value;
    else facility[factor.key] = value;
  }
  const enrichmentKeys = Object.keys(enrichment);
  if (!enrichmentKeys.length) return renormalize(facility);
  const facilitySum = Object.values(facility).reduce((total, value) => total + value, 0);
  const enrichmentShare = Math.max(0, 1 - facilitySum);
  const nominalSum = enrichmentKeys.reduce((total, key) => total + enrichment[key], 0);
  const effective: Record<string, number> = { ...facility };
  if (nominalSum <= 1e-12) {
    const share = enrichmentShare / enrichmentKeys.length;
    for (const key of enrichmentKeys) effective[key] = share;
  } else {
    for (const key of enrichmentKeys) effective[key] = (enrichment[key] / nominalSum) * enrichmentShare;
  }
  return effective;
}

export function modelScore(project: Project, weights: Record<string, number>): number {
  const effective = effectiveWeights(project, weights);
  let sum = 0;
  for (const factor of project.risk.factors) {
    sum += (effective[factor.key] ?? 0) * factor.normalized;
  }
  return round1(sum * 100);
}

/** Bands from output/methodology.md: critical 60+, high 45–60, medium 30–45, low below 30. */
export function tierFromScore(score: number): TierName {
  if (score >= 60) return "critical";
  if (score >= 45) return "high";
  if (score >= 30) return "medium";
  return "low";
}

export function renormalize(weights: Record<string, number>): Record<string, number> {
  const keys = Object.keys(weights);
  if (!keys.length) return {};
  const clean = Object.fromEntries(keys.map((key) => [key, Math.max(0, weights[key] || 0)]));
  const sum = keys.reduce((total, key) => total + clean[key], 0);
  if (sum <= 0) {
    const share = 1 / keys.length;
    return Object.fromEntries(keys.map((key) => [key, share]));
  }
  const next = Object.fromEntries(keys.map((key) => [key, clean[key] / sum]));
  const last = keys[keys.length - 1];
  const partial = keys.slice(0, -1).reduce((total, key) => total + next[key], 0);
  next[last] = Math.max(0, 1 - partial);
  return next;
}

/** Keep published weights when they already sum to 1. Renormalize only when they do not. */
export function prepareWeights(published: Record<string, number>, keys: string[]): Record<string, number> {
  if (!keys.length) return {};
  const raw = Object.fromEntries(keys.map((key) => [key, Math.max(0, published[key] ?? 0)]));
  const sum = Object.values(raw).reduce((total, value) => total + value, 0);
  if (sum === 0) return renormalize(raw);
  if (Math.abs(sum - 1) < 0.001) return raw;
  return renormalize(raw);
}

export function weightsClose(left: Record<string, number>, right: Record<string, number>): boolean {
  const keys = new Set([...Object.keys(left), ...Object.keys(right)]);
  for (const key of keys) {
    if (Math.abs((left[key] ?? 0) - (right[key] ?? 0)) > 0.001) return false;
  }
  return true;
}

export function applyWeightEdit(
  current: Record<string, number>,
  key: string,
  nextValue: number,
): Record<string, number> {
  const keys = Object.keys(current);
  if (!keys.includes(key)) return current;
  const value = Math.min(1, Math.max(0, nextValue));
  const others = keys.filter((item) => item !== key);
  const rest = 1 - value;
  const next: Record<string, number> = { ...current, [key]: value };
  if (!others.length) return { [key]: 1 };
  const sumOthers = others.reduce((total, item) => total + Math.max(0, current[item] ?? 0), 0);
  if (sumOthers <= 1e-9) {
    const share = rest / others.length;
    for (const item of others) next[item] = share;
  } else {
    for (const item of others) next[item] = (Math.max(0, current[item] ?? 0) / sumOthers) * rest;
  }
  return renormalize(next);
}

export function describeWeightChange(
  before: Record<string, number>,
  after: Record<string, number>,
  labels: Record<string, string>,
): string {
  const parts: string[] = [];
  for (const key of Object.keys(after)) {
    const from = before[key] ?? 0;
    const to = after[key] ?? 0;
    if (Math.abs(from - to) < 0.001) continue;
    parts.push(`${labels[key] ?? key} ${formatWeight(from)} → ${formatWeight(to)}`);
  }
  return parts.length ? parts.join("; ") : "Weights held at the same values.";
}

export interface RankedProject {
  project: Project;
  modelScore: number;
  adoptedScore: number;
  scoreOverridden: boolean;
  liveRank: number;
  liveTier: TierName;
  tierFromPublished: boolean;
  funding: FundingChoice;
  overrideReason: string;
  overrideReviewer: string;
}

export function rankProjects(
  projects: Project[],
  weights: Record<string, number>,
  overrides: Record<string, ProjectOverride>,
  publishedWeights: Record<string, number>,
): RankedProject[] {
  const usingPublishedWeights = weightsClose(weights, prepareWeights(publishedWeights, Object.keys(weights)));
  const rows = projects.map((project) => {
    const computed = modelScore(project, weights);
    const override = overrides[project.project_id];
    const scoreOverridden = override?.score != null && Number.isFinite(override.score);
    const publishedScore = round1(project.risk.score);
    const model = usingPublishedWeights ? publishedScore : computed;
    const adoptedScore = scoreOverridden ? round1(override.score as number) : model;
    const unchanged = !scoreOverridden && usingPublishedWeights;
    const liveTier = unchanged ? project.risk.tier : tierFromScore(adoptedScore);
    return {
      project,
      modelScore: model,
      adoptedScore,
      scoreOverridden,
      liveRank: 0,
      liveTier,
      tierFromPublished: unchanged,
      funding: override?.funding ?? "auto",
      overrideReason: override?.reason ?? "",
      overrideReviewer: override?.reviewer ?? "",
    };
  });
  const stickToPublished =
    usingPublishedWeights && rows.every((row) => !row.scoreOverridden && row.project.risk.rank > 0);
  rows.sort((a, b) => {
    if (stickToPublished) return a.project.risk.rank - b.project.risk.rank;
    return (
      b.adoptedScore - a.adoptedScore ||
      b.modelScore - a.modelScore ||
      a.project.project_id.localeCompare(b.project.project_id)
    );
  });
  rows.forEach((row, index) => {
    row.liveRank = index + 1;
  });
  return rows;
}
