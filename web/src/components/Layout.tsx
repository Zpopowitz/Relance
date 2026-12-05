import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { AskPanel } from "./AskPanel";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { formatDateTime } from "../lib/format";

const LINKS = [
  { to: "/", label: "Portfolio", end: true },
  { to: "/allocation", label: "Allocation", end: false },
  { to: "/cost", label: "Cost of waiting", end: false },
  { to: "/weights", label: "Weights & sign-off", end: false },
  { to: "/methodology", label: "Data & methodology", end: false },
  { to: "/sequencing", label: "Sequencing", end: false },
  { to: "/equity", label: "Equity", end: false },
  { to: "/data-issues", label: "Data issues", end: false },
];

export function Layout() {
  const catalog = useCatalog();
  const review = useReview();
  const location = useLocation();
  const [askOpen, setAskOpen] = useState(false);
  const sample = catalog.source === "fixture";
  const onCostPage = location.pathname.startsWith("/cost");

  useEffect(() => {
    document.title = sample
      ? "SAMPLE DATA · Relance — BPS Capital Planning"
      : "Relance — BPS Capital Planning";
  }, [sample]);

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="header-bar">
          <div className="brand">
            <p className="brand-mark">Relance</p>
            <p className="brand-sub">Boston Public Schools capital planning</p>
          </div>
          <div className="header-tools">
            <button type="button" className="ask-toggle" onClick={() => setAskOpen((open) => !open)} aria-expanded={askOpen}>
              Ask Relance
            </button>
            <label className={`reviewer ${review.nameHint ? "needs-name" : ""}`}>
              <span>Reviewer</span>
              <input
                ref={review.reviewerInputRef}
                value={review.reviewerName}
                onChange={(event) => review.setReviewerName(event.target.value)}
                placeholder="Your name"
                autoComplete="name"
                aria-describedby="reviewer-hint"
              />
            </label>
          </div>
        </div>
        <nav className="site-nav" aria-label="Primary">
          {LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.end} className={({ isActive }) => (isActive ? "is-active" : undefined)}>
              {link.label}
            </NavLink>
          ))}
        </nav>
        <p id="reviewer-hint" className={review.nameHint ? "reviewer-hint" : "sr-only"}>
          Enter your name to change weights, overrides, or the approval. Every change is written to the audit log on this
          browser. Nothing is uploaded.
        </p>
      </header>
      {sample && onCostPage && catalog.costModel ? (
        <div className="real-banner" role="status">
          <strong>REAL COST MODEL</strong>
          <span>
            These dollars are the unduplicated FY27 capital-plan lines. Risk scores on the other pages are still the
            labeled sample until the analysis file is published.
          </span>
        </div>
      ) : sample ? (
        <div className="sample-banner" role="status">
          <strong>SAMPLE DATA</strong>
          <span>
            Eight illustrative projects for the demo. These are not Boston Public Schools conditions, costs, or an official
            ranking. The banner is removed when the analysis output is published.
          </span>
        </div>
      ) : (
        <div className="live-banner" role="status">
          Pipeline data{catalog.generatedAt ? ` · generated ${formatDateTime(catalog.generatedAt)}` : ""}. Simulated inputs
          stay badged on each factor.
        </div>
      )}
      {review.liveDiffersFromApproval && review.latestApproval ? (
        <div className="stale-banner" role="status">
          The live ranking has changed since {review.latestApproval.approver} approved a snapshot on{" "}
          {formatDateTime(review.latestApproval.at)}. That snapshot is unchanged.
        </div>
      ) : null}
      <main id="main" className="site-main">
        <Outlet />
      </main>
      <AskPanel open={askOpen} onClose={() => setAskOpen(false)} />
      <footer className="site-footer">
        <div className="footer-inner">
          <p>
            Data: the published FY27 Boston Public Schools capital plan and the Relance analysis files shipped with this
            package. Simulated inputs stay labeled. No student PII is used. Reviewer names and the audit log stay in this
            browser.
          </p>
          <p>MIT License. A planning aid, not School Committee policy and not a condition assessment.</p>
        </div>
      </footer>
    </div>
  );
}
