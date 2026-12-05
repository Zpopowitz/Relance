import { contextBadges, enrichmentFlags, type ContextBadge } from "../lib/enrichment";
import type { EnrichmentIndex } from "../types";

export function ContextBadges({
  buildingId,
  enrichment,
  detail = false,
}: {
  buildingId: string | null;
  enrichment: EnrichmentIndex | null;
  detail?: boolean;
}) {
  const badges = contextBadges(buildingId, enrichment);
  if (!badges.length) return null;
  const flags = detail ? enrichmentFlags(buildingId, enrichment) : [];
  return (
    <div className={detail ? "context-detail" : "context-badges"}>
      <ul className="context-badges" aria-label="Building context">
        {badges.map((item) => (
          <li key={item.key}>
            <Badge item={item} />
          </li>
        ))}
      </ul>
      {detail ? (
        <ul className="source-list">
          {badges.map((item) => (
            <li key={`${item.key}-source`}>
              <strong>{item.text}</strong>
              <span>{item.source}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {flags.length ? (
        <ul className="flag-row" aria-label="Enrichment notes">
          {flags.map((flag) => (
            <li key={flag}>{flag.replaceAll("_", " ")}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function Badge({ item }: { item: ContextBadge }) {
  return (
    <span className={`badge tone-${item.tone}`} title={item.source}>
      {item.text}
      {item.displayOnly ? <span className="badge-note"> display</span> : null}
    </span>
  );
}
