import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCatalog } from "../context/DataContext";
import { PlanVariantBody, usePlanDrawings } from "./DrawingsTab";
import { SheetViewer } from "./SheetViewer";
import { DecisionPill, TierPill } from "./Pills";
import { formatNumber } from "../lib/format";
import { outputUrl } from "../lib/paths";
import type { RankedProject } from "../lib/scoring";
import type { ArchProject, ArchSheet, BuildingProgram, Project } from "../types";

const MassingPanel = lazy(() => import("./MassingPanel").then((mod) => ({ default: mod.MassingPanel })));

function combineSheets(base: ArchSheet[], extra: ArchSheet[]): ArchSheet[] {
  const seen = new Set<string>();
  const sheets: ArchSheet[] = [];
  for (const sheet of [...base, ...extra]) {
    const key = `${sheet.sheet_number}|${sheet.svg_path}`;
    if (seen.has(key)) continue;
    seen.add(key);
    sheets.push(sheet);
  }
  return sheets;
}

function ModelAfter({ architecture }: { architecture: ArchProject | null }) {
  const hasModel = Boolean(architecture && (architecture.model_glb || architecture.render || architecture.walkthrough));
  if (!architecture || !hasModel) {
    return <p className="model-note">No concept model has been published for this project.</p>;
  }
  return (
    <Suspense fallback={<p className="model-note">Loading the model…</p>}>
      <MassingPanel project={architecture} embedded />
    </Suspense>
  );
}

