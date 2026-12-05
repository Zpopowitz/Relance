import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { DelayLegend, DelayStack } from "../components/DelayStack";
import { useCatalog } from "../context/DataContext";
import { formatCompactUSD, formatDateTime, formatUSD } from "../lib/format";
import { typeLabel } from "../lib/labels";
import type { CostModelProject } from "../types";

type SortMode = "delay" | "ratio";

export function CostPage() {
  const catalog = useCatalog();
  const model = catalog.costModel;
  const [sortMode, setSortMode] = useState<SortMode>("delay");
  const [openId, setOpenId] = useState<string | null>(null);
  const known = useMemo(() => new Set(catalog.projects.map((project) => project.project_id)), [catalog.projects]);

  const rows = useMemo(() => {
    if (!model) return [];
    const copy = [...model.projects];
    if (sortMode === "ratio") {
      copy.sort((a, b) => ratio(b) - ratio(a) || a.delay_3yr_rank - b.delay_3yr_rank);
    } else {
      copy.sort((a, b) => a.delay_3yr_rank - b.delay_3yr_rank || b.delay_3yr_usd - a.delay_3yr_usd);
    }
    return copy;
  }, [model, sortMode]);

  if (!model) {
    return (
      <div data-testid="page-cost">
        <h1>Cost of waiting</h1>
        <p className="lede">
          This page reads <code>output/cost_model.json</code>. That file is not in the data folder yet, so there is
          nothing to show. The risk ranking does not depend on it.
        </p>
      </div>
    );
  }

  const totals = model.totals;
  return (
    <div data-testid="page-cost">
      <header className="page-head">
        <div>
          <p className="eyebrow">Real FY27 capital-plan lines</p>
          <h1>Cost of waiting</h1>
          <p className="lede">
            Gross cost is the capital-plan budget escalated to the construction midpoint. Net to the city subtracts the
            expected MSBA reimbursement. The {formatUSD(catalog.budgetTotal)} ranking still uses the risk scores
            {catalog.source === "fixture" ? " on the sample portfolio" : ""}. This table does not re-cut that budget.
            {model.generated_at ? ` Generated ${formatDateTime(model.generated_at)}.` : ""}
          </p>
        </div>
      </header>

      <section className="kpi-grid" aria-label="Cost model totals">
        <article className="kpi">
          <p>Projects</p>
          <strong className="num">{totals.project_count}</strong>
          <span>Unduplicated project numbers</span>
        </article>
        <article className="kpi">
          <p>Capital plan</p>
          <strong className="num">{formatCompactUSD(totals.capital_plan_usd)}</strong>
          <span>Published lines, not double-counted</span>
        </article>
        <article className="kpi">
          <p>Gross at midpoint</p>
          <strong className="num">{formatCompactUSD(totals.escalated_usd)}</strong>
        </article>
        <article className="kpi">
          <p>Net to the city</p>
          <strong className="num">{formatCompactUSD(totals.net_city_cost_usd)}</strong>
          <span>After {formatCompactUSD(totals.msba_reimbursement_usd)} MSBA</span>
        </article>
        <article className="kpi">
          <p>Wait 3 years</p>
          <strong className="num">{formatCompactUSD(totals.delay_3yr_once_usd)}</strong>
          <span>Each building’s operating cost once</span>
        </article>
      </section>

      {model.problems.length ? (
        <details className="card" open>
          <summary>Read this first · {model.problems.length} data notes</summary>
          <ul className="problem-list">
            {model.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </details>
      ) : null}

      <section className="card">
        <div className="section-title">
          <h2>{sortMode === "delay" ? "Highest 3-year cost first" : "Highest 3-year cost relative to the plan line"}</h2>
          <div className="button-row">
            <button type="button" className={sortMode === "delay" ? "primary" : ""} onClick={() => setSortMode("delay")}>
              By dollars
            </button>
            <button type="button" className={sortMode === "ratio" ? "primary" : ""} onClick={() => setSortMode("ratio")}>
              By share of the plan line
            </button>
          </div>
        </div>
        <DelayLegend />
        <p className="muted">
          Hatched slices are simulated. Work-order costs use synthetic tickets. The straight 3-year sum is{" "}
          {formatUSD(totals.delay_3yr_usd)}; a building on two projects is counted twice in that sum, which is why the
          headline uses {formatUSD(totals.delay_3yr_once_usd)}.
        </p>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Project</th>
                <th scope="col" className="num">Capital plan</th>
                <th scope="col" className="num">Gross</th>
                <th scope="col" className="num">Net to city</th>
                <th scope="col">3-year cost</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((project, index) => {
                const open = openId === project.project_id;
                return (
                  <CostRow
                    key={project.project_id}
                    project={project}
                    displayRank={sortMode === "delay" ? project.delay_3yr_rank : index + 1}
                    open={open}
                    linked={known.has(project.project_id)}
                    onToggle={() => setOpenId(open ? null : project.project_id)}
                  />
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function ratio(project: CostModelProject): number {
  if (project.capital_plan_usd <= 0) return 0;
  return project.delay_3yr_usd / project.capital_plan_usd;
}

function CostRow({
  project,
  displayRank,
  open,
  linked,
  onToggle,
}: {
  project: CostModelProject;
  displayRank: number;
  open: boolean;
  linked: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr>
        <td className="num">{displayRank || "—"}</td>
        <td>
          <button type="button" className="sort-button" onClick={onToggle} aria-expanded={open}>
            {project.project_name}
          </button>
          <span className="id-line">
            <code>{project.project_id}</code>
            {project.school_name ? ` · ${project.school_name}` : ""}
            {project.msba_in_pipeline ? " · MSBA pipeline" : project.msba_eligible ? " · MSBA eligible" : ""}
          </span>
        </td>
        <td className="num">{formatUSD(project.capital_plan_usd)}</td>
        <td className="num">{formatUSD(project.escalated_usd)}</td>
        <td className="num">{formatUSD(project.net_city_cost_usd)}</td>
        <td>
          <div className="delay-cell">
            <span className="num">{formatCompactUSD(project.delay_3yr_usd)}</span>
            <DelayStack slices={project.horizons["3yr"]} />
          </div>
        </td>
      </tr>
      {open ? (
        <tr className="is-selected">
          <td colSpan={6}>
            <div className="horizon-grid">
              {(["1yr", "3yr", "5yr"] as const).map((horizon) => (
                <div key={horizon}>
                  <p>
                    Wait {horizon.replace("yr", " year")}
                    {horizon === "1yr" ? "" : "s"} · <strong className="num">{formatUSD(project[`delay_${horizon}_usd`])}</strong>
                  </p>
                  <DelayStack slices={project.horizons[horizon]} />
                </div>
              ))}
            </div>
            <p className="muted">
              {typeLabel(project.project_type)}
              {project.neighborhood ? ` · ${project.neighborhood}` : ""}
              {project.building_id ? ` · ${project.building_id}` : ""}
              {project.msba_eligible
                ? ` · MSBA about ${(project.msba_reimbursement_rate * 100).toFixed(1)}%`
                : " · Not an MSBA reimbursement project"}
            </p>
            {project.horizons["3yr"].some((slice) => slice.is_simulated) ? (
              <p className="callout">
                Repair work orders on this row are simulated. The tickets are synthetic. Escalation, energy, and BERDO
                use published sources.
              </p>
            ) : null}
            {project.notes.length ? (
              <ul>
                {project.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            ) : null}
            {linked ? (
              <p>
                <Link to={`/projects/${encodeURIComponent(project.project_id)}`}>Open the risk brief</Link>
              </p>
            ) : (
              <p className="muted">No risk brief is published for this project yet.</p>
            )}
          </td>
        </tr>
      ) : null}
    </>
  );
}
