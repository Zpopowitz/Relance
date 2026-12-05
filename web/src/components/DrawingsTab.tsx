import { useEffect, useMemo, useState } from "react";
import { SheetViewer } from "./SheetViewer";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, num, str } from "../lib/coerce";
import { formatUSD } from "../lib/format";
import type { ArchSheet } from "../types";

type VariantKey = "low" | "base" | "high";

interface PlanProject {
  kind: string;
  sheets: ArchSheet[];
  pdf: string | null;
  variantsPath: string | null;
  architectureRef: boolean;
  simulatedInputs: string[];
}

interface VariantRow {
  key: VariantKey;
  label: string;
  enrollment: number | null;
  basis: string;
  classrooms: number | null;
  stories: number | null;
  gsf: number | null;
  cost: number | null;
  costBasis: string;
  sheets: ArchSheet[];
}

interface VariantFile {
  takeaway: string;
  simulatedInputs: string[];
  comparison: ArchSheet | null;
  rows: VariantRow[];
}

function toSheet(raw: unknown): ArchSheet | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const path = str(doc.path ?? doc.svg_path);
  if (!path) return null;
  return {
    sheet_number: str(doc.id ?? doc.sheet_number) || "Sheet",
    title: str(doc.title) || "Untitled sheet",
    svg_path: path,
  };
}

function parsePlans(raw: unknown): Map<string, PlanProject> | null {
  const doc = asRecord(raw);
  if (!doc || !Array.isArray(doc.projects)) return null;
  const map = new Map<string, PlanProject>();
  for (const item of doc.projects) {
    const record = asRecord(item);
    if (!record) continue;
    const id = str(record.project_id);
    if (!id) continue;
    const sheets = Array.isArray(record.sheets) ? record.sheets.map(toSheet).filter((sheet): sheet is ArchSheet => sheet !== null) : [];
    map.set(id, {
      kind: str(record.kind),
      sheets,
      pdf: str(record.planset_pdf_path) || null,
      variantsPath: str(record.variants_path) || null,
      architectureRef: record.architecture_index_ref === true,
      simulatedInputs: Array.isArray(record.simulated_inputs) ? record.simulated_inputs.map((item) => str(item)).filter(Boolean) : [],
    });
  }
  return map.size ? map : null;
}

function parseVariantFile(raw: unknown): VariantFile | null {
  const doc = asRecord(raw);
  if (!doc || !Array.isArray(doc.variants)) return null;
  const rows = doc.variants
    .map((item) => {
      const record = asRecord(item);
      if (!record) return null;
      const key = str(record.key) as VariantKey;
      if (key !== "low" && key !== "base" && key !== "high") return null;
      const summary = asRecord(record.program_summary);
      return {
        key,
        label: str(record.label) || key[0].toUpperCase() + key.slice(1),
        enrollment: record.enrollment == null ? null : num(record.enrollment),
        basis: str(record.basis),
        classrooms: summary?.classrooms == null ? null : num(summary.classrooms),
        stories: summary?.stories == null ? null : num(summary.stories),
        gsf: record.gsf == null ? null : num(record.gsf),
        cost: record.cost_est_usd == null ? null : num(record.cost_est_usd),
        costBasis: str(record.cost_basis),
        sheets: Array.isArray(record.sheets) ? record.sheets.map(toSheet).filter((sheet): sheet is ArchSheet => sheet !== null) : [],
      };
    })
    .filter((row): row is VariantRow => row !== null);
  if (!rows.length) return null;
  return {
    takeaway: str(doc.takeaway),
    simulatedInputs: Array.isArray(doc.simulated_inputs) ? doc.simulated_inputs.map((item) => str(item)).filter(Boolean) : [],
    comparison: toSheet(doc.comparison_sheet),
    rows,
  };
}

export interface PlanDrawings {
  ready: boolean;
  entry: PlanProject | null;
  variants: VariantFile | null;
  active: VariantRow | null;
  setLevel: (level: VariantKey) => void;
  sheets: ArchSheet[];
  pdf: string | null;
  simulated: string[];
  costBasis: string;
}