export function DrawingStudio({
  project,
  row,
  ranked,
  architecture,
  program,
  programState,
  decision,
}: {
  project: Project;
  row: RankedProject;
  ranked: RankedProject[];
  architecture: ArchProject | null;
  program: BuildingProgram | null;
  programState: "loading" | "ready" | "missing" | "idle";
  decision: "funded" | "deferred";
}) {
  const catalog = useCatalog();
  const navigate = useNavigate();
  const plans = usePlanDrawings(project.project_id);
  const [tab, setTab] = useState<"drawings" | "program">("drawings");
  const [index, setIndex] = useState(0);

  const sheets = useMemo(
    () => combineSheets(architecture?.sheets ?? [], plans.sheets),
    [architecture, plans.sheets],
  );

  useEffect(() => {
    const opening = (architecture?.sheets ?? []).findIndex((sheet) => sheet.sheet_number === "A-101");
    setIndex(opening >= 0 ? opening : 0);
    setTab("drawings");
  }, [project.project_id, architecture]);

  const schools = ranked.filter(
    (item) => catalog.architectureById.has(item.project.project_id) || item.project.project_id === project.project_id,
  );
  const enrollment = program?.design_enrollment ?? architecture?.design_enrollment ?? null;
  const gross = program?.gross_sf ?? architecture?.gross_sf ?? null;
  const pdfUrl = outputUrl(architecture?.planset_pdf_path ?? plans.pdf);
  const schoolName = architecture?.school_name || project.school_name;

  return (
    <div className="architect-page">
      <section className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="dot" aria-hidden="true" /> 03 / Architect
          </p>
          <h1>Make possibility tangible.</h1>
          <p>A building program, translated into space.</p>
        </div>
        <label className="school-picker">
          Choose a school
          <select
            value={project.project_id}
            onChange={(event) => navigate(`/projects/${encodeURIComponent(event.target.value)}`)}
          >
            {schools.map((item) => (
              <option key={item.project.project_id} value={item.project.project_id}>
                {item.project.school_name}
              </option>
            ))}
          </select>
        </label>
      </section>

      <section className="studio">
        <aside className="studio-info">
          <p className="eyebrow">
            {project.project_id} / concept study
          </p>
          <h2>{schoolName}</h2>
          <p>
            {project.neighborhood || "Boston"}
            {project.building_id ? ` · ${project.building_id}` : ""}
          </p>
          <div className="studio-stats">
            <div>
              <b>{enrollment == null ? "—" : formatNumber(enrollment)}</b>
              <span>Design enrollment</span>
            </div>
            <div>
              <b>{gross == null ? "—" : formatNumber(gross)}</b>
              <span>Gross square feet</span>
            </div>
          </div>
          <div className="head-pills">
            <TierPill tier={row.liveTier} />
            <DecisionPill decision={decision} />
          </div>
          <p className="studio-rank">
            Rank {String(row.liveRank).padStart(2, "0")} · {row.adoptedScore.toFixed(1)} / 100
          </p>
          <div className="tabs" role="tablist" aria-label="Drawings and program">
            <button type="button" className={tab === "drawings" ? "is-chosen" : ""} onClick={() => setTab("drawings")}>
              Plan set
            </button>
            <button type="button" className={tab === "program" ? "is-chosen" : ""} onClick={() => setTab("program")}>
              Program
            </button>
          </div>
          {tab === "drawings" ? (
            <div className="sheet-list">
              {sheets.map((sheet, sheetIndex) => (
                <button
                  key={`${sheet.sheet_number}-${sheet.svg_path}`}
                  type="button"
                  className={sheetIndex === index ? "is-chosen" : ""}
                  onClick={() => setIndex(sheetIndex)}
                >
                  <span>{sheet.sheet_number}</span>
                  {sheet.title}
                </button>
              ))}
            </div>
          ) : null}
          {plans.variants ? (
            <div className="button-row variant-switch" role="group" aria-label="Enrollment variant">
              {plans.variants.rows.map((variant) => (
                <button
                  key={variant.key}
                  type="button"
                  className={plans.active?.key === variant.key ? "is-chosen" : ""}
                  onClick={() => plans.setLevel(variant.key)}
                >
                  {variant.label}
                </button>
              ))}
            </div>
          ) : null}
          {pdfUrl ? (
            <a className="primary download" href={pdfUrl} download>
              Download plan set <span aria-hidden="true">↓</span>
            </a>
          ) : (
            <p className="concept-note">Plan-set PDF has not been published.</p>
          )}
          <p className="concept-note">
            Concept design. Requires architect review.
            <br />
            Assumed site geometry, not a survey of existing conditions.
          </p>
        </aside>

        {tab === "program" ? (
          <div className="drawing-panel">
            <div className="drawing-toolbar">
              <span>Building program / space summary</span>
            </div>
            <div className="drawing-scroll program-scroll">
              <ProgramSheet program={program} programState={programState} architecture={architecture} />
            </div>
          </div>
        ) : sheets.length ? (
          <SheetViewer
            framed
            showList={false}
            sheets={sheets}
            pdfPath={architecture?.planset_pdf_path ?? plans.pdf}
            selected={Math.min(index, sheets.length - 1)}
            onSelect={setIndex}
          >
            <ModelAfter architecture={architecture} />
          </SheetViewer>
        ) : (
          <div className="drawing-panel">
            <div className="drawing-toolbar">
              <span>Plan set</span>
            </div>
            <div className="drawing-scroll">
              <p className="model-note">
                {plans.ready ? "No plan sheets have been published for this project." : "Loading drawings…"}
              </p>
              <ModelAfter architecture={architecture} />
            </div>
          </div>
        )}
      </section>
      <PlanVariantBody plan={plans} />
    </div>
  );
}

function ProgramSheet({
  program,
  programState,
  architecture,
}: {
  program: BuildingProgram | null;
  programState: "loading" | "ready" | "missing" | "idle";
  architecture: ArchProject | null;
}) {
  if (!architecture && programState !== "ready") {
    return <p className="model-note">This project does not have a whole-school building program.</p>;
  }
  if (programState === "loading") return <p className="model-note">Loading the building program…</p>;
  if (!program) return <p className="model-note">The program file has not been published yet.</p>;
  return (
    <div className="program">
      <p className="eyebrow">Designed around the student</p>
      <h2>A place for every purpose.</h2>
      <p>
        {program.grades || architecture?.grades || "Grades on file"} ·{" "}
        {program.design_enrollment == null ? "—" : formatNumber(program.design_enrollment)} students ·{" "}
        {program.gross_sf == null ? "—" : formatNumber(program.gross_sf)} GSF
      </p>
      {program.spaces.length ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Space</th>
                <th>Count</th>
                <th>NSF each</th>
              </tr>
            </thead>
            <tbody>
              {program.spaces.map((space, spaceIndex) => (
                <tr key={`${space.name}-${spaceIndex}`}>
                  <td>
                    {space.name}
                    <small>{space.category}</small>
                  </td>
                  <td>{formatNumber(space.count)}</td>
                  <td>{formatNumber(space.nsf_each)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
