import "@google/model-viewer";
import { createElement, useEffect, useState } from "react";
import { outputUrl } from "../lib/paths";
import type { ArchProject } from "../types";

const LABEL = "Concept massing, for planning only, requires architect review.";

export function MassingPanel({ project, embedded = false }: { project: ArchProject; embedded?: boolean }) {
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

  const shell = embedded ? "div" : "section";
  const shellClass = embedded ? "model-stage" : "card massing";

  if (!glb && !still && walkthrough && walkOk === null) {
    return createElement(
      shell,
      { className: shellClass, "data-testid": "massing-panel" },
      embedded ? null : <h2>Concept massing</h2>,
      <p className="callout">{LABEL}</p>,
      <p className="muted">Loading the walkthrough…</p>,
    );
  }
  if (glb && glbOk === null) {
    return createElement(
      shell,
      { className: shellClass, "data-testid": "massing-panel" },
      embedded ? null : <h2>Concept massing</h2>,
      <p className="callout">{LABEL}</p>,
      <p className="muted">Loading the model…</p>,
    );
  }
  if (!glbOk && !still && !walkOk) {
    if (embedded) return <p className="model-note">No concept model has been published for this project.</p>;
    return null;
  }

  return createElement(
    shell,
    { className: shellClass, "data-testid": "massing-panel" },
    embedded ? <p className="model-label">Concept model</p> : <h2>Concept massing</h2>,
    <p className="callout">{LABEL}</p>,
    glbOk && glb
      ? createElement("model-viewer", {
          src: glb,
          alt: LABEL,
          poster: still ?? undefined,
          "camera-controls": true,
          "auto-rotate": true,
          "camera-orbit": "35deg 58deg auto",
          "min-camera-orbit": "auto 15deg 70%",
          "max-camera-orbit": "auto 88deg 180%",
          "min-field-of-view": "16deg",
          "max-field-of-view": "45deg",
          className: "massing-viewer",
        })
      : still
        ? <img className="massing-still" src={still} alt={LABEL} />
        : null,
    walkOk && walkthrough ? (
      <video className="massing-still walkthrough" src={walkthrough} controls playsInline aria-label="Walkthrough of the concept massing" />
    ) : null,
    cutaway ? (
      <figure className="massing-cutaway">
        <img src={cutaway} alt="Cutaway of the concept massing" />
        <figcaption>Cutaway</figcaption>
      </figure>
    ) : null,
  );
}
