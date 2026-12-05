import type { AllocationResult } from "../lib/allocation";
import { formatCompactUSD, formatUSD } from "../lib/format";
import { cssTier } from "../lib/labels";

const FILL: Record<string, string> = {
  critical: "#8f2d2d",
  high: "#c2612e",
  medium: "#9a8440",
  low: "#2d6a4f",
  other: "#5e6872",
};

export function BudgetBar({ allocation }: { allocation: AllocationResult }) {
  const budget = allocation.budget || 1;
  const cutPct = Math.min(100, (allocation.fundedUsd / budget) * 100);
  return (
    <div className="budget-block">
      <div className="budget-frame">
      <div
        className="budget-track"
        role="img"
        aria-label={`${formatUSD(allocation.fundedUsd)} funded of ${formatUSD(budget)}. ${formatUSD(allocation.unallocatedUsd)} unallocated.`}
      >
        {allocation.funded.map((row) => {
          const width = (row.amountUsd / budget) * 100;
          const tier = cssTier(row.project.liveTier);
          return (
            <div
              key={row.project.project.project_id}
              className="budget-seg"
              style={{ width: `${width}%`, background: FILL[tier] }}
              title={`${row.project.project.project_name} · rank ${row.project.liveRank} · ${formatUSD(row.amountUsd)}`}
            >
              {width >= 7 ? <span>#{row.project.liveRank}</span> : null}
            </div>
          );
        })}
        {allocation.unallocatedUsd > 0.5 ? (
          <div className="budget-remain" style={{ width: `${(allocation.unallocatedUsd / budget) * 100}%` }}>
            {(allocation.unallocatedUsd / budget) * 100 >= 8 ? <span>Unallocated</span> : null}
          </div>
        ) : null}
      </div>
        <div className={`cut-marker ${cutPct > 88 ? "is-left" : ""}`} style={{ left: `${cutPct}%` }}>
          <span>Cut line</span>
        </div>
      </div>
      <ol className="budget-legend">
        {allocation.funded.map((row) => (
          <li key={row.project.project.project_id}>
            <i style={{ background: FILL[cssTier(row.project.liveTier)] }} />
            <span className="num">#{row.project.liveRank}</span>
            <span>{row.project.project.project_name}</span>
            <span className="num">{formatCompactUSD(row.amountUsd)}</span>
          </li>
        ))}
        <li>
          <i className="swatch-remain" />
          <span>Unallocated</span>
          <span className="num">{formatCompactUSD(allocation.unallocatedUsd)}</span>
        </li>
      </ol>
    </div>
  );
}
