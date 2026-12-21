"use client";

import React, { useEffect, useRef, useState } from "react";
import { X, Undo2, Check, Trash2 } from "lucide-react";
import type { CameraConfig } from "@/lib/types";
import { api, getStreamUrl } from "@/lib/api";

interface Props {
  camera: CameraConfig | null;
  onClose: () => void;
  onSaved: () => void;
}

export function RoiStudio({ camera, onClose, onSaved }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [points, setPoints] = useState<number[][]>([]);
  const [zoneName, setZoneName] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    if (points.length === 0) return;

    ctx.strokeStyle = "#10b981";
    ctx.fillStyle = "rgba(16, 185, 129, 0.20)";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    points.forEach(([nx, ny], idx) => {
      const px = nx * w;
      const py = ny * h;
      if (idx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    if (points.length >= 3) ctx.closePath();
    ctx.fill();
    ctx.stroke();

    points.forEach(([nx, ny], idx) => {
      ctx.fillStyle = idx === 0 ? "#f59e0b" : "#10b981";
      ctx.beginPath();
      ctx.arc(nx * w, ny * h, 5, 0, Math.PI * 2);
      ctx.fill();
    });
  }, [points]);

  if (!camera) return null;

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    setPoints((prev) => [...prev, [Number(nx.toFixed(4)), Number(ny.toFixed(4))]]);
  };

  const handleSave = async () => {
    if (points.length < 3) return;
    setSaving(true);
    try {
      const name = zoneName.trim() || `Zone ${(camera.rois?.length || 0) + 1}`;
      await api.addRoi(camera.id, name, points);
      setPoints([]);
      setZoneName("");
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteRoi = async (roiId: string) => {
    await api.deleteRoi(camera.id, roiId);
    onSaved();
  };

  const handleClearAll = async () => {
    await api.clearRois(camera.id);
    onSaved();
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-white border border-slate-200 rounded-2xl max-w-5xl w-full max-h-[92vh] overflow-y-auto p-6 space-y-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 pb-3">
          <div>
            <h3 className="text-base font-bold text-slate-900">ROI &amp; Lane Studio — {camera.name}</h3>
            <p className="text-xs text-slate-500">
              Click on the live feed to place polygon vertices (min 3 points). Name zones <code className="text-emerald-700 font-semibold">IN</code> or <code className="text-amber-700 font-semibold">OUT</code> for 2-lane counting.
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-xl bg-slate-100 text-slate-600 hover:text-slate-900">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="relative w-full aspect-video bg-slate-900 rounded-xl overflow-hidden border border-slate-200">
          <img src={getStreamUrl(camera.id)} alt={camera.name} className="w-full h-full object-fill select-none" />
          <canvas
            ref={canvasRef}
            width={960}
            height={540}
            onClick={handleCanvasClick}
            className="absolute inset-0 w-full h-full cursor-crosshair"
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={zoneName}
            onChange={(e) => setZoneName(e.target.value)}
            placeholder="Zone Name (e.g. Gate, IN, OUT, No Parking)"
            className="flex-1 min-w-[220px] bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <button
            type="button"
            onClick={() => setPoints((p) => p.slice(0, -1))}
            disabled={points.length === 0}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-100 text-slate-700 border border-slate-200 text-xs font-semibold disabled:opacity-40"
          >
            <Undo2 className="w-4 h-4" /> Undo Point
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={points.length < 3 || saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-40 shadow-sm"
          >
            <Check className="w-4 h-4" /> {saving ? "Saving..." : `Save Polygon (${points.length} pts)`}
          </button>
        </div>

        <div className="pt-3 border-t border-slate-200">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-slate-700">Active ROI Zones ({camera.rois?.length || 0})</span>
            {(camera.rois?.length || 0) > 0 && (
              <button onClick={handleClearAll} className="text-xs text-rose-600 font-medium hover:underline">
                Clear All Zones
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {(camera.rois || []).map((r) => (
              <span
                key={r.id}
                className="inline-flex items-center gap-2 bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium px-3 py-1 rounded-full"
              >
                {r.name} ({r.points.length} pts)
                <button onClick={() => handleDeleteRoi(r.id)} className="text-rose-600 hover:text-rose-700">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </span>
            ))}
            {(!camera.rois || camera.rois.length === 0) && (
              <span className="text-xs text-slate-500">No ROI zones configured (running Full Frame).</span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
