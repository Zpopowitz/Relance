import { useEffect, useMemo, useState } from "react";
import { useCatalog } from "../context/DataContext";
import { MarkdownView } from "../components/MarkdownView";
import { modelScore, prepareWeights } from "../lib/scoring";
import { formatScore } from "../lib/format";
import { provenanceOf, type ProvenanceId } from "../lib/provenance";

interface SourceRow {
  file: string;
  kind: ProvenanceId;
  label: string;
  count: number;
  projects: string[];
}

export function MethodologyPage() {
  const catalog = useCatalog();
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "missing">("loading");

  useEffect(() => {
    let cancel = false;
    fetch("/data/methodology.md", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        const text = await response.text();
        if (!cancel) {
          setMarkdown(text);
          setStatus("ready");
        }
      })
      .catch(() => {
        if (!cancel) setStatus("missing");
      });
    return () => {
      cancel = true;
    };
  }, [catalog.source, catalog.generatedAt]);

  const sources = useMemo(() => collectSources(catalog), [catalog]);
  const baseWeights = useMemo(
    () => prepareWeights(catalog.publishedWeights, catalog.factorOrder),
    [catalog.factorOrder, catalog.publishedWeights],
  );
  const drifts = catalog.projects
    .map((project) => {
      const recomputed = modelScore(project, baseWeights);
      return { project, recomputed, delta: Math.abs(recomputed - project.risk.score) };
    })
    .filter((row) => row.delta >= 0.2);

  const flagCounts = new Map<string, number>();
  for (const project of catalog.projects) {
    for (const flag of project.data_flags) flagCounts.set(flag, (flagCounts.get(flag) ?? 0) + 1);
  }

  return (
    <div data-testid="page-methodology">
      <header className="page-head">
        <div>
          <h1>Data and methodology</h1>
          <p className="lede">
            Every score should be readable back to a file. Published files are real releases, derived files were built
            from public sources, and simulated files are stand-ins. Simulated findings are not real building conditions.
          </p>
        </div>
      </header>

      <section className="card">
        <h2>How the numbers were made</h2>
        {status === "loading" ? <p className="muted">Loading methodology…</p> : null}
        {status === "missing" ? (
          <p className="callout">
            output/methodology.md has not been published yet. The source list below is built from the project file that
            is loaded.
          </p>
        ) : null}
        {status === "ready" && markdown ? <MarkdownView markdown={markdown} /> : null}
      </section>

      <section className="card">
        <h2>Budget</h2>
        <p>{catalog.budgetSource}</p>
      </section>

      <section className="card">
        <h2>Sources referenced by this portfolio</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">File</th>
                <th scope="col">Provenance</th>
                <th scope="col" className="num">References</th>
                <th scope="col">Where it shows up</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((source) => (
                <tr key={source.file}>
                  <td>
                    <code>{source.file}</code>
                  </td>
                  <td>
                    <span className={`badge prov-${source.kind}`}>{source.label}</span>
                  </td>
                  <td className="num">{source.count}</td>
                  <td>{source.projects.slice(0, 4).join(", ")}{source.projects.length > 4 ? ` +${source.projects.length - 4}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Score check</h2>
        <p>
          The dashboard recomputes <code>100 × Σ (weight × normalized)</code> from the published weights. Until someone
          moves a slider, a project keeps the tier stored in the file when that recomputation matches the published
          score.
        </p>
        {drifts.length === 0 ? (
          <p>Published scores match the formula within 0.2 points.</p>
        ) : (
          <>
            <p className="callout">
              {drifts.length} published {drifts.length === 1 ? "score does" : "scores do"} not match the formula. Live
              ranks use the formula, not the stored score.
            </p>
            <ul>
              {drifts.map((row) => (
                <li key={row.project.project_id}>
                  {row.project.project_name}: published {formatScore(row.project.risk.score)}, formula{" "}
                  {formatScore(row.recomputed)}
                </li>
              ))}
            </ul>
          </>
        )}
        {catalog.warnings.length ? (
          <>
            <h3>Load notes</h3>
            <ul>
              {catalog.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </>
        ) : null}
      </section>

      {flagCounts.size ? (
        <section className="card">
          <h2>Flags on projects</h2>
          <ul className="flag-row">
            {[...flagCounts.entries()].map(([flag, count]) => (
              <li key={flag}>
                {flag.replaceAll("_", " ")} · {count}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="card">
        <h2>What stays on this computer</h2>
        <p>
          Reviewer names, weight changes, project overrides, the audit log, and approved snapshots are stored in
          localStorage for this browser and this data file. Relance does not upload them. Export CSV or JSON from Weights
          and sign-off if the record needs to leave the machine. The portfolio does not show student-level records.
        </p>
      </section>
    </div>
  );
}

function collectSources(catalog: ReturnType<typeof useCatalog>): SourceRow[] {
  const map = new Map<string, { simulated: boolean; count: number; projects: Set<string> }>();
  const add = (file: string, simulated: boolean, projectName: string) => {
    if (!file) return;
    const current = map.get(file) ?? { simulated: false, count: 0, projects: new Set<string>() };
    current.count += 1;
    current.simulated = current.simulated || simulated || /SIMULATED_/i.test(file);
    if (projectName) current.projects.add(projectName);
    map.set(file, current);
  };
  for (const project of catalog.projects) {
    for (const factor of project.risk.factors) add(factor.source_file, factor.source_is_simulated, project.project_name);
    for (const source of project.cost.sources) add(source, /SIMULATED_/i.test(source), project.project_name);
  }
  for (const project of catalog.architectureById.values()) {
    for (const source of project.sources) add(source, /SIMULATED_/i.test(source), project.project_name);
  }
  const order: ProvenanceId[] = ["published", "derived", "simulated", "other"];
  return [...map.entries()]
    .map(([file, info]) => {
      const kind = provenanceOf(file, info.simulated);
      return {
        file,
        kind: kind.id,
        label: kind.label,
        count: info.count,
        projects: [...info.projects],
      };
    })
    .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind) || a.file.localeCompare(b.file));
}
