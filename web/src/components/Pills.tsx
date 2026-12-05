import { cssTier, tierLabel } from "../lib/labels";

export function TierPill({ tier }: { tier: string }) {
  return <span className={`pill tier-${cssTier(tier)}`}>{tierLabel(tier)}</span>;
}

export function DecisionPill({ decision }: { decision: "funded" | "deferred" }) {
  return <span className={`pill decision-${decision}`}>{decision === "funded" ? "Funded" : "Deferred"}</span>;
}

export function SimulatedBadge() {
  return <span className="badge sim-data">Simulated data</span>;
}
