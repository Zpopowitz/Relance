import type { EnrichmentBuilding, EnrichmentIndex, IndicatorMeta } from "../types";
import { asRecord, num, str, stringList } from "./coerce";

/** Short citations copied from output/enrichment/SOURCES.md. Not recomputed. */
const SOURCE_NOTES: Record<string, string> = {
  fema: "SOURCES.md — FEMA. Boston Maps service CurrentFEMA_Clip, layer 0, retrieved 2026-12-05.",
  flood: "SOURCES.md — Climate Ready Boston sea-level-rise inundation. 9 inches is the 2030s, 21 inches the 2050s, 36 inches the 2070s. A point-in-polygon screen, not a site survey.",
  berdo: "SOURCES.md — BERDO 2.0. 2023 school emissions are kilograms per square foot. $234 per metric ton is the ordinance's initial alternative compliance payment. A screening estimate, not an invoice.",
  equity: "SOURCES.md — DESE selected populations, school year 2025-26, field hn_pct (low income, English learners, or students with disabilities).",
  heat: "SOURCES.md — Analyze Boston CT Mean Heat Index, afternoon period, retrieved 2026-12-05. Nearly every BPS building is in a hot tract. Display only, not a rank.",
  transit: "SOURCES.md — MBTA GTFS static feed, Winter 2027 (2026-12-03). Distance is a straight line, so a walk is at least this long. Display only.",
  none: "SOURCES.md — join enrichment on building_id. Do not guess a building from the project title.",
};

export interface ContextBadge {
  key: string;
  text: string;
  source: string;
  tone: "flood" | "berdo" | "equity" | "heat" | "transit" | "muted";
  displayOnly: boolean;
}

export function normalizeEnrichment(raw: unknown): EnrichmentIndex | null {
  const doc = asRecord(raw);
  if (!doc || !Array.isArray(doc.buildings)) return null;
  const indicators: Record<string, IndicatorMeta> = {};
  if (Array.isArray(doc.indicators)) {
    for (const item of doc.indicators) {
      const row = asRecord(item);
      if (!row) continue;
      const key = str(row.key);
      if (!key) continue;
      indicators[key] = {
        key,
        label: str(row.label) || key,
        source_url: str(row.source_url),
        retrieved: str(row.retrieved),
      };
    }
  }
  const byBuilding: Record<string, EnrichmentBuilding> = {};
  for (const item of doc.buildings) {
    const row = asRecord(item);
    if (!row) continue;
    const buildingId = str(row.building_id);
    if (!buildingId) continue;
    const values = asRecord(row.values) ?? {};
    byBuilding[buildingId] = {
      building_id: buildingId,
      school_name: str(row.school_name),
      flags: stringList(row.flags),
      values,
    };
  }
  if (!Object.keys(byBuilding).length) return null;
  return { generated_at: str(doc.generated_at), indicators, byBuilding };
}

