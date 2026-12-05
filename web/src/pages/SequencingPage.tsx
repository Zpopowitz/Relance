import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, num, str } from "../lib/coerce";
import { formatCompactUSD, formatUSD } from "../lib/format";

const SCHEDULES = [
  { key: "published", label: "Published" },
  { key: "optimized", label: "Optimized" },
  { key: "risk_first", label: "Risk-first" },
  { key: "cut_10pct", label: "10% cut" },
] as const;

type ScheduleKey = (typeof SCHEDULES)[number]["key"];

const LANES: { id: string; label: string }[] = [
  { id: "in_construction", label: "In construction" },
  { id: "in_design", label: "In design" },
  { id: "district_program", label: "District program" },
  { id: "not_yet_scheduled", label: "Not yet scheduled" },
];

interface Move {
  project_id: string;
  project_name: string;
  slip_years: number;
  delay_cost_usd: number;
  slip_years_vs_optimized: number | null;
  added_delay_cost_usd: number | null;
}

interface Summary {
  total_delay_cost_usd: number;
  total_risk_exposure_usd: number;
  objective_usd: number;
  peak_year: string;
  peak_year_spend_usd: number;
  spend_by_fy: Record<string, number>;
  overflow_spend_usd: number;
  projects_slipped: Move[];
  projects_pulled_forward: Move[];
  within_cash_limits: boolean;
  versus: {
    added_delay_cost_usd: number;
    projects_that_slip_further: Move[];
    cut_note: string;
    cash_limits_by_fy: Record<string, number>;
  } | null;
}

interface Row {
  project_id: string;
  project_name: string;
  start_fy: string;
  end_fy: string;
  slip_years: number;
  delay_cost_usd: number;
  pinned: boolean;
  lane: string;
  risk_rank: number;
}

interface Sequencing {
  headline: string;
  savings: number;
  riskFirstExtra: number;
  cashLimits: Record<string, number>;
  schedules: Record<ScheduleKey, Row[]>;
  summary: Record<ScheduleKey, Summary>;
  assumptions: string[];
  dataProblems: string[];
}