export function usePlanDrawings(projectId: string): PlanDrawings {
  const index = useOptionalJson("/data/plans/index.json", parsePlans);
  const entry = index?.get(projectId) ?? null;
  const variantUrl = entry?.variantsPath ? `/data/${entry.variantsPath.replace(/^output\//, "")}` : null;
  const variants = useOptionalJson(variantUrl, parseVariantFile);
  const [level, setLevel] = useState<VariantKey>("base");

  useEffect(() => {
    setLevel("base");
  }, [projectId]);

  const active = useMemo(() => {
    if (!variants) return null;
    return variants.rows.find((row) => row.key === level) ?? variants.rows.find((row) => row.key === "base") ?? variants.rows[0];
  }, [level, variants]);

  const sheets = useMemo(() => {
    if (!entry) return [];
    if (!variants || !active) return entry.sheets;
    const selected = active.sheets;
    const comparison =
      variants.comparison && !selected.some((sheet) => sheet.sheet_number === variants.comparison?.sheet_number)
        ? [variants.comparison]
        : [];
    return [...comparison, ...selected];
  }, [active, entry, variants]);

  const simulated = [...(entry?.simulatedInputs ?? []), ...(variants?.simulatedInputs ?? [])].filter(
    (item, itemIndex, list) => list.indexOf(item) === itemIndex,
  );
  const costBasis = active?.costBasis || variants?.rows.find((row) => row.costBasis)?.costBasis || "";
  return {
    ready: index !== undefined && (!variantUrl || variants !== undefined),
    entry,
    variants: variants ?? null,
    active,
    setLevel,
    sheets,
    pdf: entry?.pdf ?? null,
    simulated,
    costBasis,
  };
}

export function PlanVariantBody({ plan }: { plan: PlanDrawings }) {
  const { entry, variants, active, setLevel, simulated, costBasis } = plan;
  if (!entry) return null;
  return (
    <div className="variant-block" data-testid="drawings-tab">
      {entry.architectureRef ? (
        <p className="callout">
          These sheets are the enrollment variants around the base concept plan set (G-001, A-001, A-101). They do not replace that set.
        </p>
      ) : (
        <p className="muted">Scope drawings for this capital-plan line. They are planning sheets, not a bid set.</p>
      )}
      {simulated.length ? (
        <p className="callout" data-testid="simulated-inputs">
          Simulated inputs: {simulated.join(", ")}
        </p>
      ) : null}
      {variants ? (
        <>
          {variants.takeaway ? <p>{variants.takeaway}</p> : null}
          <div className="button-row" role="group" aria-label="Enrollment variant">
            {variants.rows.map((row) => (
              <button key={row.key} type="button" className={active?.key === row.key ? "is-chosen" : ""} onClick={() => setLevel(row.key)}>
                {row.label}
              </button>
            ))}
          </div>
          <div className="table-scroll">
            <table className="data-table" data-testid="variant-table">
              <thead>
                <tr>
                  <th>Variant</th>
                  <th>Enrollment</th>
                  <th>Classrooms</th>
                  <th>Gross SF</th>
                  <th>Cost at $605/sf</th>
                  <th>Floors</th>
                </tr>
              </thead>
              <tbody>
                {variants.rows.map((row) => (
                  <tr key={row.key} className={active?.key === row.key ? "is-active" : ""}>
                    <td>{row.label}</td>
                    <td>{row.enrollment == null ? "—" : row.enrollment.toLocaleString("en-US")}</td>
                    <td>{row.classrooms == null ? "—" : row.classrooms.toLocaleString("en-US")}</td>
                    <td>{row.gsf == null ? "—" : row.gsf.toLocaleString("en-US")}</td>
                    <td>{row.cost == null ? "—" : formatUSD(row.cost)}</td>
                    <td>{row.stories == null ? "—" : row.stories}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine" data-testid="variant-cost-basis">
            {costBasis || "Gross area times the $605/sf MSBA cap. This is not the capital-plan budget."}
          </p>
          {variants.rows.map((row) =>
            row.basis ? (
              <p key={row.key} className="fine">
                <strong>{row.label}.</strong> {row.basis}
              </p>
            ) : null,
          )}
        </>
      ) : null}
    </div>
  );
}

export function DrawingsTab({ projectId }: { projectId: string }) {
  const plan = usePlanDrawings(projectId);
  if (!plan.ready || !plan.entry || !plan.entry.sheets.length) return null;
  return (
    <section className="card">
      <h2>Drawings</h2>
      <PlanVariantBody plan={plan} />
      <SheetViewer sheets={plan.sheets} pdfPath={plan.pdf} />
    </section>
  );
}
