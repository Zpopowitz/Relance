import { useState } from "react";
import { useReview } from "../context/ReviewContext";
import { formatDateTime } from "../lib/format";

const STAGES = [
  { id: "prepared", label: "Prepared" },
  { id: "reviewed", label: "Reviewed" },
  { id: "approved", label: "Approved" },
] as const;

export function SignoffChain() {
  const review = useReview();
  const [name, setName] = useState(review.reviewerName);
  const [role, setRole] = useState("Capital planning staff");
  const [error, setError] = useState("");
  const done = new Set(review.signoff.map((step) => step.stage));

  return (
    <section className="card" data-testid="signoff-chain">
      <h2>Sign-off chain</h2>
      <p>
        Prepared, then reviewed, then approved. Each step records a name, a role, and a time. Approval hashes the live
        ranking, weights, overrides, and budget scenario. The digest is the statement that this exact ranking was
        approved.
      </p>
      <p className="muted">No student PII is used. Every figure is public or simulated, and simulated inputs stay labeled.</p>
      <div className="override-grid">
        <label>
          Name
          <input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          Role
          <input value={role} onChange={(event) => setRole(event.target.value)} />
        </label>
        <div className="button-row">
          {STAGES.map((stage, index) => {
            const prior = index === 0 ? true : done.has(STAGES[index - 1].id);
            return (
              <button
                key={stage.id}
                type="button"
                className={stage.id === "approved" ? "primary" : ""}
                disabled={!prior}
                onClick={() => {
                  void review.recordSignoff({ stage: stage.id, name, role }).then((result) => {
                    setError(result.ok ? "" : result.error);
                  });
                }}
              >
                {done.has(stage.id) ? `Update ${stage.label}` : stage.label}
              </button>
            );
          })}
        </div>
        {error ? <p className="form-error">{error}</p> : null}
      </div>
      {review.signoff.length ? (
        <ol className="signoff-list">
          {STAGES.map((stage) => {
            const step = review.signoff.find((item) => item.stage === stage.id);
            if (!step) return null;
            return (
              <li key={stage.id}>
                <strong>{stage.label}</strong> · {step.name}, {step.role} · {formatDateTime(step.at)}
                {step.digest ? (
                  <span className="id-line">
                    This exact ranking was approved. SHA-256 <code>{step.digest}</code>
                  </span>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : null}
    </section>
  );
}