export function SequencingPage() {
  const data = useOptionalJson("/data/sequencing.json", parseSequencing);
  const [schedule, setSchedule] = useState<ScheduleKey>("optimized");
  const selected = data?.schedules[schedule];
  const summary = data?.summary[schedule];
  const years = useMemo(() => (data && summary ? yearsFor(data, summary, schedule) : []), [data, summary, schedule]);
  const rows = useMemo(
    () => (selected ? [...selected].sort((a, b) => a.risk_rank - b.risk_rank || a.project_id.localeCompare(b.project_id)) : []),
    [selected],
  );

  if (data === undefined) return <p className="muted">Loading sequencing…</p>;
  if (!data || !summary) {
    return (
      <div data-testid="page-sequencing">
        <h1>Sequencing</h1>
        <p className="lede">output/sequencing.json has not been published. This page stays empty until that file is in the pipeline output.</p>
      </div>
    );
  }

  const limits = schedule === "cut_10pct" && summary.versus ? summary.versus.cash_limits_by_fy : data.cashLimits;
  const maxSpend = Math.max(1, ...years.map((year) => Math.max(summary.spend_by_fy[year] ?? 0, limits[year] ?? 0)));

  return (
    <div data-testid="page-sequencing">
      <header className="page-head">
        <h1>Sequencing</h1>
        <p className="lede" data-testid="sequencing-headline">
          The optimized order saves {formatUSD(data.savings)} in escalation and delay against the published order at the same annual cash, while risk-first costs {formatUSD(data.riskFirstExtra)} more.
        </p>
        <p>
          The saving is the cost of waiting, not lower bids. The same projects are built at the same prices. Starting earlier avoids escalation and delay. Starting later adds that cost. The bars below are escalated cash, and delay dollars are kept off those bars.
        </p>
      </header>

      {data.dataProblems.length ? (
        <section className="card" data-testid="sequencing-problems">
          <h2>Before reading the chart</h2>
          <ul className="source-list">
            {data.dataProblems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="button-row" role="group" aria-label="Schedule">
        {SCHEDULES.map((item) => (
          <button key={item.key} type="button" className={schedule === item.key ? "primary" : ""} onClick={() => setSchedule(item.key)}>
            {item.label}
          </button>
        ))}
      </div>

      <section className="kpi-grid">
        <article className="kpi">
          <p>Delay versus published</p>
          <strong className="num">{formatUSD(summary.total_delay_cost_usd)}</strong>
        </article>
        <article className="kpi">
          <p>Risk exposure</p>
          <strong className="num">{formatUSD(summary.total_risk_exposure_usd)}</strong>
        </article>
        <article className="kpi">
          <p>Peak year</p>
          <strong className="num">
            {summary.peak_year} · {formatCompactUSD(summary.peak_year_spend_usd)}
          </strong>
        </article>
        <article className="kpi">
          <p>{schedule === "cut_10pct" ? "Cash after FY31" : "Inside the annual cash"}</p>
          <strong className="num">
            {schedule === "cut_10pct" ? formatUSD(summary.overflow_spend_usd) : summary.within_cash_limits ? "Yes" : "Over a year"}
          </strong>
        </article>
      </section>

      {summary.versus ? (
        <p className="callout" data-testid="cut-note">
          {summary.versus.cut_note} The cut adds {formatUSD(summary.versus.added_delay_cost_usd)} of delay cost against the optimized order. Pinned work stays whole.
        </p>
      ) : null}

      <section className="card">
        <h2>Spend by year · {SCHEDULES.find((item) => item.key === schedule)?.label}</h2>
        <p className="muted">Escalated cash against the annual cap. The black tick is the cap. Delay cost is not stacked on these bars.</p>
        <div className="seq-chart" data-testid="spend-chart">
          {years.map((year) => {
            const spend = summary.spend_by_fy[year] ?? 0;
            const cap = limits[year] ?? 0;
            return (
              <div key={year}>
                <div className="seq-col" title={`${year} ${formatUSD(spend)}${cap ? `, cap ${formatUSD(cap)}` : ""}`}>
                  <i style={{ height: `${(spend / maxSpend) * 100}%` }} />
                  {cap ? <span className="seq-cap" style={{ bottom: `${(cap / maxSpend) * 100}%` }} /> : null}
                </div>
                <em>{year}</em>
                <small className="num">{formatCompactUSD(spend)}</small>
              </div>
            );
          })}
        </div>
      </section>

      <section className="card">
        <h2>Schedule</h2>
        <p className="muted">Sorted by risk rank. A slip of zero means the project stays on its published year. Negative delay is a project that starts earlier.</p>
        <div className="gantt-legend">
          {LANES.map((lane) => (
            <span key={lane.id}>
              <i className={`lane-${lane.id}`} />
              {lane.label}
            </span>
          ))}
        </div>
        <div className="gantt-scale">
          <span />
          <div className="gantt-years">
            {years.map((year) => (
              <em key={year}>{year}</em>
            ))}
          </div>
        </div>
        <div className="gantt" data-testid="schedule-gantt">
          {rows.map((row) => (
            <div key={row.project_id} className="gantt-row">
              <Link className="gantt-name" to={`/projects/${encodeURIComponent(row.project_id)}`} title={row.project_name}>
                {row.risk_rank}. {row.project_name}
              </Link>
              <div className="gantt-track">
                <span className={`lane-${row.lane}`} style={barStyle(row, years)} title={`${row.start_fy}–${row.end_fy}`} />
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <h2>Projects</h2>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Project</th>
                <th>Rank</th>
                <th>Years</th>
                <th>Slip vs published</th>
                <th className="num">Delay cost</th>
                <th>Pin</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.project_id}>
                  <td>
                    <Link to={`/projects/${encodeURIComponent(row.project_id)}`}>{row.project_name}</Link>
                  </td>
                  <td className="num">{row.risk_rank}</td>
                  <td>
                    {row.start_fy}–{row.end_fy}
                  </td>
                  <td>{slipText(row.slip_years)}</td>
                  <td className="num">{formatUSD(row.delay_cost_usd)}</td>
                  <td>{row.pinned ? "Pinned" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {summary.projects_pulled_forward.length || summary.projects_slipped.length ? (
        <section className="card split">
          <div>
            <h2>Pulled forward</h2>
            <MoveList rows={summary.projects_pulled_forward} />
          </div>
          <div>
            <h2>Slipped</h2>
            <MoveList rows={summary.projects_slipped} />
          </div>
        </section>
      ) : null}

      {summary.versus?.projects_that_slip_further.length ? (
        <section className="card">
          <h2>What the 10% cut pushes out</h2>
          <MoveList rows={summary.versus.projects_that_slip_further} extra />
        </section>
      ) : null}

      <section className="card">
        <h2>Published charts</h2>
        <p className="muted">These files compare the published order with the optimized order. The live chart above follows the toggle, including risk-first and the 10% cut.</p>
        <Chart src="/data/sequencing/spend_by_year.svg" alt="Published and optimized spend by year, with the cash limit and the 10 percent cut" caption="Left bar is published, right bar is optimized. The black line is the cash limit. The purple dashed line is the 10 percent cut." />
        {schedule === "published" ? (
          <Chart src="/data/sequencing/gantt_published.svg" alt="Gantt of the published schedule" caption="Published schedule." />
        ) : null}
        {schedule === "optimized" ? (
          <Chart src="/data/sequencing/gantt_optimized.svg" alt="Gantt of the optimized schedule" caption="Optimized schedule." />
        ) : null}
      </section>

      {data.assumptions.length ? (
        <details className="card">
          <summary>How this was built</summary>
          <ul>
            {data.assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

function MoveList({ rows, extra }: { rows: Move[]; extra?: boolean }) {
  if (!rows.length) return <p className="muted">None.</p>;
  return (
    <ul className="source-list">
      {rows.map((row) => (
        <li key={row.project_id}>
          <Link to={`/projects/${encodeURIComponent(row.project_id)}`}>{row.project_name}</Link>
          {" · "}
          {slipText(row.slip_years)}
          {" · "}
          {formatUSD(extra && row.added_delay_cost_usd != null ? row.added_delay_cost_usd : row.delay_cost_usd)}
          {extra && row.slip_years_vs_optimized != null ? ` · ${formatYears(row.slip_years_vs_optimized)} years past the optimized start` : ""}
        </li>
      ))}
    </ul>
  );
}

function Chart({ src, alt, caption }: { src: string; alt: string; caption: string }) {
  const [hidden, setHidden] = useState(false);
  if (hidden) return null;
  return (
    <figure className="chart-frame">
      <img src={src} alt={alt} onError={() => setHidden(true)} />
      <figcaption>{caption}</figcaption>
    </figure>
  );
}

function barStyle(row: Row, years: string[]): { left: string; width: string } {
  const start = Math.max(0, years.indexOf(row.start_fy));
  const end = years.indexOf(row.end_fy);
  const last = end >= 0 ? end : start;
  const span = Math.max(last - start + 1, 1);
  return { left: `${(start / years.length) * 100}%`, width: `${(span / years.length) * 100}%` };
}

function yearsFor(data: Sequencing, summary: Summary, schedule: ScheduleKey): string[] {
  const fromSpend = Object.keys(summary.spend_by_fy);
  const fromRows = data.schedules[schedule].flatMap((row) => [row.start_fy, row.end_fy]);
  return [...new Set([...fromSpend, ...fromRows])].filter(Boolean).sort();
}

function slipText(years: number): string {
  if (Math.abs(years) < 0.05) return "On the published year";
  const text = formatYears(Math.abs(years));
  return years < 0 ? `${text} years earlier` : `${text} years later`;
}

function formatYears(value: number): string {
  const rounded = Math.round(value * 100) / 100;
  return Number.isInteger(rounded) ? String(rounded) : String(rounded);
}

function parseSequencing(raw: unknown): Sequencing | null {
  const doc = asRecord(raw);
  const schedules = asRecord(doc?.schedules);
  const summaryDoc = asRecord(doc?.summary);
  if (!doc || !schedules || !summaryDoc) return null;
  const parsedSchedules = {} as Record<ScheduleKey, Row[]>;
  const parsedSummary = {} as Record<ScheduleKey, Summary>;
  for (const item of SCHEDULES) {
    if (!Array.isArray(schedules[item.key])) return null;
    parsedSchedules[item.key] = (schedules[item.key] as unknown[]).map(readRow).filter((row): row is Row => row !== null);
    const summary = readSummary(summaryDoc[item.key]);
    if (!summary) return null;
    parsedSummary[item.key] = summary;
  }
  const limits = readYearMap(doc.cash_limits_by_fy);
  return {
    headline: str(doc.headline),
    savings: num(doc.savings_vs_published_usd),
    riskFirstExtra: parsedSummary.risk_first.total_delay_cost_usd,
    cashLimits: limits,
    schedules: parsedSchedules,
    summary: parsedSummary,
    assumptions: Array.isArray(doc.assumptions) ? doc.assumptions.map((item) => str(item)).filter(Boolean) : [],
    dataProblems: Array.isArray(doc.data_problems) ? doc.data_problems.map((item) => str(item)).filter(Boolean) : [],
  };
}

function readRow(raw: unknown): Row | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const projectId = str(doc.project_id);
  if (!projectId) return null;
  return {
    project_id: projectId,
    project_name: str(doc.project_name) || projectId,
    start_fy: str(doc.start_fy),
    end_fy: str(doc.end_fy),
    slip_years: num(doc.slip_years),
    delay_cost_usd: num(doc.delay_cost_usd),
    pinned: doc.pinned === true,
    lane: str(doc.lane) || "not_yet_scheduled",
    risk_rank: num(doc.risk_rank),
  };
}

function readSummary(raw: unknown): Summary | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const versus = asRecord(doc.versus_optimized);
  return {
    total_delay_cost_usd: num(doc.total_delay_cost_usd),
    total_risk_exposure_usd: num(doc.total_risk_exposure_usd),
    objective_usd: num(doc.objective_usd),
    peak_year: str(doc.peak_year),
    peak_year_spend_usd: num(doc.peak_year_spend_usd),
    spend_by_fy: readYearMap(doc.spend_by_fy),
    overflow_spend_usd: num(doc.overflow_spend_usd),
    projects_slipped: readMoves(doc.projects_slipped),
    projects_pulled_forward: readMoves(doc.projects_pulled_forward),
    within_cash_limits: doc.within_cash_limits !== false,
    versus: versus
      ? {
          added_delay_cost_usd: num(versus.added_delay_cost_usd),
          projects_that_slip_further: readMoves(versus.projects_that_slip_further),
          cut_note: str(versus.cut_note),
          cash_limits_by_fy: readYearMap(versus.cash_limits_by_fy),
        }
      : null,
  };
}

function readMoves(raw: unknown): Move[] {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((item) => {
    const doc = asRecord(item);
    if (!doc) return [];
    const projectId = str(doc.project_id);
    if (!projectId) return [];
    return [{
      project_id: projectId,
      project_name: str(doc.project_name) || projectId,
      slip_years: num(doc.slip_years),
      delay_cost_usd: num(doc.delay_cost_usd),
      slip_years_vs_optimized: doc.slip_years_vs_optimized == null ? null : num(doc.slip_years_vs_optimized),
      added_delay_cost_usd: doc.added_delay_cost_usd == null ? null : num(doc.added_delay_cost_usd),
    }];
  });
}

function readYearMap(raw: unknown): Record<string, number> {
  const doc = asRecord(raw);
  if (!doc) return {};
  const out: Record<string, number> = {};
  for (const [key, value] of Object.entries(doc)) out[key] = num(value);
  return out;
}
