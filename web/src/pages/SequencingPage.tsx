import { Link } from "react-router-dom";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, num, str } from "../lib/coerce";
import { formatUSD } from "../lib/format";

interface Bar {
  label: string;
  byYear: Record<string, number>;
}
interface SeqProject {
  project_id: string;
  name: string;
  published: [number, number] | null;
  optimized: [number, number] | null;
}
interface Sequencing {
  savings: number | null;
  cashLimit: number | null;
  years: string[];
  spend: Bar[];
  projects: SeqProject[];
  scenarioNote: string;
}

export function SequencingPage() {
  const data = useOptionalJson("/data/sequencing.json", parseSequencing);
  if (data === undefined) return <p className="muted">Loading sequencing…</p>;
  if (!data) {
    return (
      <div data-testid="page-sequencing">
        <h1>Sequencing</h1>
        <p className="lede">output/sequencing.json has not been published. This page stays empty until that file is in the pipeline output.</p>
      </div>
    );
  }
  const maxSpend = Math.max(data.cashLimit ?? 0, ...data.spend.flatMap((bar) => Object.values(bar.byYear)), 1);
  return (
    <div data-testid="page-sequencing">
      <header className="page-head">
        <div>
          <h1>Sequencing</h1>
          <p className="lede">Published schedule beside the optimized one. Bars are spend by year against the cash limit.</p>
        </div>
      </header>
      <section className="kpi-grid">
        <article className="kpi">
          <p>Headline savings</p>
          <strong className="num">{data.savings == null ? "—" : formatUSD(data.savings)}</strong>
        </article>
        <article className="kpi">
          <p>Cash limit</p>
          <strong className="num">{data.cashLimit == null ? "—" : formatUSD(data.cashLimit)}</strong>
        </article>
        <article className="kpi">
          <p>Minus 10% scenario</p>
          <strong className="num">{data.scenarioNote || "—"}</strong>
        </article>
      </section>
      {data.spend.length ? (
        <section className="card">
          <h2>Spend by year</h2>
          {data.spend.map((bar) => (
            <div key={bar.label} className="seq-row">
              <span>{bar.label}</span>
              <div className="seq-years">
                {data.years.map((year) => (
                  <div key={year} title={`${year} ${formatUSD(bar.byYear[year] ?? 0)}`}>
                    <i style={{ height: `${((bar.byYear[year] ?? 0) / maxSpend) * 100}%` }} />
                    <em>{year}</em>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </section>
      ) : null}
      {data.projects.length ? (
        <section className="card">
          <h2>Published vs optimized</h2>
          <div className="gantt">
            {data.projects.map((project) => (
              <div key={project.project_id} className="gantt-row">
                <Link to={`/projects/${encodeURIComponent(project.project_id)}`}>{project.name}</Link>
                <GanttSpan years={data.years} span={project.published} className="gantt-published" />
                <GanttSpan years={data.years} span={project.optimized} className="gantt-optimized" />
              </div>
            ))}
          </div>
          <p className="muted">Upper bar is the published years. Lower bar is the optimized years.</p>
        </section>
      ) : null}
    </div>
  );
}

function GanttSpan({ years, span, className }: { years: string[]; span: [number, number] | null; className: string }) {
  if (!span || !years.length) return <div className="gantt-track" />;
  const [start, end] = span;
  const left = (start / years.length) * 100;
  const width = (Math.max(end - start, 1) / years.length) * 100;
  return (
    <div className="gantt-track">
      <span className={className} style={{ left: `${left}%`, width: `${width}%` }} />
    </div>
  );
}

function parseSequencing(raw: unknown): Sequencing | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const years = readYears(doc);
  const savings = numberOrNull(doc.headline_savings_usd ?? doc.savings_usd ?? doc.savings);
  const cashLimit = numberOrNull(doc.cash_limit_usd ?? doc.annual_cash_limit_usd ?? doc.cash_limit);
  const scenario = asRecord(doc.scenario_minus_10 ?? doc.budget_minus_10 ?? doc.minus_10);
  const scenarioNote = scenario
    ? str(scenario.note) || (numberOrNull(scenario.savings_usd ?? scenario.headline_savings_usd) != null
        ? formatUSD(numberOrNull(scenario.savings_usd ?? scenario.headline_savings_usd) as number)
        : "Included")
    : "";
  const spend = readSpend(doc, years);
  const projects = readProjects(doc, years);
  if (savings == null && cashLimit == null && !spend.length && !projects.length && !scenarioNote) return null;
  return { savings, cashLimit, years, spend, projects, scenarioNote };
}

function readYears(doc: Record<string, unknown>): string[] {
  if (Array.isArray(doc.years)) return doc.years.map((year) => str(year)).filter(Boolean);
  const spend = asRecord(doc.spend_by_year);
  const sample = spend ? Object.values(spend).find((item) => item && typeof item === "object") : null;
  if (sample && !Array.isArray(sample)) return Object.keys(sample as object);
  return [];
}

function readSpend(doc: Record<string, unknown>, years: string[]): Bar[] {
  const block = asRecord(doc.spend_by_year) ?? doc;
  const bars: Bar[] = [];
  for (const key of ["published", "optimized"]) {
    const row = asRecord(block[key]);
    if (!row) continue;
    const byYear: Record<string, number> = {};
    for (const year of years.length ? years : Object.keys(row)) byYear[year] = num(row[year]);
    bars.push({ label: key[0].toUpperCase() + key.slice(1), byYear });
  }
  return bars;
}

function readProjects(doc: Record<string, unknown>, years: string[]): SeqProject[] {
  const list = Array.isArray(doc.projects) ? doc.projects : Array.isArray(doc.schedule) ? doc.schedule : [];
  return list.flatMap((item) => {
    const row = asRecord(item);
    if (!row) return [];
    const id = str(row.project_id);
    if (!id) return [];
    return [{
      project_id: id,
      name: str(row.project_name ?? row.name) || id,
      published: span(row.published_start ?? row.published?.valueOf(), row.published_end, years) ?? spanFrom(asRecord(row.published), years),
      optimized: span(row.optimized_start, row.optimized_end, years) ?? spanFrom(asRecord(row.optimized), years),
    }];
  });
}

function span(start: unknown, end: unknown, years: string[]): [number, number] | null {
  const a = yearIndex(start, years);
  const b = yearIndex(end, years);
  if (a == null || b == null) return null;
  return [a, Math.max(b, a + 1)];
}

function spanFrom(row: Record<string, unknown> | null, years: string[]): [number, number] | null {
  if (!row) return null;
  return span(row.start ?? row.start_year, row.end ?? row.end_year, years);
}

function yearIndex(value: unknown, years: string[]): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    if (value >= 0 && value < years.length) return value;
    const asLabel = String(value);
    const found = years.findIndex((year) => year.includes(asLabel));
    return found >= 0 ? found : null;
  }
  const text = str(value);
  if (!text) return null;
  const found = years.findIndex((year) => year === text || year.includes(text));
  return found >= 0 ? found : null;
}

function numberOrNull(value: unknown): number | null {
  if (value == null || value === "") return null;
  const n = num(value, NaN);
  return Number.isFinite(n) ? n : null;
}
