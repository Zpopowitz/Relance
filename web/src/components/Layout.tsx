import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { AskPanel } from "./AskPanel";
import { useCatalog } from "../context/DataContext";
import { useReview } from "../context/ReviewContext";
import { formatDateTime } from "../lib/format";

const MORE = [
  { to: "/allocation", label: "Allocation" },
  { to: "/cost", label: "Cost of waiting" },
  { to: "/weights", label: "Weights" },
  { to: "/methodology", label: "Methodology" },
  { to: "/sequencing", label: "Sequencing" },
  { to: "/equity", label: "Equity" },
  { to: "/data-issues", label: "Data issues" },
];

type Stage = "analyze" | "assess" | "architect";

function stageFor(pathname: string, hash: string): Stage {
  if (pathname.startsWith("/projects/")) return "architect";
  if (pathname === "/allocation" || pathname === "/weights" || pathname === "/sequencing" || hash === "#priorities") {
    return "assess";
  }
  return "analyze";
}

export function Layout() {
  const catalog = useCatalog();
  const review = useReview();
  const location = useLocation();
  const [askOpen, setAskOpen] = useState(false);
  const sample = catalog.source === "fixture";
  const onCostPage = location.pathname.startsWith("/cost");
  const stage = stageFor(location.pathname, location.hash);
  const architectProject =
    review.ranked.find((row) => catalog.architectureById.has(row.project.project_id))?.project.project_id ?? "CPS25369";
  const architectTo = location.pathname.startsWith("/projects/")
    ? location.pathname
    : `/projects/${encodeURIComponent(architectProject)}`;

  useEffect(() => {
    document.title = sample ? "SAMPLE DATA · Relance 2.0" : "Relance 2.0 — Boston Public Schools";
  }, [sample]);

  useEffect(() => {
    if (!location.hash) return;
    const node = document.getElementById(location.hash.slice(1));
    node?.scrollIntoView({ block: "start" });
  }, [location.hash, location.pathname]);

  const stages: { id: Stage; label: string; to: string }[] = [
    { id: "analyze", label: "Analyze", to: "/" },
    { id: "assess", label: "Assess", to: "/#priorities" },
    { id: "architect", label: "Architect", to: architectTo },
  ];

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="studio-bar">
        <div className="studio-bar-inner">
          <Link to="/" className="wordmark" aria-label="Relance home">
            relance<span>2.0</span>
          </Link>
          <nav className="stage-nav" aria-label="Workflow">
            {stages.map((item, index) => (
              <Link key={item.id} to={item.to} className={stage === item.id ? "is-active" : undefined} aria-current={stage === item.id ? "page" : undefined}>
                <small>0{index + 1}</small>
                {item.label}
              </Link>
            ))}
          </nav>
          <button
            type="button"
            className={askOpen ? "ask-launch is-open" : "ask-launch"}
            onClick={() => setAskOpen((open) => !open)}
            aria-expanded={askOpen}
          >
            Ask Relance
          </button>
        </div>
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
        <div className="footer-row">
          <span>
            Relance studio <b>/</b> Boston Public Schools
          </span>
          <nav className="footer-nav" aria-label="More">
            {MORE.map((link) => (
              <NavLink key={link.to} to={link.to}>
                {link.label}
              </NavLink>
            ))}
          </nav>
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
          <span>FY27—31 · Planning concept</span>
        </div>
        <p id="reviewer-hint" className={review.nameHint ? "reviewer-hint" : "sr-only"}>
          Enter your name to change weights, overrides, or the approval. Every change is written to the audit log on this
          browser. Nothing is uploaded.
        </p>
        <p className="footer-note">
          Relance is a planning aid for this exercise. It is not School Committee policy and it is not a condition
          assessment. Simulated findings are labeled and are not real building conditions. No student PII is used. Every figure is
          public or simulated, and simulated inputs stay labeled. Reviewer names, overrides, and the audit log stay in
          this browser until you export them.
        </p>
      </footer>
    </div>
  );
}
