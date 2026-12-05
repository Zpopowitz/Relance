import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, str, stringList } from "../lib/coerce";

interface Issue {
  title: string;
  detail: string;
  severity: string;
  source: string;
}

export function DataIssuesPage() {
  const data = useOptionalJson("/data/data_issues.json", parseIssues);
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
          <p className="lede">Problems the pipeline recorded. They are notes for staff, not a second ranking.</p>
        </div>
      </header>
      <ul className="issue-list">
        {data.map((issue) => (
          <li key={`${issue.severity}-${issue.title}`} className="card">
            <p className="eyebrow">{issue.severity || "Note"}</p>
            <h2>{issue.title}</h2>
            {issue.detail ? <p>{issue.detail}</p> : null}
            {issue.source ? <p className="muted">{issue.source}</p> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function parseIssues(raw: unknown): Issue[] | null {
  const doc = asRecord(raw);
  const list = Array.isArray(raw) ? raw : Array.isArray(doc?.issues) ? doc.issues : Array.isArray(doc?.items) ? doc.items : stringList(doc?.issues);
  if (!list.length) return null;
  const issues = list.map((item) => {
    if (typeof item === "string") return { title: item, detail: "", severity: "Note", source: "" };
    const row = asRecord(item);
    if (!row) return null;
    return {
      title: str(row.title ?? row.issue ?? row.message) || "Data issue",
      detail: str(row.detail ?? row.description ?? row.note),
      severity: str(row.severity ?? row.level) || "Note",
      source: str(row.source ?? row.file),
    };
  }).filter((item): item is Issue => item !== null);
  return issues.length ? issues : null;
}
