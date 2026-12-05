import { useEffect, useState } from "react";
import { useOptionalJson } from "../lib/useOptionalJson";
import { asRecord, str } from "../lib/coerce";

interface EquityView {
  summary: string;
  rows: { label: string; value: string }[];
}

export function EquityPage() {
  const data = useOptionalJson("/data/enrichment/equity_distribution.json", parseEquity);
  const [mapOk, setMapOk] = useState(false);
  useEffect(() => {
    let cancel = false;
    fetch("/data/enrichment/equity_map.svg", { cache: "no-store" })
      .then((response) => {
        const type = response.headers.get("content-type") ?? "";
        if (!cancel) setMapOk(response.ok && !type.includes("text/html") && !type.includes("json"));
      })
      .catch(() => {
        if (!cancel) setMapOk(false);
      });
    return () => {
      cancel = true;
    };
  }, []);
  if (data === undefined) return <p className="muted">Loading equity…</p>;
  if (!data && !mapOk) {
    return (
      <div data-testid="page-equity">
        <h1>Equity</h1>
        <p className="lede">output/enrichment/equity_distribution.json and equity_map.svg have not been published.</p>
      </div>
    );
  }
  return (
    <div data-testid="page-equity">
      <header className="page-head">
        <div>
          <h1>Equity</h1>
          <p className="lede">{data?.summary || "Who would bear a delay. This page does not change the risk score."}</p>
        </div>
      </header>
      {mapOk ? (
        <section className="card">
          <h2>Map</h2>
          <img className="equity-map" src="/data/enrichment/equity_map.svg" alt="Equity map" />
        </section>
      ) : null}
      {data && data.rows.length ? (
        <section className="card">
          <h2>Distribution</h2>
          <table className="data-table">
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  <td>{row.value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </div>
  );
}

function parseEquity(raw: unknown): EquityView | null {
  const doc = asRecord(raw);
  if (!doc && !Array.isArray(raw)) return null;
  const summary = str(doc?.summary ?? doc?.note ?? doc?.caption);
  const list = Array.isArray(raw) ? raw : Array.isArray(doc?.groups) ? doc.groups : Array.isArray(doc?.rows) ? doc.rows : Array.isArray(doc?.bins) ? doc.bins : [];
  const rows = list.flatMap((item) => {
    const row = asRecord(item);
    if (!row) return [];
    const label = str(row.label ?? row.name ?? row.group ?? row.bin);
    const value = str(row.value ?? row.share ?? row.count ?? row.projects);
    if (!label) return [];
    return [{ label, value: value || "—" }];
  });
  if (!summary && !rows.length) return null;
  return { summary, rows };
}
