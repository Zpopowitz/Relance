export const TYPE_LABELS: Record<string, string> = {
  new_construction: "New construction",
  major_renovation: "Major renovation",
  systems_repair: "Systems repair",
  other: "Other",
};

export function typeLabel(value: string): string {
  return TYPE_LABELS[value] ?? humanize(value);
}

export function tierLabel(value: string): string {
  if (!value) return "Unscored";
  return value.charAt(0).toUpperCase() + value.slice(1);
}

export function cssTier(value: string): string {
  if (value === "critical" || value === "high" || value === "medium" || value === "low") return value;
  return "other";
}

export const TIER_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

function humanize(value: string): string {
  return value.replaceAll("_", " ");
}
