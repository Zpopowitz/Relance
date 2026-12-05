import type { Project } from "../types";
import { formatRaw, formatScore, formatWeight } from "../lib/format";
import { cssTier } from "../lib/labels";
import { provenanceOf } from "../lib/provenance";
import { effectiveWeights } from "../lib/scoring";
import { SimulatedBadge } from "./Pills";

const COLORS = ["#1d4e89", "#0f6e6e", "#8d6a2f", "#6b3f69", "#3f6b3a", "#8a3e2b", "#3d4c6b", "#5c6570"];

export function FactorBreakdown({
  project,
  weights,
  score,
  tier,
}: {
  project: Project;
  weights: Record<string, number>;
  score: number;
  tier: string;
}) {
  const applied = effectiveWeights(project, weights);
  const parts = project.risk.factors.map((factor, index) => {
    const weight = applied[factor.key] ?? 0;
    const points = 100 * weight * factor.normalized;
    return { factor, weight, points, color: COLORS[index % COLORS.length] };
  });
  const totalPoints = parts.reduce((sum, part) => sum + part.points, 0) || 1;

  return (
    <div className="factor-block">
      <div className="stacked-score" role="img" aria-label={`Score ${formatScore(score)} built from ${parts.length} factors`}>
        {parts.map((part) => (
          <div
            key={part.factor.key}
            style={{ width: `${(part.points / totalPoints) * 100}%`, background: part.color }}
            title={`${part.factor.label}: ${part.points.toFixed(1)} points`}
          />
        ))}
      </div>
      <p className="factor-formula">
        Score <strong className={`tier-text tier-${cssTier(tier)}`}>{formatScore(score)}</strong>
        {" = 100 × Σ (weight × normalized). "}
        {project.risk.factors.length
          ? "Bar length is each factor’s share of this score."
          : "This project has no risk factors."}
      </p>
      <ul className="factor-list">
        {parts.map((part) => (
          <li key={part.factor.key}>
            <div className="factor-head">
              <span className="factor-swatch" style={{ background: part.color }} />
              <strong>{part.factor.label}</strong>
              <span className="factor-points num">{part.points.toFixed(1)} pts</span>
            </div>
            <div
              className="factor-meter"
              role="img"
              aria-label={`${part.factor.label} contribution ${part.points.toFixed(1)} points`}
            >
              <span style={{ width: `${Math.min(100, (part.points / totalPoints) * 100)}%`, background: part.color }} />
            </div>
            <dl className="factor-metrics">
              <div>
                <dt>Weight</dt>
                <dd className="num">{formatWeight(part.weight)}</dd>
              </div>
              <div>
                <dt>Normalized</dt>
                <dd className="num">{part.factor.normalized.toFixed(2)}</dd>
              </div>
              <div>
                <dt>Contribution</dt>
                <dd className="num">{(part.weight * part.factor.normalized).toFixed(3)}</dd>
              </div>
              <div>
                <dt>Raw value</dt>
                <dd>{formatRaw(part.factor.raw_value)}</dd>
              </div>
            </dl>
            {part.factor.explanation ? <p className="factor-explain">{part.factor.explanation}</p> : null}
            <p className="factor-source">
              <code>{part.factor.source_file}</code>
              {part.factor.source_is_simulated ? <SimulatedBadge /> : null}
              <span className={`badge prov-${provenanceOf(part.factor.source_file, part.factor.source_is_simulated).id}`}>
                {provenanceOf(part.factor.source_file, part.factor.source_is_simulated).label}
              </span>
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
