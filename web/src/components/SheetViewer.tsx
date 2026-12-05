import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ArchSheet } from "../types";
import { outputUrl } from "../lib/paths";

/** Plan sheets stay between half size and 4×. The wheel and the buttons share this range. */
const MIN_ZOOM = 0.5;
const MAX_ZOOM = 4;

function clampZoom(value: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value));
}

export function SheetViewer({
  sheets,
  pdfPath,
  showList = true,
  selected,
  onSelect,
  framed = false,
  children,
}: {
  sheets: ArchSheet[];
  pdfPath: string | null;
  showList?: boolean;
  selected?: number;
  onSelect?: (index: number) => void;
  framed?: boolean;
  children?: ReactNode;
}) {
  const [internalIndex, setInternalIndex] = useState(0);
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [failed, setFailed] = useState(false);
  const [fullSize, setFullSize] = useState(false);
  const viewportRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const index = onSelect ? Math.min(selected ?? 0, Math.max(sheets.length - 1, 0)) : internalIndex;
  const sheet = sheets[index] ?? sheets[0];
  const src = sheet ? outputUrl(sheet.svg_path) : null;
  const pdfUrl = outputUrl(pdfPath);

  useEffect(() => {
    setScale(1);
    setOffset({ x: 0, y: 0 });
    setFailed(false);
  }, [index, src]);

  useEffect(() => {
    if (!fullSize) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setFullSize(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullSize]);

  useEffect(() => {
    const node = viewportRef.current;
    if (!node) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.08 : 0.92;
      setScale((current) => clampZoom(current * factor));
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [src]);

  function choose(next: number) {
    if (onSelect) onSelect(next);
    else {
      setInternalIndex(next);
      if (!framed) setFullSize(true);
    }
  }

  function fit() {
    setScale(1);
    setOffset({ x: 0, y: 0 });
  }

  if (!sheet || !src) {
    return <p className="muted">No plan sheets have been published for this project.</p>;
  }

  const zoomControls = (
    <div className="sheet-actions">
      <button type="button" onClick={() => setScale((current) => clampZoom(current / 1.15))} aria-label="Zoom out">
        −
      </button>
      <button type="button" onClick={fit}>
        Fit
      </button>
      <button type="button" onClick={() => setScale((current) => clampZoom(current * 1.15))} aria-label="Zoom in">
        +
      </button>
      {!framed && pdfUrl ? (
        <a className="text-button" href={pdfUrl} download>
          Download plan set PDF
        </a>
      ) : null}
      {!framed && !pdfUrl ? <span className="muted">Plan-set PDF has not been published.</span> : null}
    </div>
  );

  const stage = (
    <>
      {framed ? (
        <div className="drawing-toolbar">
          <span>
            {sheet.sheet_number} <b>/</b> {sheet.title}
          </span>
          {zoomControls}
        </div>
      ) : (
        <div className="sheet-toolbar">{zoomControls}</div>
      )}
      {framed ? null : <p className="sheet-help">Choose a sheet. Scroll to zoom. Drag to pan.</p>}
      {!framed && fullSize ? (
        <>
          <button type="button" className="sheet-backdrop" aria-label="Close sheet" onClick={() => setFullSize(false)} />
          <button type="button" className="sheet-close" onClick={() => setFullSize(false)}>
            Close
          </button>
        </>
      ) : null}
      <div className={framed ? "drawing-scroll" : undefined}>
        <div
          className={fullSize && !framed ? "sheet-viewport is-full" : "sheet-viewport"}
          ref={viewportRef}
          onPointerDown={(event) => {
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = { x: event.clientX, y: event.clientY, ox: offset.x, oy: offset.y };
          }}
          onPointerMove={(event) => {
            if (!drag.current) return;
            setOffset({
              x: drag.current.ox + event.clientX - drag.current.x,
              y: drag.current.oy + event.clientY - drag.current.y,
            });
          }}
          onPointerUp={() => {
            drag.current = null;
          }}
          onPointerCancel={() => {
            drag.current = null;
          }}
        >
          {failed ? (
            <p className="muted">Could not load {sheet.svg_path}.</p>
          ) : (
            <img
              src={src}
              alt={`${sheet.sheet_number} ${sheet.title}`}
              draggable={false}
              onError={() => setFailed(true)}
              style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})` }}
            />
          )}
        </div>
        {children}
      </div>
      {framed ? (
        <div className="drawing-footer">
          <span>
            Vector sheet <b>/</b> {Math.round(scale * 100)}%
          </span>
          <span className="footer-links">
            {pdfUrl ? (
              <a href={pdfUrl} download>
                Download plan set
              </a>
            ) : null}
            <a href={src} target="_blank" rel="noopener">
              Open full sheet
            </a>
          </span>
        </div>
      ) : null}
    </>
  );

  return (
    <div className={framed ? "drawing-panel" : "sheet-viewer"}>
      {showList ? (
        <ul className="sheet-thumbs">
          {sheets.map((item, itemIndex) => {
            const thumb = outputUrl(item.svg_path);
            return (
              <li key={`${item.sheet_number}-${item.svg_path}`}>
                <button
                  type="button"
                  aria-current={itemIndex === index}
                  className={itemIndex === index ? "is-active" : ""}
                  onClick={() => choose(itemIndex)}
                >
                  {thumb ? <img src={thumb} alt="" /> : null}
                  <span className="num">{item.sheet_number}</span>
                  <span>{item.title}</span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
      {stage}
    </div>
  );
}
