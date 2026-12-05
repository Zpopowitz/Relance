import { useEffect, useRef, useState } from "react";
import type { ArchSheet } from "../types";
import { outputUrl } from "../lib/paths";

export function SheetViewer({ sheets, pdfPath }: { sheets: ArchSheet[]; pdfPath: string | null }) {
  const [index, setIndex] = useState(0);
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [failed, setFailed] = useState(false);
  const [fullSize, setFullSize] = useState(false);
  const viewportRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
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
      setScale((current) => Math.min(6, Math.max(0.4, current * factor)));
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [src]);

  if (!sheet || !src) {
    return <p className="muted">No plan sheets have been published for this project.</p>;
  }

  return (
    <div className="sheet-viewer">
      <ul className="sheet-thumbs">
        {sheets.map((item, itemIndex) => {
          const thumb = outputUrl(item.svg_path);
          return (
            <li key={`${item.sheet_number}-${item.svg_path}`}>
              <button
                type="button"
                aria-current={itemIndex === index}
                className={itemIndex === index ? "is-active" : ""}
                onClick={() => {
                  setIndex(itemIndex);
                  setFullSize(true);
                }}
              >
                {thumb ? <img src={thumb} alt="" /> : null}
                <span className="num">{item.sheet_number}</span>
                <span>{item.title}</span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="sheet-toolbar">
        <div className="sheet-actions">
          <button type="button" onClick={() => setScale((current) => Math.min(6, current * 1.15))} aria-label="Zoom in">
            +
          </button>
          <button type="button" onClick={() => setScale((current) => Math.max(0.4, current / 1.15))} aria-label="Zoom out">
            −
          </button>
          <button
            type="button"
            onClick={() => {
              setScale(1);
              setOffset({ x: 0, y: 0 });
            }}
          >
            Reset
          </button>
          {pdfUrl ? (
            <a className="text-button" href={pdfUrl} download>
              Download plan set PDF
            </a>
          ) : (
            <span className="muted">Plan-set PDF has not been published.</span>
          )}
        </div>
      </div>
      <p className="sheet-help">Choose a sheet. Scroll to zoom. Drag to pan.</p>
      {fullSize ? (
        <>
          <button type="button" className="sheet-backdrop" aria-label="Close sheet" onClick={() => setFullSize(false)} />
          <button type="button" className="sheet-close" onClick={() => setFullSize(false)}>
            Close
          </button>
        </>
      ) : null}
      <div
        className={fullSize ? "sheet-viewport is-full" : "sheet-viewport"}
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
    </div>
  );
}
