import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { FactorBreakdown } from "../components/FactorBreakdown";
import { MarkdownView } from "../components/MarkdownView";
import { DecisionPill, SimulatedBadge, TierPill } from "../components/Pills";
import { ContextBadges } from "../components/ContextBadges";
import { DelayLegend, DelayStack } from "../components/DelayStack";
import { AssistantActions } from "../components/AssistantActions";
import { DrawingsTab } from "../components/DrawingsTab";
import { SheetViewer } from "../components/SheetViewer";
import { UncertaintyBlock } from "../components/UncertaintyBlock";

const MassingPanel = lazy(() =>
  import("../components/MassingPanel").then((mod) => ({ default: mod.MassingPanel })),
);
import { formatNumber, formatUSD, humanizeKey } from "../lib/format";
import { typeLabel } from "../lib/labels";
import { tierFromScore } from "../lib/scoring";
import { normalizeProgram } from "../lib/normalize";
import { outputUrl } from "../lib/paths";
import { provenanceOf } from "../lib/provenance";
import type { ArchProject, BuildingProgram } from "../types";

export function ProjectPage() {
  const { projectId = "" } = useParams();
  const id = decodeURIComponent(projectId);
  const catalog = useCatalog();
  const { ranked, allocation, weights } = useReview();
  const row = ranked.find((item) => item.project.project_id === id);
  const decision =
    allocation.funded.some((item) => item.project.project.project_id === id)
      ? "funded"
      : "deferred";
  const deferReason = allocation.deferred.find((item) => item.project.project.project_id === id)?.reason;
  const architecture = catalog.architectureById.get(id) ?? null;
  const indexInRank = ranked.findIndex((item) => item.project.project_id === id);
  const previous = indexInRank > 0 ? ranked[indexInRank - 1] : null;
  const next = indexInRank >= 0 && indexInRank < ranked.length - 1 ? ranked[indexInRank + 1] : null;

  const briefPath = row?.project.brief_path ?? "";
  const currentId = row?.project.project_id ?? "";
  const [brief, setBrief] = useState<string | null>(null);
  const [briefState, setBriefState] = useState<"loading" | "ready" | "missing">("loading");
  const [program, setProgram] = useState<BuildingProgram | null>(null);
  const [programState, setProgramState] = useState<"loading" | "ready" | "missing" | "idle">("idle");

  useEffect(() => {
    if (!currentId) return;
    const url = outputUrl(briefPath);
    if (!url) {
      setBriefState("missing");
      setBrief(null);
      return;
    }
    let cancel = false;
    setBriefState("loading");
    fetch(url, { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        const text = await response.text();
        if (!cancel) {
          setBrief(text);
          setBriefState("ready");
        }
      })
      .catch(() => {
        if (!cancel) {
          setBrief(null);
          setBriefState("missing");
        }
      });
    return () => {
      cancel = true;
    };
  }, [briefPath, currentId]);

  useEffect(() => {
    if (!architecture?.program_path) {
      setProgram(null);
      setProgramState(architecture ? "missing" : "idle");
      return;
    }
    const url = outputUrl(architecture.program_path);
    if (!url) {
      setProgramState("missing");
      return;
    }
    let cancel = false;
    setProgramState("loading");
    fetch(url, { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        const json = (await response.json()) as unknown;
        if (!cancel) {
          setProgram(normalizeProgram(json));
          setProgramState("ready");
        }
      })
      .catch(() => {
        if (!cancel) {
          setProgram(null);
          setProgramState("missing");
        }
      });
    return () => {
      cancel = true;
    };
  }, [architecture]);

  if (!row) {
    return (
      <div data-testid="page-project">
        <h1>Project not found</h1>
        <p>
          No project is filed under <code>{id}</code>.
        </p>
        <Link to="/">Back to the portfolio</Link>
      </div>
    );
  }

  const project = row.project;
  const low = project.cost.estimate_low_usd;
  const high = project.cost.estimate_high_usd;
  const showRange = high > low;

  return (
    <div data-testid="page-project">
      <p className="crumb">
        <Link to="/">Portfolio</Link>
        <span aria-hidden="true"> / </span>
        <span>{project.project_name}</span>
      </p>
      <header className="page-head project-head">
        <div>
          <p className="eyebrow">{typeLabel(project.project_type)}</p>
          <h1>{project.project_name}</h1>
          <p className="lede">
            {project.school_name}
            {project.neighborhood ? ` · ${project.neighborhood}` : ""}
            {project.building_id ? ` · ${project.building_id}` : ""}
            {" · "}
            <code>{project.project_id}</code>
          </p>
          <dl className="summary-strip">
            <div>
              <dt>Rank</dt>
              <dd className="num">
                {row.liveRank}
                <span>of {ranked.length}</span>
                {row.project.risk.rank !== row.liveRank ? <span>Published {row.project.risk.rank}</span> : null}
              </dd>
            </div>
            <div>
              <dt>Score</dt>
              <dd className="num">{row.adoptedScore.toFixed(1)}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <DecisionPill decision={decision} />
              </dd>
            </div>
            <div>
              <dt>Cost</dt>
              <dd className="num">{formatUSD(project.cost.total_usd)}</dd>
            </div>
          </dl>
          <div className="head-pills">
            <TierPill tier={row.liveTier} />
            {row.scoreOverridden ? <span className="pill">Score override</span> : null}
            {row.funding !== "auto" ? <span className="pill">Funding override: {row.funding}</span> : null}
          </div>
        </div>
        <div className="head-links">
          {previous ? (
            <Link to={`/projects/${encodeURIComponent(previous.project.project_id)}`}>
              Higher risk · {previous.project.project_name}
            </Link>
          ) : (
            <span />
          )}
          {next ? (
            <Link to={`/projects/${encodeURIComponent(next.project.project_id)}`}>
              Lower risk · {next.project.project_name}
            </Link>
          ) : null}
          <Link to={`/weights?project=${encodeURIComponent(project.project_id)}#override-form`}>Adjust this project</Link>
        </div>
      </header>

      {decision === "deferred" && deferReason ? <p className="callout">{deferReason}</p> : null}

      <nav className="jump-nav" aria-label="On this page">
        <a href="#blueprints">Blueprints</a>
        <a href="#scoring">Score, risk, and cost</a>
        <a href="#program">Building program</a>
      </nav>

      <section id="blueprints" className="page-section" data-testid="section-blueprints">
        <h2>Blueprints</h2>
        <p className="muted">2D plans, enrollment variants, and any 3D walkthrough or model.</p>
        {architecture && architecture.sheets.length ? (
          <section className="card">
            <h3>Base concept plan set</h3>
            <SheetViewer sheets={architecture.sheets} pdfPath={architecture.planset_pdf_path} />
          </section>
        ) : null}
        <DrawingsTab projectId={project.project_id} />
        {architecture && (architecture.model_glb || architecture.render || architecture.walkthrough) ? (
          <Suspense fallback={null}>
            <MassingPanel project={architecture} />
          </Suspense>
        ) : null}
      </section>

      <section id="scoring" className="page-section" data-testid="section-scoring">
        <h2>Score, risk, and cost</h2>
        <AssistantActions projectId={project.project_id} />
        <UncertaintyBlock project={project} />
        <section className="card">
          <h2>Building context</h2>
          <ContextBadges buildingId={project.building_id} enrichment={catalog.enrichment} detail />
          {!catalog.enrichment ? <p className="muted">Building enrichment has not been published.</p> : null}
        </section>

      <div className="split">
        <section className="card">
          <h2>Cost</h2>
          <p className="figure num">{formatUSD(project.cost.total_usd)}</p>
          <p className="muted">Sample or pipeline total used for ranking and the budget bar.</p>
          {showRange ? <RangeBar low={low} high={high} total={project.cost.total_usd} /> : null}
          <dl className="stat-list">
            <div>
              <dt>Capital plan line</dt>
              <dd className="num">{formatUSD(project.cost.capital_plan_usd)}</dd>
            </div>
            {showRange ? (
              <div>
                <dt>Range</dt>
                <dd className="num">
                  {formatUSD(low)} – {formatUSD(high)}
                </dd>
              </div>
            ) : null}
          </dl>
          {project.cost.basis ? <p className="basis">{project.cost.basis}</p> : <p className="muted">No cost basis was published.</p>}
          {project.cost.sources.length ? (
            <ul className="source-list">
              {project.cost.sources.map((source) => {
                const kind = provenanceOf(source);
                return (
                  <li key={source}>
                    <code>{source}</code>
                    <span className={`badge prov-${kind.id}`}>{kind.label}</span>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </section>

        <section className="card">
          <div className="section-title">
            <h2>Risk score</h2>
            <Link to="/weights">Change weights</Link>
          </div>
          {row.scoreOverridden ? (
            <p className="callout">
              Adopted score {row.adoptedScore.toFixed(1)}. The model score at the current weights is {row.modelScore.toFixed(1)}.
              {row.overrideReason ? ` Reason: ${row.overrideReason}` : ""}
            </p>
          ) : null}
          <FactorBreakdown
            project={project}
            weights={weights}
            score={row.modelScore}
            tier={row.scoreOverridden ? tierFromScore(row.modelScore) : row.liveTier}
          />
        </section>
      </div>

      <CostModelDetail projectId={project.project_id} sample={catalog.source === "fixture"} />

      {project.data_flags.length ? (
        <ul className="flag-row" aria-label="Data flags">
          {project.data_flags.map((flag) => (
            <li key={flag}>{humanizeKey(flag)}</li>
          ))}
        </ul>
      ) : null}

      <section className="card brief-card">
        <div className="section-title">
          <h2>One-page brief</h2>
          <button type="button" className="text-button" onClick={() => window.print()}>
            Print
          </button>
        </div>
        {briefState === "loading" ? <p className="muted">Loading the brief…</p> : null}
        {briefState === "missing" ? (
          <p className="muted">
            No brief was found{project.brief_path ? ` at ${project.brief_path}` : ""}. The cost basis and factor notes above are
            the trace that is on file.
          </p>
        ) : null}
        {briefState === "ready" && brief ? <MarkdownView markdown={brief} className="brief" /> : null}
      </section>
      </section>

      <section id="program" className="page-section" data-testid="section-program">
        <ArchitectureSection
          needsProgram={project.needs_building_program}
          architecture={architecture}
          program={program}
          programState={programState}
        />
      </section>
    </div>
  );
}

function CostModelDetail({ projectId, sample }: { projectId: string; sample: boolean }) {
  const catalog = useCatalog();
  const project = catalog.costModel?.projects.find((item) => item.project_id === projectId);
  if (!project) return null;
  return (
    <section className="card">
      <h2>City cost from the cost model</h2>
      <p className="muted">
        {sample
          ? "These are the real capital-plan figures for this project number. The total in the card above is the sample figure used only for the labeled ranking."
          : "Escalated gross cost and the expected MSBA share. The ranking still uses the project total from the analysis file."}
      </p>
      <dl className="stat-list stat-inline">
        <div>
          <dt>Capital plan</dt>
          <dd className="num">{formatUSD(project.capital_plan_usd)}</dd>
        </div>
        <div>
          <dt>Gross at midpoint</dt>
          <dd className="num">{formatUSD(project.escalated_usd)}</dd>
        </div>
        <div>
          <dt>MSBA share</dt>
          <dd className="num">
            {project.msba_eligible ? formatUSD(project.msba_reimbursement_usd) : "None"}
          </dd>
        </div>
        <div>
          <dt>Net to the city</dt>
          <dd className="num">{formatUSD(project.net_city_cost_usd)}</dd>
        </div>
      </dl>
      <DelayLegend />
      <div className="horizon-grid">
        {(["1yr", "3yr", "5yr"] as const).map((horizon) => (
          <div key={horizon}>
            <p>
              Wait {horizon === "1yr" ? "1 year" : horizon === "3yr" ? "3 years" : "5 years"} ·{" "}
              <strong className="num">{formatUSD(project[`delay_${horizon}_usd`])}</strong>
            </p>
            <DelayStack slices={project.horizons[horizon]} />
          </div>
        ))}
      </div>
      {project.horizons["3yr"].some((slice) => slice.is_simulated) ? (
        <p className="callout">
          Repair work orders are simulated. The tickets are synthetic. Escalation, energy, and BERDO use published
          sources.
        </p>
      ) : null}
      <p>
        <Link to="/cost">All projects in the cost model</Link>
      </p>
    </section>
  );
}

function RangeBar({ low, high, total }: { low: number; high: number; total: number }) {
  const min = Math.min(low, total);
  const max = Math.max(high, total);
  const span = max - min || 1;
  const start = ((low - min) / span) * 100;
  const width = ((Math.max(high, low) - Math.min(high, low)) / span) * 100;
  const mark = ((total - min) / span) * 100;
  return (
    <div className="range" role="img" aria-label={`Total ${formatUSD(total)} inside a range from ${formatUSD(low)} to ${formatUSD(high)}`}>
      <div className="range-track">
        <span className="range-band" style={{ left: `${start}%`, width: `${width}%` }} />
        <span className="range-mark" style={{ left: `${mark}%` }} />
      </div>
      <div className="range-labels">
        <span>{formatUSD(low)}</span>
        <span>Total {formatUSD(total)}</span>
        <span>{formatUSD(high)}</span>
      </div>
    </div>
  );
}

function ArchitectureSection({
  needsProgram,
  architecture,
  program,
  programState,
}: {
  needsProgram: boolean;
  architecture: ArchProject | null;
  program: BuildingProgram | null;
  programState: "loading" | "ready" | "missing" | "idle";
}) {
  if (!architecture && !needsProgram) {
    return (
      <section className="card">
        <h2>Building program</h2>
        <p className="muted">This project is not flagged for a new or substantially renovated building, so there is no plan set.</p>
      </section>
    );
  }
  if (!architecture) {
    return (
      <section className="card">
        <h2>Building program</h2>
        <p className="callout">
          This project is flagged for a building program. The architecture package has not been published yet.
        </p>
      </section>
    );
  }

  const enrollment = program?.design_enrollment ?? architecture.design_enrollment;
  const grades = program?.grades || architecture.grades;
  const gross = program?.gross_sf ?? architecture.gross_sf;
  const assumptions = program?.assumptions.length ? program.assumptions : architecture.assumptions;
  const sources = program?.sources.length ? program.sources : architecture.sources;

  return (
    <section className="card" data-testid="architecture-section">
      <h2>Building program</h2>
      <dl className="stat-list stat-inline">
        <div>
          <dt>Design enrollment</dt>
          <dd className="num">
            {enrollment == null ? "—" : formatNumber(enrollment)}{" "}
            {program?.enrollment_is_simulated ? <SimulatedBadge /> : null}
          </dd>
        </div>
        <div>
          <dt>Grades</dt>
          <dd>{grades || "—"}</dd>
        </div>
        <div>
          <dt>Gross area</dt>
          <dd className="num">{gross == null ? "—" : `${formatNumber(gross)} sf`}</dd>
        </div>
        {program?.grossing_factor != null ? (
          <div>
            <dt>Grossing factor</dt>
            <dd className="num">{program.grossing_factor.toFixed(2)}</dd>
          </div>
        ) : null}
        {program?.total_nsf != null ? (
          <div>
            <dt>Total NSF</dt>
            <dd className="num">{formatNumber(program.total_nsf)}</dd>
          </div>
        ) : null}
      </dl>
      {program?.standard ? <p>{program.standard}</p> : null}
      {programState === "loading" ? <p className="muted">Loading the space program…</p> : null}
      {programState === "missing" ? <p className="muted">The program file has not been published yet.</p> : null}
      {assumptions.length ? (
        <>
          <h3>Assumptions</h3>
          <ul>
            {assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </>
      ) : null}
      {sources.length ? (
        <ul className="source-list">
          {sources.map((source) => {
            const kind = provenanceOf(source, /SIMULATED_/i.test(source));
            return (
              <li key={source}>
                <code>{source}</code>
                <span className={`badge prov-${kind.id}`}>{kind.label}</span>
              </li>
            );
          })}
        </ul>
      ) : null}
      {program && program.spaces.length ? (
        <details className="fold">
          <summary>Room list and areas ({formatNumber(program.spaces.length)} spaces)</summary>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="sr-only">Building program spaces</caption>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Space</th>
                  <th scope="col" className="num">Count</th>
                  <th scope="col" className="num">NSF each</th>
                  <th scope="col" className="num">NSF total</th>
                  <th scope="col">Notes</th>
                </tr>
              </thead>
              <tbody>
                {program.spaces.map((space, index) => (
                  <tr key={`${space.name}-${index}`}>
                    <td>{space.category}</td>
                    <td>{space.name}</td>
                    <td className="num">{formatNumber(space.count)}</td>
                    <td className="num">{formatNumber(space.nsf_each)}</td>
                    <td className="num">{formatNumber(space.nsf_total)}</td>
                    <td>{space.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </section>
  );
}
