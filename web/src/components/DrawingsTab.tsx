import { useMemo, useState } from "react";
import { SheetViewer } from "./SheetViewer";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, str } from "../lib/coerce";
import type { ArchSheet } from "../types";

interface PlanSet {
  sheets: ArchSheet[];
  pdf: string | null;
}

export function DrawingsTab({ projectId }: { projectId: string }) {
  const index = useOptionalJson("/data/plans/index.json", parsePlans);
  const variants = useOptionalJson("/data/plans/variants.json", parseVariants);
  const [level, setLevel] = useState<"low" | "base" | "high">("base");
  const base = index?.get(projectId) ?? null;
  const variant = variants?.get(projectId)?.[level] ?? null;
  const active = variant?.sheets.length ? variant : base;
  const choices = useMemo(() => {
    const row = variants?.get(projectId);
    if (!row) return [];
    return (["low", "base", "high"] as const).filter((key) => row[key]?.sheets.length);
  }, [projectId, variants]);
  if (index === undefined || variants === undefined) return null;
  if (!active) return null;
  return (
    <div data-testid="drawings-tab">
      <h3>District drawings</h3>
      <p className="muted">Sheets from the plans index, shown beside the architecture set.</p>
      {choices.length > 1 ? (
        <div className="button-row" role="group" aria-label="Cost variant">
          {choices.map((key) => (
            <button key={key} type="button" className={level === key ? "primary" : ""} onClick={() => setLevel(key)}>
              {key[0].toUpperCase() + key.slice(1)}
            </button>
          ))}
        </div>
      ) : null}
      <SheetViewer sheets={active.sheets} pdfPath={active.pdf} />
    </div>
  );
}

function parsePlans(raw: unknown): Map<string, PlanSet> | null {
  return readProjectMap(raw, "base");
}

function parseVariants(raw: unknown): Map<string, Record<"low" | "base" | "high", PlanSet>> | null {
  const doc = asRecord(raw);
  const list = Array.isArray(raw) ? raw : Array.isArray(doc?.projects) ? doc.projects : Array.isArray(doc?.variants) ? doc.variants : null;
  if (!list) return null;
  const map = new Map<string, Record<"low" | "base" | "high", PlanSet>>();
  for (const item of list) {
    const row = asRecord(item);
    if (!row) continue;
    const id = str(row.project_id);
    if (!id) continue;
    map.set(id, {
      low: readSet(row.low ?? row.Low),
      base: readSet(row.base ?? row.Base ?? row),
      high: readSet(row.high ?? row.High),
    });
  }
  return map.size ? map : null;
}

function readProjectMap(raw: unknown, _level: string): Map<string, PlanSet> | null {
  const doc = asRecord(raw);
  const list = Array.isArray(raw) ? raw : Array.isArray(doc?.projects) ? doc.projects : null;
  if (!list) return null;
  const map = new Map<string, PlanSet>();
  for (const item of list) {
    const row = asRecord(item);
    if (!row) continue;
    const id = str(row.project_id);
    if (!id) continue;
    const set = readSet(row);
    if (set.sheets.length) map.set(id, set);
  }
  return map.size ? map : null;
}

function readSet(raw: unknown): PlanSet {
  const doc = asRecord(raw) ?? {};
  const sheetsRaw = Array.isArray(doc.sheets) ? doc.sheets : Array.isArray(doc.drawings) ? doc.drawings : [];
  const sheets: ArchSheet[] = [];
  sheetsRaw.forEach((item, index) => {
    const row = asRecord(item);
    if (!row) return;
    const svg = str(row.svg_path ?? row.path ?? row.file);
    if (!svg) return;
    sheets.push({
      sheet_number: str(row.sheet_number ?? row.number) || `Sheet ${index + 1}`,
      title: str(row.title) || "Sheet",
      svg_path: svg,
    });
  });
  return { sheets, pdf: str(doc.planset_pdf_path ?? doc.pdf_path) || null };
}
