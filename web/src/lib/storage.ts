import type { ApprovalSnapshot, AuditEntry, ProjectOverride } from "../types";

export interface SignoffStep {
  stage: "prepared" | "reviewed" | "approved";
  name: string;
  role: string;
  at: string;
  digest?: string;
}

export interface PersistedReview {
  reviewerName: string;
  weights: Record<string, number>;
  overrides: Record<string, ProjectOverride>;
  audit: AuditEntry[];
  approvals: ApprovalSnapshot[];
  budgetScenarioPct: number;
  signoff: SignoffStep[];
}

export function storageKey(source: string, generatedAt: string): string {
  return `relance.review.v1:${source}:${generatedAt || "undated"}`;
}

export function loadReview(key: string): PersistedReview | null {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PersistedReview>;
    if (!parsed || typeof parsed !== "object") return null;
    return {
      reviewerName: typeof parsed.reviewerName === "string" ? parsed.reviewerName : "",
      weights: parsed.weights && typeof parsed.weights === "object" ? parsed.weights : {},
      overrides: parsed.overrides && typeof parsed.overrides === "object" ? parsed.overrides : {},
      audit: Array.isArray(parsed.audit) ? parsed.audit : [],
      approvals: Array.isArray(parsed.approvals) ? parsed.approvals : [],
      budgetScenarioPct: clampScenario(parsed.budgetScenarioPct),
      signoff: Array.isArray(parsed.signoff) ? parsed.signoff : [],
    };
  } catch {
    return null;
  }
}

export function saveReview(key: string, value: PersistedReview): void {
  localStorage.setItem(key, JSON.stringify(value));
}

export function downloadText(filename: string, contents: string, type: string): void {
  const blob = new Blob([contents], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function auditToCsv(entries: AuditEntry[]): string {
  const header = ["timestamp", "actor", "action", "project_id", "detail", "reason"];
  const lines = [header.join(",")];
  for (const entry of entries) {
    lines.push(
      [entry.at, entry.actor, entry.action, entry.project_id, entry.detail, entry.reason].map(csvCell).join(","),
    );
  }
  return lines.join("\n");
}

function clampScenario(value: unknown): number {
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.min(20, Math.max(-20, Math.round(n)));
}

function csvCell(value: string): string {
  const text = value ?? "";
  if (/[",\n]/.test(text)) return `"${text.replaceAll('"', '""')}"`;
  return text;
}

export function reviewSignature(
  weights: Record<string, number>,
  overrides: Record<string, ProjectOverride>,
  rows: { project_id: string; rank: number; decision: string; score: number; amount_usd: number }[],
): string {
  const orderedWeights = Object.fromEntries(Object.entries(weights).sort(([a], [b]) => a.localeCompare(b)));
  const orderedOverrides = Object.fromEntries(
    Object.entries(overrides)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([id, item]) => [id, { score: item.score, funding: item.funding, reason: item.reason }]),
  );
  return JSON.stringify({ weights: orderedWeights, overrides: orderedOverrides, rows });
}
