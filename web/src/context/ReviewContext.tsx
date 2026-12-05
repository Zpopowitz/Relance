import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import { allocateBudget, type AllocationResult } from "../lib/allocation";
import { applyWeightEdit, describeWeightChange, prepareWeights, rankProjects, renormalize, weightsClose, type RankedProject } from "../lib/scoring";
import { formatCompactUSD, formatUSD } from "../lib/format";
import { loadReview, reviewSignature, saveReview, storageKey, type PersistedReview } from "../lib/storage";
import type { ApprovalSnapshot, AuditEntry, Catalog, FundingChoice, ProjectOverride, SnapshotRow } from "../types";

interface ReviewValue {
  catalog: Catalog;
  reviewerName: string;
  setReviewerName: (name: string) => void;
  reviewerInputRef: RefObject<HTMLInputElement | null>;
  nameHint: boolean;
  canEdit: boolean;
  weights: Record<string, number>;
  usingPublishedWeights: boolean;
  updateWeight: (key: string, value: number) => void;
  adjustWeight: (key: string, value: number) => void;
  commitWeights: () => void;
  resetWeights: () => void;
  overrides: Record<string, ProjectOverride>;
  applyOverride: (
    projectId: string,
    input: { score: number | null; funding: FundingChoice; reason: string },
  ) => { ok: true } | { ok: false; error: string };
  clearOverride: (projectId: string) => { ok: true } | { ok: false; error: string };
  ranked: RankedProject[];
  allocation: AllocationResult;
  audit: AuditEntry[];
  approvals: ApprovalSnapshot[];
  latestApproval: ApprovalSnapshot | null;
  liveDiffersFromApproval: boolean;
  approve: (approver: string, note: string) => { ok: true } | { ok: false; error: string };
budgetScenarioPct: number;
  scenarioBudget: number;
  setBudgetScenario: (pct: number) => void;
  commitBudgetScenario: () => void;
  signoff: import("../lib/storage").SignoffStep[];
  recordSignoff: (input: { stage: "prepared" | "reviewed" | "approved"; name: string; role: string }) => Promise<{ ok: true; digest?: string } | { ok: false; error: string }>;
  approveDraft: (input: { projectId: string; draft: string; sources: string[] }) => { ok: true } | { ok: false; error: string };
  restoreSnapshot: (id: string) => void;
  resetSession: () => void;
}

const ReviewContext = createContext<ReviewValue | null>(null);

export function useReview(): ReviewValue {
  const value = useContext(ReviewContext);
  if (!value) throw new Error("Review session is not available.");
  return value;
}

function initialReview(catalog: Catalog): PersistedReview {
  const prepared = prepareWeights(catalog.publishedWeights, catalog.factorOrder);
  const stored = loadReview(storageKey(catalog.source, catalog.generatedAt));
  if (!stored) {
    return { reviewerName: "", weights: prepared, overrides: {}, audit: [], approvals: [], budgetScenarioPct: 0, signoff: [] };
  }
  const merged: Record<string, number> = { ...prepared };
  for (const key of catalog.factorOrder) {
    const value = stored.weights?.[key];
    if (typeof value === "number" && Number.isFinite(value)) merged[key] = value;
  }
  const missing = catalog.factorOrder.some((key) => typeof stored.weights?.[key] !== "number");
  return {
    reviewerName: stored.reviewerName ?? "",
    weights: missing ? renormalize(merged) : prepareWeights(merged, catalog.factorOrder),
    overrides: stored.overrides ?? {},
    audit: Array.isArray(stored.audit) ? stored.audit : [],
    approvals: Array.isArray(stored.approvals) ? stored.approvals : [],
    budgetScenarioPct: stored.budgetScenarioPct ?? 0,
    signoff: stored.signoff ?? [],
  };
}

function makeEntry(actor: string, action: string, projectId: string, detail: string, reason: string): AuditEntry {
  return {
    id: crypto.randomUUID(),
    at: new Date().toISOString(),
    actor,
    action,
    project_id: projectId,
    detail,
    reason,
  };
}

