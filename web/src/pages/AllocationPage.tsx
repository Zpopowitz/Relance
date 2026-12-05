import { Link } from "react-router-dom";
import { BudgetBar } from "../components/BudgetBar";
import { PackageUncertainty } from "../components/PackageUncertainty";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { formatUSD } from "../lib/format";

export function AllocationPage() {
  const catalog = useCatalog();
  const { allocation, usingPublishedWeights, overrides, budgetScenarioPct, setBudgetScenario, commitBudgetScenario, scenarioBudget, ranked, applyOverride, clearOverride } = useReview();
  const overrideCount = Object.keys(overrides).length;
  const published = catalog.source === "output" ? catalog.publishedAllocation : null;
  const publishedIds = new Set(published?.funded.map((row) => row.project_id) ?? []);
  const liveIds = allocation.funded.map((row) => row.project.project.project_id);
  const matchesPublished =
    published != null &&
    liveIds.length === publishedIds.size &&
    liveIds.every((id) => publishedIds.has(id));

  return (
    <div data-testid="page-allocation">
      <header className="page-head">
        <div>
          <h1>Allocation</h1>
          <p className="lede">
            The bar is the full {formatUSD(catalog.budgetTotal)} budget. Projects are considered from highest risk to
            lowest. One that does not fit is skipped, and the next project is tested against whatever money remains.
            Reviewer overrides are applied first.
          </p>
        </div>
      </header>

      <section className="card">
        <h2>Budget scenario</h2>
        <p className="muted">
          The published envelope is {formatUSD(catalog.budgetTotal)}. This slider moves it from −20% to +20% and
          recomputes the cut with the same rule as the methodology: highest risk first, skip a project that does not
          fit, and keep testing the next one. Planning cost is what gets charged, not the escalated or net figure.
        </p>
        <label className="scenario">
          Envelope {budgetScenarioPct >= 0 ? "+" : ""}
          {budgetScenarioPct}% · {formatUSD(scenarioBudget)}
          <input
            type="range"
            min={-20}
            max={20}
            step={1}
            value={budgetScenarioPct}
            aria-valuetext={`${budgetScenarioPct}%`}
            onChange={(event) => setBudgetScenario(Number(event.target.value))}
            onPointerUp={commitBudgetScenario}
            onKeyUp={commitBudgetScenario}
          />
        </label>
        <BudgetBar allocation={allocation} />
        <PackageUncertainty />
        <div className="alloc-stats">
          <p>
            <strong className="num">{formatUSD(allocation.fundedUsd)}</strong> funded across {allocation.funded.length}{" "}
            projects
          </p>
          <p>
            <strong className="num">{formatUSD(allocation.deferredUsd)}</strong> deferred across {allocation.deferred.length}{" "}
            projects
          </p>
          <p>
            <strong className="num">{formatUSD(allocation.unallocatedUsd)}</strong> unallocated
          </p>
        </div>
        {allocation.hasHoles ? (
          <p className="callout">
            There is no single cut rank. A higher-ranked project was skipped because it did not fit, and a lower-ranked
            project was funded with what remained. The deepest funded rank is {allocation.cutLineRank}.
          </p>
        ) : (
          <p>
            Cut line after rank {allocation.cutLineRank || "—"}. Every project above that rank is funded, and nothing
            below it fit.
          </p>
        )}
        {!usingPublishedWeights || overrideCount > 0 ? (
          <p className="muted">
            This picture follows the weights and overrides in this browser.{" "}
            <Link to="/weights">Open weights and sign-off</Link> to change it. The bar updates as soon as you do.
          </p>
        ) : (
          <p className="muted">Weights are still the published set, and there are no project overrides.</p>
        )}
        {published ? (
          <p className="muted">
            {matchesPublished
              ? `The live funded set matches the published pipeline allocation (file cut line rank ${published.cut_line_rank}).`
              : `The live funded set differs from the published pipeline allocation, which cut at rank ${published.cut_line_rank}. ${published.method}`}
          </p>
        ) : null}
      </section>

      <section className="card">
        <h2>Funded, in rank order</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Project</th>
                <th scope="col" className="num">Amount</th>
                <th scope="col" className="num">Cumulative</th>
                <th scope="col" className="num">Share of budget</th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody>
              {allocation.funded.map((row) => (
                <tr key={row.project.project.project_id}>
                  <td className="num">{row.project.liveRank}</td>
                  <td>
                    <Link to={`/projects/${encodeURIComponent(row.project.project.project_id)}`}>
                      {row.project.project.project_name}
                    </Link>
                  </td>
                  <td className="num">{formatUSD(row.amountUsd)}</td>
                  <td className="num">{formatUSD(row.cumulativeUsd)}</td>
                  <td className="num">{((row.amountUsd / allocation.budget) * 100).toFixed(1)}%</td>
                  <td>{row.priority ? "Reserved by a reviewer before the rank walk" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Deferred</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Project</th>
                <th scope="col" className="num">Amount</th>
                <th scope="col">Why it is out</th>
              </tr>
            </thead>
            <tbody>
              {allocation.deferred.map((row) => (
                <tr key={row.project.project.project_id}>
                  <td className="num">{row.project.liveRank}</td>
                  <td>
                    <Link to={`/projects/${encodeURIComponent(row.project.project.project_id)}`}>
                      {row.project.project.project_name}
                    </Link>
                  </td>
                  <td className="num">{formatUSD(row.amountUsd)}</td>
                  <td>{row.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {allocation.deferred.length === 0 ? <p className="empty-row">Every project fits in the budget.</p> : null}
        </div>
      </section>

      <section className="card">
        <h2>Lock or defer</h2>
        <p className="muted">
          Lock reserves a project before the rank walk. Defer holds it out even when the dollars would fit. Both are
          written to the audit log.
        </p>
        {(catalog.publishedAllocation?.robust_funded.length || catalog.publishedAllocation?.swing_projects.length) ? (
          <p className="muted">
            Published stability: {catalog.publishedAllocation.robust_funded.length} robust funded,{" "}
            {catalog.publishedAllocation.swing_projects.length} swing projects.
          </p>
        ) : null}
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Project</th>
                <th scope="col">Decision</th>
              </tr>
            </thead>
            <tbody>
              {ranked.map((row) => {
                const choice = overrides[row.project.project_id]?.funding ?? "auto";
                return (
                  <tr key={row.project.project_id}>
                    <td className="num">{row.liveRank}</td>
                    <td>{row.project.project_name}</td>
                    <td className="button-row">
                      <button type="button" className={choice === "fund" ? "primary" : ""} onClick={() => applyOverride(row.project.project_id, { score: overrides[row.project.project_id]?.score ?? null, funding: "fund", reason: "Locked into the funded set from the budget scenario." })}>Lock</button>
                      <button type="button" className={choice === "defer" ? "primary" : ""} onClick={() => applyOverride(row.project.project_id, { score: overrides[row.project.project_id]?.score ?? null, funding: "defer", reason: "Deferred from the budget scenario screen." })}>Defer</button>
                      <button type="button" disabled={choice === "auto"} onClick={() => clearOverride(row.project.project_id)}>Auto</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
