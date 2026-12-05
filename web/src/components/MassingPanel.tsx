import "@google/model-viewer";
import { createElement, useEffect, useState } from "react";
import { outputUrl } from "../lib/paths";
import type { ArchProject } from "../types";

const LABEL = "Concept massing, for planning only, requires architect review.";

export function MassingPanel({ project }: { project: ArchProject }) {
  const glb = outputUrl(project.model_glb);
  const still = outputUrl(project.render);
  const cutaway = outputUrl(project.render_cutaway);
  const [glbOk, setGlbOk] = useState<boolean | null>(glb ? null : false);

  useEffect(() => {
    if (!glb) {
      setGlbOk(false);
      return;
    }
    let cancel = false;
    setGlbOk(null);
    fetch(glb, { method: "GET", headers: { Range: "bytes=0-15" } })
      .then((response) => {
        const type = response.headers.get("content-type") ?? "";
        const ok = response.ok && !type.includes("text/html");
        if (!cancel) setGlbOk(ok);
      })
      .catch(() => {
        if (!cancel) setGlbOk(false);
      });
    return () => {
      cancel = true;
    };
  }, [glb]);

  if (!glb && !still) return null;
  if (glb && glbOk === null) {
    return (
      <section className="card massing" data-testid="massing-panel">
        <h2>Concept massing</h2>
        <p className="callout">{LABEL}</p>
        <p className="muted">Loading the model…</p>
      </section>
    );
  }
  if (!glbOk && !still) return null;

  return (
    <section className="card massing" data-testid="massing-panel">
      <h2>Concept massing</h2>
      <p className="callout">{LABEL}</p>
      {glbOk && glb
        ? createElement("model-viewer", {
            src: glb,
            alt: LABEL,
            poster: still ?? undefined,
            "camera-controls": true,
            "auto-rotate": true,
            className: "massing-viewer",
          })
        : still
          ? <img className="massing-still" src={still} alt={LABEL} />
          : null}
      {cutaway ? (
        <figure className="massing-cutaway">
          <img src={cutaway} alt="Cutaway of the concept massing" />
          <figcaption>Cutaway</figcaption>
        </figure>
      ) : null}
    </section>
  );
}
