import { useMemo, useState } from "react";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, num, str } from "../lib/coerce";

interface Issue {
  id: string;
  source_file: string;
  field_or_row: string;
  issue: string;
  impact: string;
  severity: string;
  suggested_fix: string;
  found_by: string;
}

interface IssueFile {
  summary: string;
  issue_count: number;
  by_severity: Record<string, number>;
  issues: Issue[];
}

export function DataIssuesPage() {
  const data = useOptionalJson("/data/data_issues.json", parseIssues);
  const [severity, setSeverity] = useState("all");
  const rows = useMemo(() => {
    if (!data) return [];
    if (severity === "all") return data.issues;
    return data.issues.filter((issue) => issue.severity === severity);
  }, [data, severity]);

  if (data === undefined) return <p className="muted">Loading data issues…</p>;
  if (!data) {
    return (
      <div data-testid="page-data-issues">
        <h1>Data issues</h1>
        <p className="lede">output/data_issues.json has not been published.</p>
      </div>
    );
  }

  return (
    <div data-testid="page-data-issues">
      <header className="page-head">
        <div>
          <h1>Data issues</h1>
          <p className="lede">{data.summary || `${data.issue_count} problems to hand back to BPS and the budget office.`}</p>
        </div>
      </header>
      <section className="kpi-grid" aria-label="Issues by severity">
        <article className="kpi">
          <p>Issues</p>
          <strong className="num">{data.issue_count}</strong>
        </article>
        {Object.entries(data.by_severity).map(([level, count]) => (
          <article className="kpi" key={level}>
            <p>{level}</p>
            <strong className="num">{count}</strong>
          </article>
        ))}
      </section>
      <div className="filters">
        <label>
          Severity
          <select value={severity} onChange={(event) => setSeverity(event.target.value)}>
            <option value="all">All</option>
            {Object.keys(data.by_severity).map((level) => (
              <option key={level} value={level}>{level}</option>
            ))}
          </select>
        </label>
        <p className="filter-count">Showing {rows.length}</p>
      </div>
      <ol className="issue-list">
        {rows.map((issue) => (
          <li key={issue.id} className="card">
            <p className="eyebrow">{issue.severity} · {issue.id}</p>
            <h2>{issue.issue}</h2>
            {issue.impact ? <p>{issue.impact}</p> : null}
            <p className="muted">
              {issue.source_file}
              {issue.field_or_row ? ` · ${issue.field_or_row}` : ""}
              {issue.found_by ? ` · found by ${issue.found_by}` : ""}
            </p>
            {issue.suggested_fix ? <p><strong>Suggested fix. </strong>{issue.suggested_fix}</p> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}

function parseIssues(raw: unknown): IssueFile | null {
  const doc = asRecord(raw);
  const list = Array.isArray(raw) ? raw : Array.isArray(doc?.issues) ? doc.issues : [];
  if (!list.length) return null;
  const issues = list.flatMap((item) => {
    const row = asRecord(item);
    if (!row) return [];
    return [{
      id: str(row.id) || str(row.issue).slice(0, 40),
      source_file: str(row.source_file ?? row.source),
      field_or_row: str(row.field_or_row),
      issue: str(row.issue ?? row.title ?? row.message) || "Data issue",
      impact: str(row.impact ?? row.detail ?? row.description),
      severity: str(row.severity) || "note",
      suggested_fix: str(row.suggested_fix),
      found_by: str(row.found_by),
    }];
  });
  const by = asRecord(doc?.by_severity) ?? {};
  const bySeverity: Record<string, number> = {};
  for (const [key, value] of Object.entries(by)) bySeverity[key] = num(value);
  if (!Object.keys(bySeverity).length) {
    for (const issue of issues) bySeverity[issue.severity] = (bySeverity[issue.severity] ?? 0) + 1;
  }
  return {
    summary: str(doc?.summary),
    issue_count: num(doc?.issue_count, issues.length),
    by_severity: bySeverity,
    issues,
  };
}
