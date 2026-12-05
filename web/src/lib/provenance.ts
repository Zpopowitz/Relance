export type ProvenanceId = "published" | "derived" | "simulated" | "other";

export function provenanceOf(file: string, simulated?: boolean): { id: ProvenanceId; label: string } {
  if (simulated || /SIMULATED_/i.test(file)) return { id: "simulated", label: "Simulated" };
  if (/DERIVED_/i.test(file)) return { id: "derived", label: "Derived" };
  if (/PUBLIC_/i.test(file) || /\/rules\//i.test(file)) return { id: "published", label: "Published" };
  return { id: "other", label: "Unclassified" };
}