export function contextBadges(buildingId: string | null, enrichment: EnrichmentIndex | null): ContextBadge[] {
  if (!enrichment) return [];
  if (!buildingId) {
    return [
      {
        key: "no-building",
        text: "No single building",
        source: SOURCE_NOTES.none,
        tone: "muted",
        displayOnly: true,
      },
    ];
  }
  const building = enrichment.byBuilding[buildingId];
  if (!building) {
    return [
      {
        key: "missing-row",
        text: `No enrichment row for ${buildingId}`,
        source: `${SOURCE_NOTES.none} ${buildingId} is not in the enrichment file.`,
        tone: "muted",
        displayOnly: true,
      },
    ];
  }
  const values = building.values;
  const badges: ContextBadge[] = [];
  const femaIn = num(values.fema_in_sfha, -1);
  const zone = str(values.fema_flood_zone);
  if (femaIn === 1 && zone) {
    badges.push(badge("fema", `FEMA zone ${zone}`, "flood", false, enrichment, "fema_flood_zone", "fema"));
  }
  const earliest = str(values.crb_earliest_1pct_flood);
  if (num(values.crb_in_9in_slr_1pct_flood, 0) === 1) {
    badges.push(badge("flood-2030", "2030s flood", "flood", false, enrichment, "crb_in_9in_slr_1pct_flood", "flood"));
  } else if (earliest === "2050s_21in_1pct") {
    badges.push(badge("flood-2050", "2050s flood", "flood", false, enrichment, "crb_earliest_1pct_flood", "flood"));
  } else if (earliest === "2070s_36in_1pct") {
    badges.push(badge("flood-2070", "2070s flood", "flood", false, enrichment, "crb_earliest_1pct_flood", "flood"));
  } else if (femaIn !== 1) {
    badges.push(badge("flood-out", "Outside flood layers", "muted", true, enrichment, "flood_exposure_ordinal", "flood"));
  }

  const payment = values.berdo_acp_usd_annual_first_standard;
  const gap = values.berdo_gap_vs_first_standard_kgco2e_sf;
  if (typeof payment === "number" && Number.isFinite(payment)) {
    const gapText = typeof gap === "number" && Number.isFinite(gap) ? `gap ${gap > 0 ? "+" : ""}${gap.toFixed(2)} kg/sf, ` : "";
    const shared = building.flags.some((flag) => flag.startsWith("berdo_record_shared_with"));
    const campus = shared ? " Campus payment, not this building alone." : "";
    badges.push(
      badge(
        "berdo",
        `BERDO, ${gapText}about ${formatDollars(payment)}/year if nothing changes`,
        "berdo",
        false,
        enrichment,
        "berdo_acp_usd_annual_first_standard",
        "berdo",
        campus,
      ),
    );
  }

  const highNeeds = values.dese_high_needs_pct;
  if (typeof highNeeds === "number" && Number.isFinite(highNeeds)) {
    badges.push(badge("equity", `High needs ${highNeeds}%`, "equity", false, enrichment, "dese_high_needs_pct", "equity"));
  }

  const heat = values.heat_afternoon_heat_index_f;
  if (typeof heat === "number" && Number.isFinite(heat)) {
    badges.push(
      badge("heat", `Afternoon heat index ${heat.toFixed(0)}°F`, "heat", true, enrichment, "heat_afternoon_heat_index_f", "heat"),
    );
  }

  const meters = values.mbta_nearest_rapid_transit_m;
  const stop = str(values.mbta_nearest_rapid_transit_stop);
  const line = str(values.mbta_nearest_rapid_transit_line);
  if (typeof meters === "number" && Number.isFinite(meters) && stop) {
    badges.push(
      badge(
        "transit",
        `${Math.round(meters)} m to ${stop}${line ? ` (${line})` : ""}`,
        "transit",
        true,
        enrichment,
        "mbta_nearest_rapid_transit_m",
        "transit",
      ),
    );
  }
  return badges;
}

export function enrichmentFlags(buildingId: string | null, enrichment: EnrichmentIndex | null): string[] {
  if (!buildingId || !enrichment) return [];
  return enrichment.byBuilding[buildingId]?.flags ?? [];
}

function badge(
  key: string,
  text: string,
  tone: ContextBadge["tone"],
  displayOnly: boolean,
  enrichment: EnrichmentIndex,
  indicatorKey: string,
  noteKey: string,
  extra = "",
): ContextBadge {
  const indicator = enrichment.indicators[indicatorKey];
  const retrieved = indicator?.retrieved ? ` Retrieved ${indicator.retrieved}.` : "";
  const url = indicator?.source_url ? ` ${indicator.source_url}` : "";
  const display = displayOnly ? " Display only, not a default risk weight." : "";
  return {
    key,
    text,
    tone,
    displayOnly,
    source: `${SOURCE_NOTES[noteKey] ?? "SOURCES.md."}${retrieved}${url}${display}${extra}`,
  };
}

function formatDollars(value: number): string {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}
