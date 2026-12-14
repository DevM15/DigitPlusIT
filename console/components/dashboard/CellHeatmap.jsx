"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ZoomIn, ZoomOut, RotateCcw } from "lucide-react";
import { HEATMAP_STATES, slotToUtcLabel } from "@/lib/heatmap";

const BASE_CELL_W = 2;
const BASE_ROW_H = 3;
const LABEL_W = 84;
const HEADER_H = 24;

export default function CellHeatmap({
  heatmap,
  datasetStart,
  selectedCell,
  onSelectCell,
}) {
  const canvasRef = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [hoverInfo, setHoverInfo] = useState(null);

  const entries = useMemo(() => {
    if (!heatmap || typeof heatmap !== "object") return [];
    return Object.entries(heatmap).sort(([a], [b]) => a.localeCompare(b));
  }, [heatmap]);

  const maxSlots = useMemo(() => {
    let m = 576;
    for (const [, row] of entries) {
      if (typeof row === "string" && row.length > m) m = row.length;
    }
    return m;
  }, [entries]);

  const cellW = BASE_CELL_W * zoom;
  const rowH = BASE_ROW_H * zoom;
  const canvasW = LABEL_W + maxSlots * cellW;
  const canvasH = HEADER_H + entries.length * rowH;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || entries.length === 0) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, canvasW, canvasH);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvasW, canvasH);

    // Time axis header (every 6 hours = 72 slots)
    ctx.fillStyle = "#475569";
    ctx.font = "10px monospace";
    for (let s = 0; s < maxSlots; s += 72) {
      const x = LABEL_W + s * cellW;
      const hr = Math.floor((s * 5) / 60);
      const day = Math.floor(hr / 24) + 1;
      const hh = String(hr % 24).padStart(2, "0");
      ctx.fillText(`D${day} ${hh}:00`, x + 2, 15);
      ctx.strokeStyle = "#e2e8f0";
      ctx.beginPath();
      ctx.moveTo(x, HEADER_H);
      ctx.lineTo(x, canvasH);
      ctx.stroke();
    }

    // Draw rows
    for (let r = 0; r < entries.length; r++) {
      const [cellId, seq] = entries[r];
      const y = HEADER_H + r * rowH;
      const isSelected = selectedCell === cellId;

      if (isSelected) {
        ctx.fillStyle = "#e0f2fe";
        ctx.fillRect(0, y, canvasW, rowH);
      }

      // Draw Y-axis label every N rows so it never crowds
      const labelStep = zoom >= 3 ? 1 : zoom >= 2 ? 4 : 10;
      if (r % labelStep === 0 || isSelected) {
        ctx.fillStyle = isSelected ? "#0369a1" : "#475569";
        ctx.font = isSelected ? "bold 10px monospace" : "9px monospace";
        ctx.fillText(cellId, 4, y + Math.max(rowH, 8) - 1);
      }

      if (typeof seq !== "string") continue;
      for (let s = 0; s < seq.length; s++) {
        const code = Number(seq[s]);
        const state = HEATMAP_STATES[code] || HEATMAP_STATES[2];
        ctx.fillStyle = state.color;
        ctx.fillRect(LABEL_W + s * cellW, y, Math.max(1, cellW), Math.max(1, rowH - (zoom > 1 ? 0.5 : 0)));
      }
    }
  }, [entries, maxSlots, cellW, rowH, canvasW, canvasH, zoom, selectedCell]);

  const handleMouseMove = (e) => {
    const canvas = canvasRef.current;
    if (!canvas || entries.length === 0) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const rowIdx = Math.floor((y - HEADER_H) / rowH);
    const slotIdx = Math.floor((x - LABEL_W) / cellW);

    if (rowIdx >= 0 && rowIdx < entries.length && slotIdx >= 0 && slotIdx < maxSlots) {
      const [cellId, seq] = entries[rowIdx];
      const siteId = cellId.includes("-") ? cellId.rsplit?.("-", 1)?.[0] || cellId.slice(0, cellId.lastIndexOf("-")) : cellId;
      const code = typeof seq === "string" && slotIdx < seq.length ? Number(seq[slotIdx]) : 2;
      const state = HEATMAP_STATES[code] || HEATMAP_STATES[2];
      setHoverInfo({
        cellId,
        siteId,
        slotIdx,
        tsLabel: slotToUtcLabel(slotIdx, datasetStart),
        stateLabel: state.label,
        stateColor: state.color,
      });
    } else {
      setHoverInfo(null);
    }
  };

  const handleClick = (e) => {
    const canvas = canvasRef.current;
    if (!canvas || entries.length === 0) return;
    const rect = canvas.getBoundingClientRect();
    const y = e.clientY - rect.top;
    const rowIdx = Math.floor((y - HEADER_H) / rowH);
    if (rowIdx >= 0 && rowIdx < entries.length) {
      const [cellId] = entries[rowIdx];
      onSelectCell?.(cellId === selectedCell ? null : cellId);
    }
  };

  return (
    <section className="rounded border border-slate-200 bg-white">
      <div className="flex flex-col gap-3 border-b border-slate-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Cell-by-Time Availability &amp; State Heatmap
          </h2>
          <p className="text-xs text-slate-500">
            {entries.length} cells × {maxSlots} 5-minute slots (48 hours)
            {selectedCell ? ` · Selected: ${selectedCell}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Legend */}
          <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-700" aria-label="Heatmap state legend">
            {Object.entries(HEATMAP_STATES).map(([code, st]) => (
              <span key={code} className="inline-flex items-center gap-1">
                <span
                  className="inline-block h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: st.color }}
                  aria-hidden="true"
                />
                {st.label}
              </span>
            ))}
          </div>

          {/* Zoom Controls */}
          <div className="inline-flex items-center gap-1 rounded border border-slate-300 bg-slate-50 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(1, z - 1))}
              disabled={zoom <= 1}
              aria-label="Zoom out heatmap"
              className="rounded p-1 text-slate-700 hover:bg-slate-200 disabled:opacity-40"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-1.5 font-mono text-[11px] text-slate-700">{zoom}x</span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(4, z + 1))}
              disabled={zoom >= 4}
              aria-label="Zoom in heatmap"
              className="rounded p-1 text-slate-700 hover:bg-slate-200 disabled:opacity-40"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setZoom(1);
                onSelectCell?.(null);
              }}
              aria-label="Reset heatmap zoom and selection"
              className="rounded p-1 text-slate-700 hover:bg-slate-200"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Hover status bar */}
      <div className="flex min-h-8 items-center justify-between border-b border-slate-100 bg-slate-50 px-4 py-1.5 text-xs text-slate-700">
        {hoverInfo ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-mono font-semibold text-slate-900">{hoverInfo.cellId}</span>
            <span>Site: <span className="font-mono">{hoverInfo.siteId}</span></span>
            <span className="font-mono">{hoverInfo.tsLabel}</span>
            <span className="inline-flex items-center gap-1 font-medium">
              <span
                className="inline-block h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: hoverInfo.stateColor }}
              />
              {hoverInfo.stateLabel}
            </span>
          </div>
        ) : (
          <span className="text-slate-500">
            Hover over the heatmap to inspect cell, timestamp, and state. Click a row to select.
          </span>
        )}
      </div>

      {entries.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No heatmap data available.
        </div>
      ) : (
        <div className="max-h-[480px] overflow-auto p-2">
          <canvas
            ref={canvasRef}
            width={canvasW}
            height={canvasH}
            onMouseMove={handleMouseMove}
            onMouseLeave={() => setHoverInfo(null)}
            onClick={handleClick}
            className="cursor-crosshair"
          />
        </div>
      )}
    </section>
  );
}
