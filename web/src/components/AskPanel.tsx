import { useState } from "react";
import { useLocation } from "react-router-dom";
import { useReview } from "../context/ReviewContext";

const OFFLINE = "Assistant offline, start it with cd agent && uvicorn main:app --host 127.0.0.1 --port 8787";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  sources: string[];
  draft?: string;
  approved: boolean;
}

export function AskPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const location = useLocation();
  const review = useReview();
  const projectId = projectFromPath(location.pathname);
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [pending, setPending] = useState(false);
  const [note, setNote] = useState("");

  if (!open) return null;

  async function send() {
    const text = message.trim();
    if (!text || pending) return;
    setMessage("");
    setNote("");
    setPending(true);
    const userTurn: ChatTurn = { id: crypto.randomUUID(), role: "user", text, sources: [], approved: false };
    setTurns((current) => [...current, userTurn]);
    try {
      const response = await fetch("http://localhost:8787/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, project_id: projectId }),
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) {
        setNote(OFFLINE);
        setPending(false);
        return;
      }
      const payload = (await response.json()) as { reply?: unknown; sources?: unknown; draft?: unknown };
      const reply = typeof payload.reply === "string" ? payload.reply : "";
      const draft = typeof payload.draft === "string" && payload.draft.trim() ? payload.draft.trim() : undefined;
      setTurns((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: reply || "The assistant returned no reply.",
          sources: sourceLines(payload.sources),
          draft,
          approved: false,
        },
      ]);
    } catch {
      setNote(OFFLINE);
    } finally {
      setPending(false);
    }
  }

  function approveDraft(turn: ChatTurn) {
    if (!turn.draft) return;
    const result = review.approveDraft({
      projectId: projectId ?? "",
      draft: turn.draft,
      sources: turn.sources,
    });
    if (!result.ok) {
      setNote(result.error);
      return;
    }
    setTurns((current) => current.map((item) => (item.id === turn.id ? { ...item, approved: true } : item)));
    setNote("");
  }

  return (
    <aside className="ask-panel" aria-label="Ask Relance">
      <div className="ask-head">
        <h2>Ask Relance</h2>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <p className="muted">
        {projectId ? `This question is sent with project ${projectId}.` : "No project is selected, so the question is about the portfolio."}
      </p>
      <div className="ask-log">
        {turns.map((turn) => (
          <article key={turn.id} className={`ask-turn ask-${turn.role}`}>
            <p>{turn.text}</p>
            {turn.sources.length ? (
              <ul>
                {turn.sources.map((source) => (
                  <li key={source}>{source}</li>
                ))}
              </ul>
            ) : null}
            {turn.draft ? (
              <div className="ask-draft">
                <span className="badge draft">DRAFT, requires staff sign-off</span>
                <p>{turn.draft}</p>
                {turn.approved ? (
                  <p className="muted">Recorded in the audit log.</p>
                ) : (
                  <button type="button" className="primary" onClick={() => approveDraft(turn)}>
                    Approve draft
                  </button>
                )}
              </div>
            ) : null}
          </article>
        ))}
      </div>
      {note ? <p className="ask-offline">{note}</p> : null}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <label>
          Question
          <textarea
            value={message}
            rows={3}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="Ask about this project or the ranking"
          />
        </label>
        <button type="submit" className="primary" disabled={pending || !message.trim()}>
          {pending ? "Asking…" : "Ask"}
        </button>
      </form>
    </aside>
  );
}

function projectFromPath(pathname: string): string | undefined {
  const match = pathname.match(/^\/projects\/([^/]+)/);
  if (!match) return undefined;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

function sourceLines(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") return item;
      if (!item || typeof item !== "object") return "";
      const record = item as Record<string, unknown>;
      const label = [record.title, record.label, record.source, record.name].find((part) => typeof part === "string") as
        | string
        | undefined;
      const url = typeof record.url === "string" ? record.url : "";
      return [label, url].filter(Boolean).join(" — ");
    })
    .filter(Boolean);
}
