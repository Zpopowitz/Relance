import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BudgetBar } from "../components/BudgetBar";
import { SignoffChain } from "../components/SignoffChain";
import { DecisionPill, TierPill } from "../components/Pills";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { formatDateTime, formatUSD, formatWeight } from "../lib/format";
import { auditToCsv, downloadText } from "../lib/storage";
import type { FundingChoice } from "../types";

export function WeightsPage() {
  const catalog = useCatalog();
  const review = useReview();
  const [params] = useSearchParams();
  const requested = params.get("project");
  const [selectedId, setSelectedId] = useState(requested || review.ranked[0]?.project.project_id || "");
  const [useModel, setUseModel] = useState(true);
  const [scoreText, setScoreText] = useState("");
  const [funding, setFunding] = useState<FundingChoice>("auto");
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState("");
  const [approver, setApprover] = useState("");
  const [note, setNote] = useState("");
  const [approveError, setApproveError] = useState("");

  useEffect(() => {
    if (requested) setSelectedId(requested);
  }, [requested]);

  useEffect(() => {
    const override = review.overrides[selectedId];
    setUseModel(!override || override.score == null);
    setScoreText(override?.score != null ? String(override.score) : "");
    setFunding(override?.funding ?? "auto");
    setReason(override?.reason ?? "");
    setFormError("");
  }, [review.overrides, selectedId]);

  const selected = review.ranked.find((row) => row.project.project_id === selectedId) ?? null;

  function saveOverride() {
    const score = useModel ? null : Number(scoreText);
    const result = review.applyOverride(selectedId, {
      score: useModel ? null : score,
      funding,
      reason,
    });
    setFormError(result.ok ? "" : result.error);
  }

  function approve() {
    const result = review.approve(approver || review.reviewerName, note);
    setApproveError(result.ok ? "" : result.error);
    if (result.ok) setNote("");
  }

  function exportJson() {
    const payload = {
      exported_at: new Date().toISOString(),
      reviewer: review.reviewerName,
      audit: review.audit,
      approvals: review.approvals,
      signoff: review.signoff,
      note: review.signoff.some((step) => step.digest) ? "This exact ranking was approved." : "",
    };
    downloadText("relance-audit.json", JSON.stringify(payload, null, 2), "application/json");
  }

  function exportCsv() {
    downloadText("relance-audit.csv", auditToCsv(review.audit), "text/csv");
  }

  return (
    <div data-testid="page-weights">
      <header className="page-head">
        <div>
          <h1>Weights and sign-off</h1>
          <p className="lede">
            Move a weight and the score, the rank, and the budget bar update together. Weights are renormalized so they
            still sum to 1. A project override needs your name and a written reason. Approve ranking freezes a snapshot
            of this moment. Later edits do not change that snapshot.
          </p>
        </div>
      </header>

      {!review.canEdit ? (
        <p className="callout">Enter your name in the header. Sliders stay locked until the audit log has someone to attribute the change to.</p>
      ) : null}

      <div className="split weights-split">
        <section className="card">
          <div className="section-title">
            <h2>Factor weights</h2>
            <button type="button" className="text-button" onClick={review.resetWeights} disabled={!review.canEdit}>
              Reset to published
            </button>
          </div>
          <p className="muted">
            {review.usingPublishedWeights
              ? "These are the published weights."
              : "These weights differ from the published set. Ranks below are live."}
          </p>
          <ul className="sliders">
            {catalog.factorOrder.map((key) => {
              const weight = review.weights[key] ?? 0;
              const label = catalog.factorLabels[key] ?? key;
              return (
                <li key={key}>
                  <div className="slider-label">
                    <label htmlFor={`weight-${key}`}>{label}</label>
                    <span className="num">{formatWeight(weight)}</span>
                  </div>
                  <div className="slider-row">
                    <button
                      type="button"
                      aria-label={`Decrease ${label}`}
                      disabled={!review.canEdit}
                      onClick={() => review.adjustWeight(key, weight - 0.01)}
                    >
                      −
                    </button>
                    <input
                      id={`weight-${key}`}
                      type="range"
                      min={0}
                      max={1}
                      step={0.005}
                      value={weight}
                      disabled={!review.canEdit}
                      aria-valuetext={formatWeight(weight)}
                      onChange={(event) => review.updateWeight(key, Number(event.target.value))}
                      onPointerUp={review.commitWeights}
                      onKeyUp={review.commitWeights}
                      onBlur={review.commitWeights}
                    />
                    <button
                      type="button"
                      aria-label={`Increase ${label}`}
                      disabled={!review.canEdit}
                      onClick={() => review.adjustWeight(key, weight + 0.01)}
                    >
                      +
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="card">
          <h2>Budget effect</h2>
          <BudgetBar allocation={review.allocation} />
          <p>
            {review.allocation.funded.length} funded · {formatUSD(review.allocation.fundedUsd)} ·{" "}
            {review.allocation.deferred.length} deferred · {formatUSD(review.allocation.unallocatedUsd)} left
          </p>
          <p className="muted">
            <Link to="/allocation">Open the full allocation</Link>
          </p>
        </section>
      </div>

      <section className="card">
        <h2>Live ranking</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Project</th>
                <th scope="col" className="num">Model</th>
                <th scope="col" className="num">Adopted</th>
                <th scope="col">Tier</th>
                <th scope="col">Decision</th>
                <th scope="col" className="num">Cost</th>
                <th scope="col">
                  <span className="sr-only">Override</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {review.ranked.map((row) => {
                const funded = review.allocation.funded.some((item) => item.project.project.project_id === row.project.project_id);
                return (
                  <tr key={row.project.project_id} className={row.project.project_id === selectedId ? "is-selected" : undefined}>
                    <td className="num">{row.liveRank}</td>
                    <td>
                      <Link to={`/projects/${encodeURIComponent(row.project.project_id)}`}>{row.project.project_name}</Link>
                    </td>
                    <td className="num">{row.modelScore.toFixed(1)}</td>
                    <td className="num">{row.adoptedScore.toFixed(1)}</td>
                    <td>
                      <TierPill tier={row.liveTier} />
                    </td>
                    <td>
                      <DecisionPill decision={funded ? "funded" : "deferred"} />
                    </td>
                    <td className="num">{formatUSD(row.project.cost.total_usd)}</td>
                    <td>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => {
                          setSelectedId(row.project.project_id);
                          document.getElementById("override-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
                        }}
                      >
                        Override
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card" id="override-form">
        <h2>Project override</h2>
        <p>Overriding a score changes the rank. Fund reserves the project first. Defer holds it out even when the dollars would fit. Both require a reason.</p>
        <label>
          Project
          <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
            {review.ranked.map((row) => (
              <option key={row.project.project_id} value={row.project.project_id}>
                #{row.liveRank} {row.project.project_name}
              </option>
            ))}
          </select>
        </label>
        {selected ? (
          <div className="override-grid">
            <p>
              Model score at the current weights: <strong className="num">{selected.modelScore.toFixed(1)}</strong>
            </p>
            <label className="check">
              <input type="checkbox" checked={useModel} onChange={(event) => setUseModel(event.target.checked)} />
              Use the model score
            </label>
            <label>
              Adopted score (0–100)
              <input
                type="number"
                min={0}
                max={100}
                step={0.1}
                value={scoreText}
                disabled={useModel}
                onChange={(event) => setScoreText(event.target.value)}
              />
            </label>
            <fieldset>
              <legend>Funding decision</legend>
              {(
                [
                  ["auto", "Follow the rank and the budget"],
                  ["fund", "Fund — reserve this project first"],
                  ["defer", "Defer — keep it out"],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="check">
                  <input
                    type="radio"
                    name="funding"
                    value={value}
                    checked={funding === value}
                    onChange={() => setFunding(value)}
                  />
                  {label}
                </label>
              ))}
            </fieldset>
            <label>
              Reason
              <textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={3} placeholder="Why a planner should defend this change in public" />
            </label>
            {formError ? <p className="form-error">{formError}</p> : null}
            <div className="button-row">
              <button type="button" className="primary" onClick={saveOverride}>
                Save override
              </button>
              <button
                type="button"
                onClick={() => {
                  const result = review.clearOverride(selectedId);
                  if (!result.ok) setFormError(result.error);
                }}
                disabled={!review.overrides[selectedId]}
              >
                Clear override
              </button>
            </div>
          </div>
        ) : (
          <p className="muted">Select a project.</p>
        )}
      </section>

      <SignoffChain />

      <section className="card">
        <h2>Approve ranking</h2>
        <p>
          Approval records who signed, the weights, the overrides, and the funded and deferred lists. The snapshot stays
          as it was. You can keep editing the live view, restore the snapshot, or approve again.
        </p>
        <div className="override-grid">
          <label>
            Approver
            <input
              value={approver}
              onChange={(event) => setApprover(event.target.value)}
              placeholder={review.reviewerName || "Name"}
            />
          </label>
          <label>
            Note for the record
            <textarea value={note} onChange={(event) => setNote(event.target.value)} rows={2} placeholder="Optional. Example: ready for the facilities subcommittee packet." />
          </label>
          {approveError ? <p className="form-error">{approveError}</p> : null}
          <button type="button" className="primary" onClick={approve}>
            Approve ranking
          </button>
        </div>
        {review.latestApproval ? (
          <article className="snapshot">
            <h3>Frozen snapshot</h3>
            <p>
              {review.latestApproval.approver} · {formatDateTime(review.latestApproval.at)}
              {review.latestApproval.note ? ` · ${review.latestApproval.note}` : ""}
            </p>
            {review.liveDiffersFromApproval ? (
              <p className="callout">The live ranking has moved since this approval. The table below is the frozen one.</p>
            ) : (
              <p className="muted">The live ranking still matches this snapshot.</p>
            )}
            <p>
              Funded {formatUSD(review.latestApproval.funded_usd)} · unallocated {formatUSD(review.latestApproval.unallocated_usd)} · cut rank{" "}
              {review.latestApproval.cut_line_rank}
            </p>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Rank</th>
                    <th scope="col">Project</th>
                    <th scope="col" className="num">Score</th>
                    <th scope="col">Decision</th>
                    <th scope="col" className="num">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {review.latestApproval.rows.map((row) => (
                    <tr key={row.project_id}>
                      <td className="num">{row.rank}</td>
                      <td>{row.project_name}</td>
                      <td className="num">{row.score.toFixed(1)}</td>
                      <td>
                        <DecisionPill decision={row.decision} />
                      </td>
                      <td className="num">{formatUSD(row.amount_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="button-row">
              <button type="button" onClick={() => review.restoreSnapshot(review.latestApproval!.id)}>
                Restore live view to this snapshot
              </button>
            </div>
            {review.approvals.length > 1 ? (
              <details>
                <summary>Earlier approvals ({review.approvals.length - 1})</summary>
                <ul>
                  {review.approvals.slice(1).map((item) => (
                    <li key={item.id}>
                      {item.approver} · {formatDateTime(item.at)} · funded {formatUSD(item.funded_usd)}{" "}
                      <button type="button" className="text-button" onClick={() => review.restoreSnapshot(item.id)}>
                        Restore
                      </button>
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </article>
        ) : (
          <p className="muted">No one has approved a ranking in this browser yet.</p>
        )}
      </section>

      <section className="card">
        <div className="section-title">
          <h2>Audit log</h2>
          <div className="button-row">
            <button type="button" onClick={exportCsv} disabled={review.audit.length === 0}>
              Export CSV
            </button>
            <button type="button" onClick={exportJson} disabled={review.audit.length === 0 && review.approvals.length === 0}>
              Export JSON
            </button>
          </div>
        </div>
        <p className="muted">JSON includes the audit log and any approved snapshots. The file is downloaded to this computer.</p>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">Who</th>
                <th scope="col">What</th>
                <th scope="col">Why</th>
              </tr>
            </thead>
            <tbody>
              {review.audit.map((entry) => (
                <tr key={entry.id}>
                  <td>{formatDateTime(entry.at)}</td>
                  <td>{entry.actor}</td>
                  <td>
                    <span className="audit-action">{entry.action.replaceAll("_", " ")}</span>
                    {entry.project_id ? <code> {entry.project_id}</code> : null}
                    <span className="id-line">{entry.detail}</span>
                  </td>
                  <td>{entry.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {review.audit.length === 0 ? <p className="empty-row">No changes recorded yet.</p> : null}
        </div>
        <div className="button-row">
          <button
            type="button"
            className="danger"
            onClick={() => {
              if (window.confirm("Erase the audit log, overrides, and approved snapshots stored in this browser?")) {
                review.resetSession();
              }
            }}
          >
            Reset review session
          </button>
        </div>
      </section>
    </div>
  );
}
