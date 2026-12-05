import { useState } from "react";
import { useLocation } from "react-router-dom";
import { useReview } from "../context/ReviewContext";

const OFFLINE = "Assistant offline, start it with python -m agent.server";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  sent: string;
  sources: string[];
  mode: string;
  dataOrigin: string;
  fallback: string;
  draftPath?: string;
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
    const sent = projectId ? `About project ${projectId}: ${text}` : text;
    const history = turns.map((turn) => ({ role: turn.role, content: turn.sent || turn.text }));
    setMessage("");
    setNote("");
    setPending(true);
    const userTurn: ChatTurn = {
      id: crypto.randomUUID(),
      role: "user",
      text,
      sent,
      sources: [],
      mode: "",
      dataOrigin: "",
      fallback: "",
      approved: false,
    };
    setTurns((current) => [...current, userTurn]);
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: sent, history, mode: "auto" }),
        signal: AbortSignal.timeout(20000),
      });
      const type = response.headers.get("content-type") ?? "";
      if (!response.ok || type.includes("text/html")) {
        setNote(OFFLINE);
        return;
      }
      const payload = (await response.json()) as {
        answer?: unknown;
        sources?: unknown;
        mode?: unknown;
        data_origin?: unknown;
        draft_path?: unknown;
        fallback_reason?: unknown;
      };
      const reply = typeof payload.answer === "string" ? payload.answer : "";
      const draftPath = typeof payload.draft_path === "string" && payload.draft_path.trim() ? payload.draft_path.trim() : undefined;
      setTurns((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: reply || "The assistant returned no reply.",
          sent: reply,
          sources: sourceLines(payload.sources),
          mode: typeof payload.mode === "string" ? payload.mode : "",
          dataOrigin: typeof payload.data_origin === "string" ? payload.data_origin : "",
          fallback: typeof payload.fallback_reason === "string" ? payload.fallback_reason : "",
          draftPath,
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
    if (!turn.draftPath) return;
    const result = review.approveDraft({
      projectId: projectId ?? "",
      draft: `${turn.text}\n${turn.draftPath}`,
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
    <aside className="ask-panel" aria-label="Ask Relance" data-testid="ask-panel">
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
            {turn.role === "assistant" && (turn.mode || turn.dataOrigin) ? (
              <p className="muted">
                {[turn.mode, turn.dataOrigin].filter(Boolean).join(" · ")}
                {turn.fallback ? ` · ${turn.fallback}` : ""}
              </p>
            ) : null}
            {turn.sources.length ? (
              <ul>
                {turn.sources.map((source) => (
                  <li key={source}>{source}</li>
                ))}
              </ul>
            ) : null}
            {turn.draftPath ? (
              <div className="ask-draft">
                <span className="badge draft">DRAFT, requires staff sign-off</span>
                <p className="muted">{turn.draftPath}</p>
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
