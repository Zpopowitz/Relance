import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { ContextBadges } from "../components/ContextBadges";
import { DecisionPill, TierPill } from "../components/Pills";
import { ScoreBar } from "../components/ScoreBar";
import { formatCompactUSD, formatDateTime, formatUSD } from "../lib/format";
import { TIER_RANK, typeLabel } from "../lib/labels";

type SortKey = "rank" | "name" | "school" | "type" | "cost" | "score" | "tier" | "decision";

export function PortfolioPage() {
  const catalog = useCatalog();
  const { ranked, allocation } = useReview();
  const [typeFilter, setTypeFilter] = useState("all");
  const [tierFilter, setTierFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const decisions = useMemo(() => {
    const map = new Map<string, "funded" | "deferred">();
    for (const row of allocation.funded) map.set(row.project.project.project_id, "funded");
    for (const row of allocation.deferred) map.set(row.project.project.project_id, "deferred");
    return map;
  }, [allocation]);

  const types = useMemo(() => {
    const values = new Set(ranked.map((row) => row.project.project_type));
    return [...values].sort();
  }, [ranked]);

  const tiers = useMemo(() => {
    const values = new Set(ranked.map((row) => row.liveTier));
    return [...values].sort((a, b) => (TIER_RANK[a] ?? 9) - (TIER_RANK[b] ?? 9));
  }, [ranked]);

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = ranked.filter((row) => {
      if (typeFilter !== "all" && row.project.project_type !== typeFilter) return false;
      if (tierFilter !== "all" && row.liveTier !== tierFilter) return false;
      if (!needle) return true;
      const hay = [row.project.project_name, row.project.school_name, row.project.project_id, row.project.neighborhood ?? ""]
        .join(" ")
        .toLowerCase();
      return hay.includes(needle);
    });
    const direction = sortDir === "asc" ? 1 : -1;
    filtered.sort((a, b) => {
      const decisionA = decisions.get(a.project.project_id) === "funded" ? 0 : 1;
      const decisionB = decisions.get(b.project.project_id) === "funded" ? 0 : 1;
      let delta = 0;
      if (sortKey === "rank") delta = a.liveRank - b.liveRank;
      else if (sortKey === "name") delta = a.project.project_name.localeCompare(b.project.project_name);
      else if (sortKey === "school") delta = a.project.school_name.localeCompare(b.project.school_name);
      else if (sortKey === "type") delta = a.project.project_type.localeCompare(b.project.project_type);
      else if (sortKey === "cost") delta = a.project.cost.total_usd - b.project.cost.total_usd;
      else if (sortKey === "score") delta = a.adoptedScore - b.adoptedScore;
      else if (sortKey === "tier") delta = (TIER_RANK[a.liveTier] ?? 9) - (TIER_RANK[b.liveTier] ?? 9);
      else delta = decisionA - decisionB;
      if (delta === 0) delta = a.liveRank - b.liveRank;
      return delta * direction;
    });
    return filtered;
  }, [decisions, query, ranked, sortDir, sortKey, tierFilter, typeFilter]);

  const totalCost = catalog.projects.reduce((sum, project) => sum + project.cost.total_usd, 0);

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortDir((dir) => (dir === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir(key === "name" || key === "school" || key === "type" ? "asc" : key === "rank" ? "asc" : "desc");
    }
  }

  return (
    <div data-testid="page-portfolio">
      <header className="page-head">
        <div>
          <h1>Portfolio</h1>
          <p className="lede">
            Projects ranked by risk, highest first. Funded and deferred follow the $
            {(catalog.budgetTotal / 1_000_000).toFixed(0)} million budget, the weights on this screen, and any reviewer
            overrides.
            {catalog.generatedAt ? ` Data generated ${formatDateTime(catalog.generatedAt)}.` : ""}
          </p>
        </div>
      </header>

      <section className="kpi-grid" aria-label="Portfolio totals">
        <article className="kpi">
          <p>Projects</p>
          <strong className="num">{catalog.projects.length}</strong>
        </article>
        <article className="kpi">
          <p>Sum of project costs</p>
          <strong className="num">{formatCompactUSD(totalCost)}</strong>
          <span>{formatUSD(totalCost)}</span>
        </article>
        <article className="kpi">
          <p>Capital budget</p>
          <strong className="num">{formatCompactUSD(catalog.budgetTotal)}</strong>
          <span>{formatCompactUSD(allocation.unallocatedUsd)} still unallocated</span>
        </article>
        <article className="kpi">
          <p>Funded</p>
          <strong className="num">{allocation.funded.length}</strong>
          <span>{formatUSD(allocation.fundedUsd)}</span>
        </article>
        <article className="kpi">
          <p>Deferred</p>
          <strong className="num">{allocation.deferred.length}</strong>
          <span>{formatUSD(allocation.deferredUsd)}</span>
        </article>
      </section>

      {catalog.costModel ? (
        <p className="callout">
          Real cost model: {catalog.costModel.totals.project_count} FY27 projects,{" "}
          {formatCompactUSD(catalog.costModel.totals.capital_plan_usd)} unduplicated capital plan,{" "}
          {formatCompactUSD(catalog.costModel.totals.net_city_cost_usd)} net to the city after MSBA.{" "}
          <Link to="/cost">Open cost of waiting</Link>.
          {catalog.source === "fixture" ? " The ranking on this page is still the labeled sample." : ""}
        </p>
      ) : null}

      <div className="filters">
        <label>
          Type
          <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
            <option value="all">All types</option>
            {types.map((type) => (
              <option key={type} value={type}>
                {typeLabel(type)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tier
          <select value={tierFilter} onChange={(event) => setTierFilter(event.target.value)}>
            <option value="all">All tiers</option>
            {tiers.map((tier) => (
              <option key={tier} value={tier}>
                {tier.charAt(0).toUpperCase() + tier.slice(1)}
              </option>
            ))}
          </select>
        </label>
        <label className="filter-search">
          Search
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Project, school, or id"
            type="search"
          />
        </label>
        <p className="filter-count">
          Showing {rows.length} of {ranked.length}
        </p>
      </div>

      <div className="table-wrap card">
        <table className="data-table">
          <caption className="sr-only">Capital projects ranked by risk</caption>
          <thead>
            <tr>
              <SortHeader label="Rank" sortKey="rank" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="Project" sortKey="name" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="School" sortKey="school" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="Type" sortKey="type" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="Cost" sortKey="cost" active={sortKey} dir={sortDir} onSort={toggleSort} align="right" />
              <SortHeader label="Risk" sortKey="score" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="Tier" sortKey="tier" active={sortKey} dir={sortDir} onSort={toggleSort} />
              <SortHeader label="Decision" sortKey="decision" active={sortKey} dir={sortDir} onSort={toggleSort} />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const decision = decisions.get(row.project.project_id) ?? "deferred";
              const hasPlan = catalog.architectureById.has(row.project.project_id);
              return (
                <tr key={row.project.project_id}>
                  <td className="num rank-cell">
                    {row.liveRank}
                    {row.project.risk.rank !== row.liveRank ? (
                      <span className="was">was {row.project.risk.rank}</span>
                    ) : null}
                  </td>
                  <td>
                    <Link to={`/projects/${encodeURIComponent(row.project.project_id)}`}>{row.project.project_name}</Link>
                    <span className="id-line">
                      <code>{row.project.project_id}</code>
                      {hasPlan ? <span className="plan-tag">Plan set</span> : null}
                    </span>
                  </td>
                  <td>
                    {row.project.school_name}
                    {row.project.neighborhood ? <span className="id-line">{row.project.neighborhood}</span> : null}
                    <ContextBadges buildingId={row.project.building_id} enrichment={catalog.enrichment} />
                  </td>
                  <td>{typeLabel(row.project.project_type)}</td>
                  <td className="num">{formatUSD(row.project.cost.total_usd)}</td>
                  <td>
                    <ScoreBar score={row.adoptedScore} tier={row.liveTier} />
                    {row.scoreOverridden ? <span className="id-line">Override · model {row.modelScore.toFixed(1)}</span> : null}
                  </td>
                  <td>
                    <TierPill tier={row.liveTier} />
                  </td>
                  <td>
                    <DecisionPill decision={decision} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {rows.length === 0 ? <p className="empty-row">No projects match these filters.</p> : null}
      </div>
    </div>
  );
}

function SortHeader({
  label,
  sortKey,
  active,
  dir,
  onSort,
  align,
}: {
  label: string;
  sortKey: SortKey;
  active: SortKey;
  dir: "asc" | "desc";
  onSort: (key: SortKey) => void;
  align?: "right";
}) {
  const isActive = active === sortKey;
  return (
    <th scope="col" className={align === "right" ? "num" : undefined} aria-sort={isActive ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className="sort-button" onClick={() => onSort(sortKey)}>
        {label}
        <span aria-hidden="true">{isActive ? (dir === "asc" ? " ↑" : " ↓") : ""}</span>
      </button>
    </th>
  );
}
