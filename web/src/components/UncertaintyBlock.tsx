import { useCatalog } from "../context/DataContext";
import { formatUSD } from "../lib/format";
import type { CostRange, Project } from "../types";

export function UncertaintyBlock({ project }: { project: Project }) {
  const catalog = useCatalog();
  const cost = catalog.costModel?.projects.find((item) => item.project_id === project.project_id);
  const range = cost?.range ?? null;
  const delayRange = cost?.delay_range ?? null;
  const stability = project.rank_stability;
  const robust = catalog.publishedAllocation?.robust_funded.find((item) => item.project_id === project.project_id);
  const swing = catalog.publishedAllocation?.swing_projects.find((item) => item.project_id === project.project_id);
  if (!range && !delayRange && !stability && !robust && !swing) return null;
  return (
    <section className="card" data-testid="uncertainty">
      <h2>Uncertainty</h2>
      {range ? <PercentileBar title="Net cost to the city" range={range} /> : null}
      {delayRange ? <PercentileBar title="Cost of waiting 3 years" range={delayRange} /> : null}
      {stability ? (
        <p>
          Rank across the stability draws: median {stability.median.toFixed(0)}, whisker {stability.p10.toFixed(0)} to {stability.p90.toFixed(0)}.
          {stability.pct_funded != null ? ` Funded in ${stability.pct_funded.toFixed(0)}% of draws.` : ""}{" "}
          <span className={`badge ${stability.label === "robust" ? "prov-published" : "sim-data"}`}>{stability.label}</span>
        </p>
      ) : null}
      {robust ? <p><span className="badge prov-published">Robust</span> Stays funded in the published stability list{robust.pct_funded != null ? ` (${robust.pct_funded.toFixed(0)}% of draws)` : ""}.</p> : null}
      {swing ? <p><span className="badge sim-data">Swing</span> Moves around the cut in the published stability list{swing.pct_funded != null ? ` (funded in ${swing.pct_funded.toFixed(0)}% of draws)` : ""}.</p> : null}
    </section>
  );
}

function PercentileBar({ title, range }: { title: string; range: CostRange }) {
  const span = Math.max(range.p90 - range.p10, 1);
  return (
    <div className="range">
      <p>{title}</p>
      <div className="range-track" role="img" aria-label={`${title}. P10 ${formatUSD(range.p10)}, P50 ${formatUSD(range.p50)}, P90 ${formatUSD(range.p90)}`}>
        <span className="range-band" style={{ left: "0%", width: "100%" }} />
        <span className="range-mark" style={{ left: `${((range.p50 - range.p10) / span) * 100}%` }} />
      </div>
      <div className="range-labels">
        <span>P10 {formatUSD(range.p10)}</span>
        <span>P50 {formatUSD(range.p50)}</span>
        <span>P90 {formatUSD(range.p90)}</span>
      </div>
    </div>
  );
}
