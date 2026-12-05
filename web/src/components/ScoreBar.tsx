import { cssTier } from "../lib/labels";
import { formatScore } from "../lib/format";

export function ScoreBar({ score, tier }: { score: number; tier: string }) {
  const width = Math.max(0, Math.min(100, score));
  return (
    <span className="score-inline">
      <span className="score-num">{formatScore(score)}</span>
      <span className="score-track" role="img" aria-label={`Risk score ${formatScore(score)} out of 100`}>
        <span className={`score-fill tier-${cssTier(tier)}`} style={{ width: `${width}%` }} />
      </span>
    </span>
  );
}