export function ReviewProvider({ catalog, children }: { catalog: Catalog; children: ReactNode }) {
  const [state, setState] = useState<PersistedReview>(() => initialReview(catalog));
  const [nameHint, setNameHint] = useState(false);
  const reviewerInputRef = useRef<HTMLInputElement>(null);
  const committed = useRef(state.weights);
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => {
    saveReview(storageKey(catalog.source, catalog.generatedAt), state);
  }, [catalog.generatedAt, catalog.source, state]);

  const published = useMemo(
    () => prepareWeights(catalog.publishedWeights, catalog.factorOrder),
    [catalog.factorOrder, catalog.publishedWeights],
  );

  const ranked = useMemo(
    () => rankProjects(catalog.projects, state.weights, state.overrides, catalog.publishedWeights),
    [catalog.projects, catalog.publishedWeights, state.overrides, state.weights],
  );

  const scenarioBudget = catalog.budgetTotal * (1 + state.budgetScenarioPct / 100);
  const allocation = useMemo(
    () => allocateBudget(ranked, scenarioBudget),
    [ranked, scenarioBudget],
  );

  const signature = useMemo(() => {
    const rows = snapshotRows(allocation).map((row) => ({
      project_id: row.project_id,
      rank: row.rank,
      decision: row.decision,
      score: row.score,
      amount_usd: row.amount_usd,
    }));
    return reviewSignature(state.weights, state.overrides, rows);
  }, [allocation, state.overrides, state.weights]);

  const latestApproval = state.approvals[0] ?? null;
  const liveDiffersFromApproval = latestApproval ? latestApproval.signature !== signature : false;
  const canEdit = state.reviewerName.trim().length >= 2;

  const ensureReviewer = () => {
    if (stateRef.current.reviewerName.trim().length >= 2) {
      setNameHint(false);
      return true;
    }
    setNameHint(true);
    reviewerInputRef.current?.focus();
    return false;
  };

  const updateWeight = (key: string, value: number) => {
    if (!ensureReviewer()) return;
    setState((prev) => ({ ...prev, weights: applyWeightEdit(prev.weights, key, value) }));
  };

  const writeWeightAudit = (previous: PersistedReview, nextWeights: Record<string, number>): PersistedReview => {
    if (weightsClose(committed.current, nextWeights)) {
      return { ...previous, weights: nextWeights };
    }
    const actor = previous.reviewerName.trim();
    const entry = makeEntry(
      actor,
      "weight_change",
      "",
      describeWeightChange(committed.current, nextWeights, catalog.factorLabels),
      "Adjusted factor weights.",
    );
    committed.current = nextWeights;
    return { ...previous, weights: nextWeights, audit: [entry, ...previous.audit] };
  };

  const adjustWeight = (key: string, value: number) => {
    if (!ensureReviewer()) return;
    const previous = stateRef.current;
    const nextWeights = applyWeightEdit(previous.weights, key, value);
    setState(writeWeightAudit(previous, nextWeights));
  };

  const commitWeights = () => {
    const previous = stateRef.current;
    if (previous.reviewerName.trim().length < 2) return;
    if (weightsClose(committed.current, previous.weights)) return;
    setState(writeWeightAudit(previous, previous.weights));
  };

  const resetWeights = () => {
    if (!ensureReviewer()) return;
    const actor = stateRef.current.reviewerName.trim();
    committed.current = published;
    const entry = makeEntry(actor, "weight_reset", "", "Restored the published factor weights.", "Reset weights to the published set.");
    setState((prev) => ({ ...prev, weights: published, audit: [entry, ...prev.audit] }));
  };

  const applyOverride = (
    projectId: string,
    input: { score: number | null; funding: FundingChoice; reason: string },
  ) => {
    if (!ensureReviewer()) return { ok: false as const, error: "Enter your name in the header before changing a project." };
    const reason = input.reason.trim();
    if (reason.length < 8) {
      return { ok: false as const, error: "Write a reason of at least 8 characters. It is stored in the audit log." };
    }
    if (input.score != null && (!Number.isFinite(input.score) || input.score < 0 || input.score > 100)) {
      return { ok: false as const, error: "A score override must be between 0 and 100." };
    }
    const actor = stateRef.current.reviewerName.trim();
    const project = catalog.projects.find((item) => item.project_id === projectId);
    const name = project?.project_name ?? projectId;
    const next: ProjectOverride = {
      score: input.score == null ? null : Math.round(input.score * 10) / 10,
      funding: input.funding,
      reviewer: actor,
      reason,
      at: new Date().toISOString(),
    };
    const detail = `${name}: ${next.score == null ? "model score" : `score ${next.score}`} · decision ${next.funding}.`;
    const entry = makeEntry(actor, "project_override", projectId, detail, reason);
    setState((prev) => ({
      ...prev,
      overrides: { ...prev.overrides, [projectId]: next },
      audit: [entry, ...prev.audit],
    }));
    return { ok: true as const };
  };

  const clearOverride = (projectId: string) => {
    if (!ensureReviewer()) return { ok: false as const, error: "Enter your name in the header before changing a project." };
    if (!stateRef.current.overrides[projectId]) return { ok: true as const };
    const actor = stateRef.current.reviewerName.trim();
    const project = catalog.projects.find((item) => item.project_id === projectId);
    const entry = makeEntry(
      actor,
      "override_cleared",
      projectId,
      `Cleared the override on ${project?.project_name ?? projectId}.`,
      "Cleared the project override.",
    );
    setState((prev) => {
      const overrides = { ...prev.overrides };
      delete overrides[projectId];
      return { ...prev, overrides, audit: [entry, ...prev.audit] };
    });
    return { ok: true as const };
  };

  const approve = (approver: string, note: string) => {
    const actor = approver.trim() || stateRef.current.reviewerName.trim();
    if (actor.length < 2) return { ok: false as const, error: "Enter the approver's name. The snapshot records who signed." };
    const current = stateRef.current;
    const rows = snapshotRows(allocation);
    const funded = allocation.funded.length;
    const noteText = note.trim();
    const snapshot: ApprovalSnapshot = {
      id: crypto.randomUUID(),
      at: new Date().toISOString(),
      approver: actor,
      note: noteText,
      weights: { ...current.weights },
      overrides: structuredClone(current.overrides),
      rows,
      budget_total_usd: catalog.budgetTotal,
      funded_usd: allocation.fundedUsd,
      deferred_usd: allocation.deferredUsd,
      unallocated_usd: allocation.unallocatedUsd,
      cut_line_rank: allocation.cutLineRank,
      signature,
    };
    const entry = makeEntry(
      actor,
      "approval",
      "",
      `Approved the ranking. ${funded} funded (${formatUSD(allocation.fundedUsd)}), ${allocation.deferred.length} deferred, ${formatCompactUSD(allocation.unallocatedUsd)} unallocated.`,
      noteText || "Approved the live ranking.",
    );
    setState((prev) => ({ ...prev, approvals: [snapshot, ...prev.approvals], audit: [entry, ...prev.audit] }));
    return { ok: true as const };
  };

  const approveDraft = (input: { projectId: string; draft: string; sources: string[] }) => {
    if (!ensureReviewer()) {
      return { ok: false as const, error: "Enter your name in the header before approving a draft." };
    }
    const actor = stateRef.current.reviewerName.trim();
    const sources = input.sources.length ? ` Sources: ${input.sources.join("; ")}` : "";
    const entry = makeEntry(
      actor,
      "draft_approved",
      input.projectId,
      `Approved an assistant draft. ${input.draft}${sources}`,
      "DRAFT, requires staff sign-off. Staff approved this draft for the audit log.",
    );
    setState((prev) => ({ ...prev, audit: [entry, ...prev.audit] }));
    return { ok: true as const };
  };

  const restoreSnapshot = (id: string) => {
    const snapshot = stateRef.current.approvals.find((item) => item.id === id);
    if (!snapshot) return;
    if (!ensureReviewer()) return;
    const weights = { ...snapshot.weights };
    const overrides = structuredClone(snapshot.overrides);
    committed.current = weights;
    const actor = stateRef.current.reviewerName.trim() || snapshot.approver;
    const entry = makeEntry(actor, "restore", "", `Restored the approved snapshot signed by ${snapshot.approver}.`, "Restored the approved snapshot.");
    setState((prev) => ({ ...prev, weights, overrides, audit: [entry, ...prev.audit] }));
  };

  const setBudgetScenario = (pct: number) => {
    if (!ensureReviewer()) return;
    const next = Math.min(20, Math.max(-20, Math.round(pct)));
    setState((prev) => ({ ...prev, budgetScenarioPct: next }));
  };

  const commitBudgetScenario = () => {
    const previous = stateRef.current;
    const actor = previous.reviewerName.trim();
    if (actor.length < 2) return;
    const pct = previous.budgetScenarioPct;
    const envelope = catalog.budgetTotal * (1 + pct / 100);
    const entry = makeEntry(
      actor,
      "budget_scenario",
      "",
      `Envelope ${pct >= 0 ? "+" : ""}${pct}% → ${formatUSD(envelope)}. The cut line was recomputed in rank order, skipping projects that do not fit.`,
      "Changed the budget scenario.",
    );
    setState((prev) => ({ ...prev, audit: [entry, ...prev.audit] }));
  };

  const recordSignoff = async (input: { stage: "prepared" | "reviewed" | "approved"; name: string; role: string }) => {
    const name = input.name.trim();
    const role = input.role.trim();
    if (name.length < 2 || role.length < 2) {
      return { ok: false as const, error: "Enter a name and a role for this step." };
    }
    const order = ["prepared", "reviewed", "approved"] as const;
    const have = new Set(stateRef.current.signoff.map((step) => step.stage));
    const needed = order[order.indexOf(input.stage) - 1];
    if (needed && !have.has(needed)) {
      return { ok: false as const, error: `Record ${needed} before ${input.stage}.` };
    }
    let digest: string | undefined;
    if (input.stage === "approved") {
      const rows = snapshotRows(allocation).map((row) => ({
        project_id: row.project_id,
        rank: row.rank,
        score: row.score,
        decision: row.decision,
        amount_usd: row.amount_usd,
      }));
      const payload = {
        budget_usd: scenarioBudget,
        scenario_pct: stateRef.current.budgetScenarioPct,
        weights: stateRef.current.weights,
        overrides: stateRef.current.overrides,
        ranking: rows,
      };
      const { canonicalJson, sha256Hex } = await import("../lib/canonical");
      digest = await sha256Hex(canonicalJson(payload));
    }
    const step = {
      stage: input.stage,
      name,
      role,
      at: new Date().toISOString(),
      digest,
    };
    const detail = digest
      ? `Approved. This exact ranking was approved. SHA-256 ${digest}`
      : `${input.stage[0].toUpperCase()}${input.stage.slice(1)} by ${name}, ${role}.`;
    const entry = makeEntry(name, `signoff_${input.stage}`, "", detail, `Sign-off chain: ${input.stage}.`);
    setState((prev) => ({
      ...prev,
      signoff: [...prev.signoff.filter((item) => item.stage !== input.stage), step],
      audit: [entry, ...prev.audit],
    }));
    return { ok: true as const, digest };
  };

  const approveDraft = (input: { projectId: string; draft: string; sources: string[] }) => {
    if (!ensureReviewer()) {
      return { ok: false as const, error: "Enter your name in the header before approving a draft." };
    }
    const actor = stateRef.current.reviewerName.trim();
    const sources = input.sources.length ? ` Sources: ${input.sources.join("; ")}` : "";
    const entry = makeEntry(
      actor,
      "draft_approved",
      input.projectId,
      `Approved an assistant draft. ${input.draft}${sources}`,
      "DRAFT, requires staff sign-off. Staff approved this draft for the audit log.",
    );
    setState((prev) => ({ ...prev, audit: [entry, ...prev.audit] }));
    return { ok: true as const };
  };

  const resetSession = () => {
    committed.current = published;
    setState((prev) => ({
      reviewerName: prev.reviewerName,
      weights: published,
      overrides: {},
      audit: [],
      approvals: [],
      budgetScenarioPct: 0,
      signoff: [],
    }));
  };

  const value: ReviewValue = {
    catalog,
    reviewerName: state.reviewerName,
    setReviewerName: (name) => {
      if (name.trim().length >= 2) setNameHint(false);
      setState((prev) => ({ ...prev, reviewerName: name }));
    },
    reviewerInputRef,
    nameHint,
    canEdit,
    weights: state.weights,
    usingPublishedWeights: weightsClose(state.weights, published),
    updateWeight,
    adjustWeight,
    commitWeights,
    resetWeights,
    overrides: state.overrides,
    applyOverride,
    clearOverride,
    ranked,
    allocation,
    audit: state.audit,
    approvals: state.approvals,
    latestApproval,
    liveDiffersFromApproval,
    approve,
budgetScenarioPct: state.budgetScenarioPct,
    scenarioBudget,
    setBudgetScenario,
    commitBudgetScenario,
    signoff: state.signoff,
    recordSignoff,
    approveDraft,
    restoreSnapshot,
    resetSession,
  };

  return <ReviewContext.Provider value={value}>{children}</ReviewContext.Provider>;
}

function snapshotRows(allocation: AllocationResult): SnapshotRow[] {
  const funded = allocation.funded.map((row) => ({
    project_id: row.project.project.project_id,
    project_name: row.project.project.project_name,
    school_name: row.project.project.school_name,
    score: row.project.adoptedScore,
    rank: row.project.liveRank,
    tier: row.project.liveTier,
    decision: "funded" as const,
    amount_usd: row.amountUsd,
    reason: row.priority ? "Reviewer funded" : "",
  }));
  const deferred = allocation.deferred.map((row) => ({
    project_id: row.project.project.project_id,
    project_name: row.project.project.project_name,
    school_name: row.project.project.school_name,
    score: row.project.adoptedScore,
    rank: row.project.liveRank,
    tier: row.project.liveTier,
    decision: "deferred" as const,
    amount_usd: row.amountUsd,
    reason: row.reason,
  }));
  return [...funded, ...deferred].sort((a, b) => a.rank - b.rank);
}
