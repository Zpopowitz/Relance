import "@google/model-viewer";
import { createElement, useEffect, useState } from "react";
import { outputUrl } from "../lib/paths";
import type { ArchProject } from "../types";

const LABEL = "Concept massing, for planning only, requires architect review.";

function lockModelZoom(node: HTMLElement) {
  const viewer = node as HTMLElement & {
    getCameraOrbit?: () => { radius: number };
    minCameraOrbit?: string;
    maxCameraOrbit?: string;
  };
  if (node.dataset.zoomLocked === "1" || !viewer.getCameraOrbit) return;
  const radius = viewer.getCameraOrbit().radius;
  if (!(radius > 0) || !Number.isFinite(radius)) return;
  viewer.minCameraOrbit = `auto auto ${(radius / 4).toFixed(4)}m`;
  viewer.maxCameraOrbit = `auto auto ${(radius * 2).toFixed(4)}m`;
  node.dataset.zoomLocked = "1";
}

export function MassingPanel({ project }: { project: ArchProject }) {
  const glb = outputUrl(project.model_glb);
  const still = outputUrl(project.render);
  const cutaway = outputUrl(project.render_cutaway);
  const walkthrough = outputUrl(project.walkthrough);
  const [glbOk, setGlbOk] = useState<boolean | null>(glb ? null : false);
  const [walkOk, setWalkOk] = useState<boolean | null>(walkthrough ? null : false);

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

  useEffect(() => {
    if (!walkthrough) {
      setWalkOk(false);
      return;
    }
    setWalkOk(null);
    let cancel = false;
    fetch(walkthrough, { method: "GET", headers: { Range: "bytes=0-15" } })
      .then((response) => {
        const type = response.headers.get("content-type") ?? "";
        if (!cancel) setWalkOk(response.ok && type.includes("video"));
      })
      .catch(() => {
        if (!cancel) setWalkOk(false);
      });
    return () => {
      cancel = true;
    };
  }, [walkthrough]);

  if (!glb && !still && !walkthrough) return null;
  if (!glb && !still && walkthrough && walkOk === null) {
    return (
      <section className="card massing" data-testid="massing-panel">
        <h2>Concept massing</h2>
        <p className="callout">{LABEL}</p>
        <p className="muted">Loading the walkthrough…</p>
      </section>
    );
  }
  if (glb && glbOk === null) {
    return (
      <section className="card massing" data-testid="massing-panel">
        <h2>Concept massing</h2>
        <p className="callout">{LABEL}</p>
        <p className="muted">Loading the model…</p>
      </section>
    );
  }
  if (!glbOk && !still && !walkOk) return null;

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
            "touch-action": "none",
            className: "massing-viewer",
            ref: (node: HTMLElement | null) => {
              if (!node || node.dataset.zoomBound === "1") return;
              node.dataset.zoomBound = "1";
              node.addEventListener("load", () => lockModelZoom(node));
              queueMicrotask(() => lockModelZoom(node));
            },
          })
        : still
          ? <img className="massing-still" src={still} alt={LABEL} />
          : null}
      {walkOk && walkthrough ? (
        <video className="massing-still" src={walkthrough} controls playsInline aria-label="Walkthrough of the concept massing" />
      ) : null}
      {cutaway ? (
        <figure className="massing-cutaway">
          <img src={cutaway} alt="Cutaway of the concept massing" />
          <figcaption>Cutaway</figcaption>
        </figure>
      ) : null}
    </section>
  );
}
