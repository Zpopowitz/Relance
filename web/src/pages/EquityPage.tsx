import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, num, str } from "../lib/coerce";
import { formatCompactUSD, formatUSD } from "../lib/format";

interface EquityRow {
  group: string;
  funded_usd: number;
  deferred_usd: number;
  funded_share_pct: number | null;
  deferred_share_pct: number | null;
  project_count: number | null;
  students: number | null;
  funded_usd_per_student: number | null;
  mean_risk_score: number | null;
}

interface EquityFile {
  method: string;
  headlines: string[];
  groups: { name: string; rows: EquityRow[] }[];
}

const GROUP_TITLES: Record<string, string> = {
  high_needs_quartile: "High-needs quartile",
  child_poverty_quartile: "Child-poverty quartile",
  neighborhood: "Neighborhood",
  flood_exposure: "Flood exposure",
};

export function EquityPage() {
  const data = useOptionalJson("/data/enrichment/equity_distribution.json", parseEquity);
  const [mapOk, setMapOk] = useState(false);
  const [barsOk, setBarsOk] = useState(false);
  useEffect(() => {
    let cancel = false;
    const check = (url: string, set: (ok: boolean) => void) => {
      fetch(url, { cache: "no-store" })
        .then((response) => {
          const type = response.headers.get("content-type") ?? "";
          if (!cancel) set(response.ok && type.includes("image"));
        })
        .catch(() => {
          if (!cancel) set(false);
        });
    };
    check("/data/enrichment/equity_map.svg", setMapOk);
    check("/data/enrichment/equity_bars.svg", setBarsOk);
    return () => {
      cancel = true;
    };
  }, []);

  if (data === undefined) return <p className="muted">Loading equity…</p>;
  if (!data && !mapOk && !barsOk) {
    return (
      <div data-testid="page-equity">
        <h1>Equity</h1>
        <p className="lede">output/enrichment/equity_distribution.json has not been published.</p>
      </div>
    );
  }

  const highNeeds = data?.groups.find((group) => group.name === "high_needs_quartile")?.rows ?? [];
  const highest = highNeeds.find((row) => /q4|highest/i.test(row.group));
  const lowest = highNeeds.find((row) => /q1|lowest/i.test(row.group));

  return (
    <div data-testid="page-equity">
      <header className="page-head">
        <div>
          <h1>Equity</h1>
          <p className="lede">
            {highest && lowest
              ? `Schools in the highest-need quartile get ${highest.funded_share_pct?.toFixed(1)}% of funded dollars (${formatCompactUSD(highest.funded_usd)}), ${speakPerStudent(highest.funded_usd_per_student)} per student versus ${speakPerStudent(lowest.funded_usd_per_student)} in the lowest-need quartile.`
              : "Who would bear a delay. Figures are read from the equity file, not added up again here."}
          </p>
        </div>
      </header>
      {data?.method ? <p className="muted">{data.method}</p> : null}
      {data?.headlines.length ? (
        <ol className="equity-headlines">
          {data.headlines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ol>
      ) : null}
      <div className="split">
        {mapOk ? (
          <section className="card">
            <h2>Map</h2>
            <img className="equity-map" src="/data/enrichment/equity_map.svg" alt="Equity map of funded dollars" />
          </section>
        ) : null}
        {barsOk ? (
          <section className="card">
            <h2>High-needs bars</h2>
            <img className="equity-map" src="/data/enrichment/equity_bars.svg" alt="Funded dollars by high-needs quartile" />
          </section>
        ) : null}
      </div>
      {data?.groups.map((group) => (
        <section className="card" key={group.name}>
          <h2>{GROUP_TITLES[group.name] ?? group.name}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Group</th>
                  <th scope="col" className="num">Funded</th>
                  <th scope="col" className="num">Share</th>
                  <th scope="col" className="num">Deferred</th>
                  <th scope="col" className="num">Per student</th>
                  <th scope="col" className="num">Projects</th>
                </tr>
              </thead>
              <tbody>
                {group.rows.map((row) => (
                  <tr key={row.group}>
                    <td>{row.group}</td>
                    <td className="num">{formatUSD(row.funded_usd)}</td>
                    <td className="num">{row.funded_share_pct == null ? "—" : `${row.funded_share_pct.toFixed(1)}%`}</td>
                    <td className="num">{formatUSD(row.deferred_usd)}</td>
                    <td className="num">{formatPerStudent(row.funded_usd_per_student)}</td>
                    <td className="num">{row.project_count == null ? "—" : row.project_count.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <p>
        <Link to="/data-issues">The 25 data issues</Link>, including the Ruth Batson building join and the bathroom line that sits on Condon alone.
      </p>
    </div>
  );
}

function formatPerStudent(value: number | null): string {
  if (value == null) return "—";
  return formatUSD(value);
}

function speakPerStudent(value: number | null): string {
  if (value == null) return "—";
  return formatUSD(Math.round(value / 100) * 100);
}

function parseEquity(raw: unknown): EquityFile | null {
  const doc = asRecord(raw);
  if (!doc) return null;
  const headlines = Array.isArray(doc.headlines) ? doc.headlines.map((line) => str(line)).filter(Boolean) : [];
  const groupsRaw = asRecord(doc.groups);
  const groups = groupsRaw
    ? Object.entries(groupsRaw).flatMap(([name, value]) => {
        if (!Array.isArray(value)) return [];
        const rows = value.flatMap((item) => {
          const row = asRecord(item);
          if (!row) return [];
          const group = str(row.group ?? row.label);
          if (!group) return [];
          const perStudent = row.funded_usd_per_student;
          return [{
            group,
            funded_usd: num(row.funded_usd),
            deferred_usd: num(row.deferred_usd),
            funded_share_pct: row.funded_share_pct == null ? null : num(row.funded_share_pct),
            deferred_share_pct: row.deferred_share_pct == null ? null : num(row.deferred_share_pct),
            project_count: row.project_count == null ? null : num(row.project_count),
            students: row.students == null ? null : num(row.students),
            funded_usd_per_student: typeof perStudent === "number" ? perStudent : null,
            mean_risk_score: row.mean_risk_score == null ? null : num(row.mean_risk_score),
          }];
        });
        return rows.length ? [{ name, rows }] : [];
      })
    : [];
  if (!headlines.length && !groups.length) return null;
  return { method: str(doc.method), headlines, groups };
}
