import type { RankedProject } from "./scoring";
import { formatUSD } from "./format";

export interface AllocatedRow {
  project: RankedProject;
  amountUsd: number;
  cumulativeUsd: number;
  priority: boolean;
}

export interface DeferredRow {
  project: RankedProject;
  amountUsd: number;
  reason: string;
}

export interface AllocationResult {
  budget: number;
  funded: AllocatedRow[];
  deferred: DeferredRow[];
  fundedUsd: number;
  deferredUsd: number;
  unallocatedUsd: number;
  cutLineRank: number;
  hasHoles: boolean;
}

/**
 * Fund in rank order. A reviewer "fund" override is reserved first.
 * A project that does not fit is skipped so a smaller project behind it can still be funded.
 * "Defer" keeps a project out even when the dollars would fit.
 */
export function allocateBudget(ranked: RankedProject[], budget: number): AllocationResult {
  const funded: AllocatedRow[] = [];
  const deferred: DeferredRow[] = [];
  const decided = new Set<string>();
  let spent = 0;

  const defer = (item: RankedProject, reason: string) => {
    decided.add(item.project.project_id);
    deferred.push({
      project: item,
      amountUsd: item.project.cost.total_usd,
      reason,
    });
  };

  const tryFund = (item: RankedProject, priority: boolean) => {
    if (decided.has(item.project.project_id)) return;
    if (item.funding === "defer") {
      defer(
        item,
        item.overrideReason ? `Reviewer deferred: ${item.overrideReason}` : "Reviewer deferred.",
      );
      return;
    }
    const cost = item.project.cost.total_usd;
    if (spent + cost <= budget + 0.5) {
      spent += cost;
      decided.add(item.project.project_id);
      funded.push({ project: item, amountUsd: cost, cumulativeUsd: spent, priority });
      return;
    }
    const remaining = Math.max(0, budget - spent);
    defer(
      item,
      priority
        ? `Flagged to fund, but ${formatUSD(cost)} does not fit in the remaining ${formatUSD(remaining)}.`
        : `Does not fit in the remaining ${formatUSD(remaining)}.`,
    );
  };

  for (const item of ranked) {
    if (item.funding === "fund") tryFund(item, true);
  }
  for (const item of ranked) tryFund(item, false);

  funded.sort((a, b) => a.project.liveRank - b.project.liveRank);
  let running = 0;
  for (const row of funded) {
    running += row.amountUsd;
    row.cumulativeUsd = running;
  }
  deferred.sort((a, b) => a.project.liveRank - b.project.liveRank);

  const maxFunded = funded.reduce((max, row) => Math.max(max, row.project.liveRank), 0);
  const hasHoles = deferred.some((row) => row.project.liveRank < maxFunded);

  return {
    budget,
    funded,
    deferred,
    fundedUsd: running,
    deferredUsd: deferred.reduce((sum, row) => sum + row.amountUsd, 0),
    unallocatedUsd: budget - running,
    cutLineRank: maxFunded,
    hasHoles,
  };
}
