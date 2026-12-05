import { useState } from "react";
import { useCatalog } from "../context/DataContext";
import { formatCompactUSD, formatUSD } from "../lib/format";
import type { CostRange } from "../types";

export function PackageUncertainty() {
  const catalog = useCatalog();
  const band = catalog.costModel?.uncertainty ?? null;
  const [tornado, setTornado] = useState(true);
  if (!band?.gross) return null;
  const envelope = band.envelope_usd ?? catalog.budgetTotal;
  const over = band.gross.p10 > envelope;
  return (
    <section className="card" data-testid="package-uncertainty">
      <h2>Funded package, gross escalated cost</h2>
      <p>
        P10 {formatCompactUSD(band.gross.p10)}, P50 {formatCompactUSD(band.gross.p50)}, P90 {formatCompactUSD(band.gross.p90)} against the {formatUSD(envelope)} envelope.
        {band.point_gross != null ? ` The point estimate of the same package is ${formatCompactUSD(band.point_gross)}.` : ""}
      </p>
      {over ? (
        <p className="callout">
          The low end is already above the envelope
          {band.draws ? `, so this package is over in all ${band.draws.toLocaleString("en-US")} draws` : ""}. Six study lines are charged at an earlier, larger published budget, and escalation then pushes that full package over the line.
        </p>
      ) : null}
      {band.net ? (
        <p>
          Net to the city: P10 {formatCompactUSD(band.net.p10)}, P50 {formatCompactUSD(band.net.p50)}, P90 {formatCompactUSD(band.net.p90)}.
          {band.point_net != null ? ` Point estimate ${formatCompactUSD(band.point_net)}.` : ""}
        </p>
      ) : null}
      {band.gross_fy27_only ? (
        <p className="muted">
          The same projects, escalated from the FY27 appropriations only, are P10 {formatCompactUSD(band.gross_fy27_only.p10)}, P50 {formatCompactUSD(band.gross_fy27_only.p50)}, P90 {formatCompactUSD(band.gross_fy27_only.p90)}.
          {band.gross_fy27_only.p90 < envelope ? " That band stays under the envelope. The overrun is the restored study budgets plus escalation, not a larger FY27 appropriation." : ""}
        </p>
      ) : null}
      <BandTrack range={band.gross} mark={envelope} />
      {tornado ? (
        <img
          className="equity-map"
          src="/data/cost_model_charts/tornado.svg"
          alt="Tornado chart of the five funded projects with the widest net-cost range"
          onError={() => setTornado(false)}
        />
      ) : null}
      {band.method ? <p className="muted">{band.method}</p> : null}
    </section>
  );
}

function BandTrack({ range, mark }: { range: CostRange; mark: number }) {
  const min = Math.min(range.p10, mark);
  const max = Math.max(range.p90, mark);
  const span = Math.max(max - min, 1);
  const left = ((range.p10 - min) / span) * 100;
  const width = ((range.p90 - range.p10) / span) * 100;
  const mid = ((range.p50 - min) / span) * 100;
  const line = ((mark - min) / span) * 100;
  return (
    <div className="range" role="img" aria-label={`Gross escalated cost from ${formatUSD(range.p10)} to ${formatUSD(range.p90)}. Envelope ${formatUSD(mark)}.`}>
      <div className="range-track">
        <span className="range-band" style={{ left: `${left}%`, width: `${width}%` }} />
        <span className="range-mark" style={{ left: `${mid}%` }} />
        <span className="range-mark" style={{ left: `${line}%`, background: "#8f2d2d" }} />
      </div>
      <div className="range-labels">
        <span>P10 {formatCompactUSD(range.p10)}</span>
        <span>Envelope {formatCompactUSD(mark)}</span>
        <span>P90 {formatCompactUSD(range.p90)}</span>
      </div>
    </div>
  );
}
