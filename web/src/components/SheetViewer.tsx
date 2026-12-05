import { useEffect, useRef, useState } from "react";
import type { ArchSheet } from "../types";
import { outputUrl } from "../lib/paths";

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 4;
const PAN_PAD = 72;

function clampZoom(value: number) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value));
}

export function SheetViewer({ sheets, pdfPath }: { sheets: ArchSheet[]; pdfPath: string | null }) {
  const [index, setIndex] = useState(0);
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [failed, setFailed] = useState(false);
  const [fullSize, setFullSize] = useState(false);
  const viewportRef = useRef<HTMLDivElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const scaleRef = useRef(1);
  const offsetRef = useRef({ x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const pinch = useRef<{ distance: number; scale: number } | null>(null);
  const sheet = sheets[index] ?? sheets[0];
  const src = sheet ? outputUrl(sheet.svg_path) : null;
  const pdfUrl = outputUrl(pdfPath);

  function clampOffset(next: { x: number; y: number }, zoom: number) {
    const node = viewportRef.current;
    const image = imageRef.current;
    if (!node) return next;
    const width = (image?.clientWidth ?? 0) * zoom;
    const height = (image?.clientHeight ?? 0) * zoom;
    const limitX = Math.max(0, node.clientWidth / 2 + width / 2 - PAN_PAD);
    const limitY = Math.max(0, node.clientHeight / 2 + height / 2 - PAN_PAD);
    return {
      x: Math.min(limitX, Math.max(-limitX, next.x)),
      y: Math.min(limitY, Math.max(-limitY, next.y)),
    };
  }

  function commitZoom(next: number) {
    const clamped = clampZoom(next);
    scaleRef.current = clamped;
    setScale(clamped);
  }

  function commitOffset(next: { x: number; y: number }, zoom = scaleRef.current) {
    const clamped = clampOffset(next, zoom);
    offsetRef.current = clamped;
    setOffset((current) => (current.x === clamped.x && current.y === clamped.y ? current : clamped));
  }

  useEffect(() => {
    scaleRef.current = 1;
    offsetRef.current = { x: 0, y: 0 };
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
      commitZoom(scaleRef.current * factor);
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [src, fullSize]);

  useEffect(() => {
    commitOffset(offsetRef.current, scale);
  }, [scale, fullSize, src]);

  if (!sheet || !src) {
    return <p className="muted">No plan sheets have been published for this project.</p>;
  }

  const atMax = scale >= MAX_ZOOM - 0.001;
  const atMin = scale <= MIN_ZOOM + 0.001;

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
          <button type="button" onClick={() => commitZoom(scaleRef.current * 1.15)} aria-label="Zoom in" disabled={atMax}>
            +
          </button>
          <button type="button" onClick={() => commitZoom(scaleRef.current / 1.15)} aria-label="Zoom out" disabled={atMin}>
            −
          </button>
          <button
            type="button"
            onClick={() => {
              scaleRef.current = 1;
              offsetRef.current = { x: 0, y: 0 };
              setScale(1);
              setOffset({ x: 0, y: 0 });
            }}
          >
            Reset
          </button>
          <span className="fine num" data-testid="sheet-zoom">{scale.toFixed(1)}×</span>
          {pdfUrl ? (
            <a className="text-button" href={pdfUrl} download>
              Download plan set PDF
            </a>
          ) : (
            <span className="muted">Plan-set PDF has not been published.</span>
          )}
        </div>
      </div>
      <p className="sheet-help">Choose a sheet. Scroll or pinch to zoom, from 0.5× to 4×. Drag to pan.</p>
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
          pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          event.currentTarget.setPointerCapture(event.pointerId);
          if (pointers.current.size >= 2) {
            drag.current = null;
            const pts = [...pointers.current.values()];
            pinch.current = {
              distance: Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y),
              scale: scaleRef.current,
            };
            return;
          }
          drag.current = { x: event.clientX, y: event.clientY, ox: offsetRef.current.x, oy: offsetRef.current.y };
        }}
        onPointerMove={(event) => {
          if (!pointers.current.has(event.pointerId)) return;
          pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          if (pointers.current.size >= 2 && pinch.current && pinch.current.distance > 0) {
            const pts = [...pointers.current.values()];
            const distance = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
            commitZoom(pinch.current.scale * (distance / pinch.current.distance));
            return;
          }
          if (!drag.current) return;
          commitOffset({
            x: drag.current.ox + event.clientX - drag.current.x,
            y: drag.current.oy + event.clientY - drag.current.y,
          });
        }}
        onPointerUp={(event) => {
          pointers.current.delete(event.pointerId);
          if (pointers.current.size < 2) pinch.current = null;
          if (pointers.current.size === 0) drag.current = null;
        }}
        onPointerCancel={(event) => {
          pointers.current.delete(event.pointerId);
          pinch.current = null;
          drag.current = null;
        }}
      >
        {failed ? (
          <p className="muted">Could not load {sheet.svg_path}.</p>
        ) : (
          <img
            ref={imageRef}
            src={src}
            alt={`${sheet.sheet_number} ${sheet.title}`}
            draggable={false}
            onError={() => setFailed(true)}
            onLoad={() => commitOffset(offsetRef.current)}
            style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${scale})` }}
          />
        )}
      </div>
    </div>
  );
}
