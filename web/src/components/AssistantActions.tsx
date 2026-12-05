import { useState } from "react";
import { useReview } from "../context/ReviewContext";

const OFFLINE = "Assistant offline, start it with cd agent && uvicorn main:app --host 127.0.0.1 --port 8787";

export function AssistantActions({ projectId }: { projectId?: string }) {
  const review = useReview();
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<"family" | "memo" | null>(null);
  const [result, setResult] = useState<{ kind: string; reply: string; sources: string[]; draft?: string; approved: boolean } | null>(null);

  async function call(kind: "family" | "memo") {
    setPending(kind);
    setNote("");
    try {
      const response = await fetch(`http://localhost:8787/${kind}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: projectId, message: kind === "family" ? "Family summary" : "Committee memo" }),
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) {
        setNote(OFFLINE);
        setResult(null);
        return;
      }
      const payload = (await response.json()) as { reply?: unknown; sources?: unknown; draft?: unknown };
      const reply = typeof payload.reply === "string" ? payload.reply : "";
      const draft = typeof payload.draft === "string" && payload.draft.trim() ? payload.draft.trim() : undefined;
      setResult({
        kind,
        reply,
        sources: sourceLines(payload.sources),
        draft,
        approved: false,
      });
    } catch {
      setNote(OFFLINE);
      setResult(null);
    } finally {
      setPending(null);
    }
  }

  function approve() {
    if (!result?.draft) return;
    const outcome = review.approveDraft({ projectId: projectId ?? "", draft: result.draft, sources: result.sources });
    if (!outcome.ok) {
      setNote(outcome.error);
      return;
    }
    setResult({ ...result, approved: true });
  }

  return (
    <section className="card" data-testid="assistant-actions">
      <h2>Family summary and memo</h2>
      <p className="muted">These call the local assistant. A draft is not a decision until someone signs it.</p>
      <div className="button-row">
        <button type="button" disabled={pending !== null} onClick={() => void call("family")}>
          {pending === "family" ? "Writing…" : "Family summary"}
        </button>
        <button type="button" disabled={pending !== null} onClick={() => void call("memo")}>
          {pending === "memo" ? "Writing…" : "Committee memo"}
        </button>
      </div>
      {note ? <p className="ask-offline">{note}</p> : null}
      {result ? (
        <article>
          <p>{result.reply}</p>
          {result.sources.length ? (
            <ul>
              {result.sources.map((source) => (
                <li key={source}>{source}</li>
              ))}
            </ul>
          ) : null}
          {result.draft ? (
            <div className="ask-draft">
              <span className="badge draft">DRAFT, requires staff sign-off</span>
              <p>{result.draft}</p>
              {result.approved ? <p className="muted">Recorded in the audit log.</p> : <button type="button" className="primary" onClick={approve}>Approve draft</button>}
            </div>
          ) : null}
        </article>
      ) : null}
    </section>
  );
}

function sourceLines(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") return item;
      if (!item || typeof item !== "object") return "";
      const record = item as Record<string, unknown>;
      const label = [record.title, record.label, record.source].find((part) => typeof part === "string") as string | undefined;
      const url = typeof record.url === "string" ? record.url : "";
      return [label, url].filter(Boolean).join(" — ");
    })
    .filter(Boolean);
}
