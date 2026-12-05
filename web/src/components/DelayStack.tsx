import type { DelaySlice } from "../types";
import { formatUSD } from "../lib/format";
import { sliceTone } from "../lib/costModel";

export function DelayStack({ slices }: { slices: DelaySlice[] }) {
  const total = slices.reduce((sum, slice) => sum + slice.usd, 0) || 1;
  return (
    <div
      className="delay-stack"
      role="img"
      aria-label={slices.map((slice) => `${slice.label} ${formatUSD(slice.usd)}`).join(", ")}
    >
      {slices.map((slice) => (
        <span
          key={slice.label}
          className={`delay-${sliceTone(slice.label)} ${slice.is_simulated ? "is-sim" : ""}`}
          style={{ width: `${(slice.usd / total) * 100}%` }}
          title={`${slice.label}: ${formatUSD(slice.usd)}${slice.is_simulated ? " (simulated)" : ""}`}
        />
      ))}
    </div>
  );
}

export function DelayLegend() {
  return (
    <ul className="budget-legend">
      <li><i className="delay-escalation" /> City share of escalation</li>
      <li><i className="delay-repair" /> Repair work orders <span className="badge sim-data">Simulated data</span></li>
      <li><i className="delay-energy" /> Energy premium</li>
      <li><i className="delay-berdo" /> BERDO payments</li>
    </ul>
  );
}
