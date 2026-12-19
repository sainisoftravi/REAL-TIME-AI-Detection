"use client";

import React, { useEffect, useState } from "react";
import { X, ZoomIn, ZoomOut, RotateCcw, Download, CheckCircle, AlertTriangle, Trash2 } from "lucide-react";
import type { DetectionEvent } from "@/lib/types";
import { api } from "@/lib/api";

interface Props {
  event: DetectionEvent | null;
  onClose: () => void;
  onUpdated?: () => void;
  canEdit?: boolean;
}

export function InspectorModal({ event, onClose, onUpdated, canEdit = true }: Props) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });

  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, [event]);

  useEffect(() => {
    if (!event) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [event, onClose]);

  if (!event) return null;

  const badgeColor =
    event.alert_level === "critical"
      ? "bg-rose-50 text-rose-700 border-rose-200"
      : event.alert_level === "warning"
      ? "bg-amber-50 text-amber-700 border-amber-200"
      : "bg-emerald-50 text-emerald-700 border-emerald-200";

  const changeZoom = (delta: number) => {
    setZoom((prev) => {
      const next = Math.max(1, Math.min(6, +(prev + delta).toFixed(2)));
      if (next === 1) setPan({ x: 0, y: 0 });
      return next;
    });
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    changeZoom(e.deltaY < 0 ? 0.25 : -0.25);
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    if (zoom <= 1) return;
    setDragging(true);
    setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return;
    setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
  };

  const stopDrag = () => setDragging(false);

  const setStatus = async (status: "verified" | "false_positive") => {
    if (!event.id) return;
    await api.updateEventStatus(event.id, status);
    onUpdated?.();
    onClose();
  };

  const handleDelete = async () => {
    if (!event.id) return;
    await api.deleteEvent(event.id);
    onUpdated?.();
    onClose();
  };

  const imgStyle: React.CSSProperties = {
    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
    transformOrigin: "center",
    transition: dragging ? "none" : "transform 0.08s ease-out",
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-white border border-slate-200 rounded-2xl max-w-6xl w-full max-h-[92vh] overflow-y-auto p-6 space-y-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-200">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border uppercase ${badgeColor}`}>
                {event.ai_type}
              </span>
              <h3 className="text-lg font-bold text-slate-900">{event.text}</h3>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {event.camera} • {event.zone} • Conf: {event.conf}% • {event.time}
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <div className="flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-xl p-1" title="Scroll wheel or click +/- to zoom, drag image to pan">
              <button type="button" onClick={() => changeZoom(-0.5)} className="p-1.5 text-slate-600 hover:text-slate-900" title="Zoom Out">
                <ZoomOut className="w-4 h-4" />
              </button>
              <span className="text-xs font-mono px-2 text-emerald-700 font-semibold">{Math.round(zoom * 100)}%</span>
              <button type="button" onClick={() => changeZoom(0.5)} className="p-1.5 text-slate-600 hover:text-slate-900" title="Zoom In">
                <ZoomIn className="w-4 h-4" />
              </button>
              <button type="button" onClick={resetView} className="p-1.5 text-slate-500 hover:text-slate-900" title="Reset Zoom">
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>

            {canEdit && event.id && (
              <>
                <button
                  type="button"
                  onClick={() => setStatus("verified")}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-semibold hover:bg-emerald-100"
                >
                  <CheckCircle className="w-3.5 h-3.5" /> Verify
                </button>
                <button
                  type="button"
                  onClick={() => setStatus("false_positive")}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-amber-50 text-amber-700 border border-amber-200 text-xs font-semibold hover:bg-amber-100"
                >
                  <AlertTriangle className="w-3.5 h-3.5" /> False Positive
                </button>
                <button
                  type="button"
                  onClick={handleDelete}
                  className="p-1.5 rounded-xl bg-rose-50 text-rose-600 border border-rose-200 hover:bg-rose-100"
                  title="Delete Event"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </>
            )}

            <button type="button" onClick={onClose} className="p-1.5 rounded-xl bg-slate-100 text-slate-600 hover:text-slate-900">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* 3-Pane Evidence Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-col justify-between">
            <div
              onWheel={handleWheel}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={stopDrag}
              onMouseLeave={stopDrag}
              onDoubleClick={() => (zoom > 1 ? resetView() : changeZoom(1.5))}
              className={`overflow-hidden h-72 flex items-center justify-center rounded-lg bg-slate-900 select-none ${
                zoom > 1 ? (dragging ? "cursor-grabbing" : "cursor-grab") : "cursor-zoom-in"
              }`}
            >
              <img
                src={event.vehicle_url}
                alt="Context Capture"
                draggable={false}
                style={imgStyle}
                className="max-w-full max-h-full object-contain"
              />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-slate-600 font-medium">1. Context Capture (Scroll / Drag)</span>
              <a href={event.vehicle_url} download className="inline-flex items-center gap-1 text-emerald-700 font-semibold hover:underline">
                <Download className="w-3.5 h-3.5" /> Download
              </a>
            </div>
          </div>

          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-col justify-between">
            <div
              onWheel={handleWheel}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={stopDrag}
              onMouseLeave={stopDrag}
              onDoubleClick={() => (zoom > 1 ? resetView() : changeZoom(1.5))}
              className={`overflow-hidden h-72 flex items-center justify-center rounded-lg bg-slate-900 select-none ${
                zoom > 1 ? (dragging ? "cursor-grabbing" : "cursor-grab") : "cursor-zoom-in"
              }`}
            >
              <img
                src={event.plate_url}
                alt="Subject Close-Up"
                draggable={false}
                style={imgStyle}
                className="max-w-full max-h-full object-contain"
              />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-slate-600 font-medium">2. Subject / Plate Close-Up</span>
              <a href={event.plate_url} download className="inline-flex items-center gap-1 text-emerald-700 font-semibold hover:underline">
                <Download className="w-3.5 h-3.5" /> Download
              </a>
            </div>
          </div>

          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-col justify-between">
            <div className="h-72 flex items-center justify-center rounded-lg bg-slate-900 overflow-hidden">
              <video src={event.video_url} controls autoPlay loop className="w-full h-full object-contain" />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-slate-600 font-medium">3. Detection Video Clip (MP4)</span>
              <a href={event.video_url} download className="inline-flex items-center gap-1 text-emerald-700 font-semibold hover:underline">
                <Download className="w-3.5 h-3.5" /> Download MP4
              </a>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
