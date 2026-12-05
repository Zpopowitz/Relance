import { useState } from "react";
import { useReview } from "../context/ReviewContext";

const OFFLINE = "Assistant offline, start it with python -m agent.server";
const FAMILY_LANGS = ["es", "ht", "kea", "vi", "zh", "pt"];

export function AssistantActions({ projectId }: { projectId?: string }) {
  const review = useReview();
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<"family" | "memo" | null>(null);
  const [result, setResult] = useState<{ kind: string; reply: string; sources: string[]; header: string; paths: string[]; approved: boolean } | null>(null);

  async function call(kind: "family" | "memo") {
    setPending(kind);
    setNote("");
    try {
      const body = kind === "family"
        ? { project: projectId, langs: FAMILY_LANGS }
        : { scenario: "approved" };
      const response = await fetch(`http://localhost:8787/${kind}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(20000),
      });
      if (!response.ok) {
        setNote(OFFLINE);
        setResult(null);
        return;
      }
      const payload = (await response.json()) as { data?: Record<string, unknown>; sources?: unknown; reply?: unknown };
      const data = payload.data ?? {};
      const header = typeof data.header === "string" && data.header.trim()
        ? data.header.trim()
        : kind === "family"
          ? "DRAFT, machine translation, requires review by BPS Office of Language and Communication Access before release"
          : "DRAFT, prepared by Relance, requires staff review and sign-off";
      const markdown = typeof data.markdown === "string" ? data.markdown : typeof payload.reply === "string" ? payload.reply : "";
      const noteText = typeof data.note === "string" ? data.note : "";
      const paths = filePaths(data);
      setResult({
        kind,
        reply: [noteText, markdown].filter(Boolean).join("\n\n") || "The assistant wrote a draft and did not return the text.",
        sources: sourceLines(payload.sources),
        header,
        paths,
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
    if (!result) return;
    const outcome = review.approveDraft({
      projectId: projectId ?? "",
      draft: `${result.header}\n${result.reply}`,
      sources: [...result.sources, ...result.paths],
    });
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
          <div className="ask-draft">
            <span className="badge draft">{result.header}</span>
            {result.paths.length ? (
              <ul>
                {result.paths.map((path) => (
                  <li key={path}><code>{path}</code></li>
                ))}
              </ul>
            ) : null}
            {result.approved ? <p className="muted">Recorded in the audit log. Not released.</p> : <button type="button" className="primary" onClick={approve}>Approve draft</button>}
          </div>
        </article>
      ) : null}
    </section>
  );
}

function filePaths(data: Record<string, unknown>): string[] {
  const paths: string[] = [];
  if (typeof data.markdown_path === "string") paths.push(data.markdown_path);
  if (typeof data.pdf_path === "string") paths.push(data.pdf_path);
  if (Array.isArray(data.files)) {
    for (const item of data.files) {
      if (!item || typeof item !== "object") continue;
      const path = (item as Record<string, unknown>).path;
      if (typeof path === "string") paths.push(path);
    }
  }
  return paths;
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
