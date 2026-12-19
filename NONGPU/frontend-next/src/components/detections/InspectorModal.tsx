"use client";

import React, { useState } from "react";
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

  if (!event) return null;

  const badgeColor =
    event.alert_level === "critical"
      ? "bg-red-500/20 text-red-400 border-red-500/40"
      : event.alert_level === "warning"
      ? "bg-amber-500/20 text-amber-400 border-amber-500/40"
      : "bg-emerald-500/20 text-emerald-400 border-emerald-500/40";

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

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-[#111827] border border-gray-800 rounded-2xl max-w-6xl w-full max-h-[92vh] overflow-y-auto p-5 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-gray-800">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border uppercase ${badgeColor}`}>
                {event.ai_type}
              </span>
              <h3 className="text-lg font-bold text-white">{event.text}</h3>
            </div>
            <p className="text-xs text-gray-400 mt-1">
              {event.camera} • {event.zone} • Conf: {event.conf}% • {event.time}
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <div className="flex items-center gap-1 bg-[#090d16] border border-gray-800 rounded-lg p-1">
              <button onClick={() => setZoom((z) => Math.max(1, +(z - 0.5).toFixed(1)))} className="p-1.5 text-gray-300 hover:text-white">
                <ZoomOut className="w-4 h-4" />
              </button>
              <span className="text-xs font-mono px-2 text-emerald-400">{Math.round(zoom * 100)}%</span>
              <button onClick={() => setZoom((z) => Math.min(5, +(z + 0.5).toFixed(1)))} className="p-1.5 text-gray-300 hover:text-white">
                <ZoomIn className="w-4 h-4" />
              </button>
              <button onClick={() => setZoom(1)} className="p-1.5 text-gray-400 hover:text-white">
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>

            {canEdit && event.id && (
              <>
                <button
                  onClick={() => setStatus("verified")}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 text-xs font-medium hover:bg-emerald-500/25"
                >
                  <CheckCircle className="w-3.5 h-3.5" /> Verify
                </button>
                <button
                  onClick={() => setStatus("false_positive")}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-500/15 text-amber-400 border border-amber-500/30 text-xs font-medium hover:bg-amber-500/25"
                >
                  <AlertTriangle className="w-3.5 h-3.5" /> False Positive
                </button>
                <button
                  onClick={handleDelete}
                  className="p-1.5 rounded-lg bg-red-500/15 text-red-400 border border-red-500/30 hover:bg-red-500/25"
                  title="Delete Event"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </>
            )}

            <button onClick={onClose} className="p-1.5 rounded-lg bg-gray-800 text-gray-300 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* 3-Pane Evidence Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="bg-[#090d16] border border-gray-800 rounded-xl p-3 flex flex-col justify-between">
            <div className="overflow-auto h-72 flex items-center justify-center rounded-lg bg-black">
              <img
                src={event.vehicle_url}
                alt="Context Capture"
                style={{ transform: `scale(${zoom})`, transformOrigin: "center" }}
                className="max-w-full max-h-full object-contain transition-transform"
              />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-gray-400">1. Context Capture</span>
              <a href={event.vehicle_url} download className="inline-flex items-center gap-1 text-emerald-400 hover:underline">
                <Download className="w-3.5 h-3.5" /> Download
              </a>
            </div>
          </div>

          <div className="bg-[#090d16] border border-gray-800 rounded-xl p-3 flex flex-col justify-between">
            <div className="overflow-auto h-72 flex items-center justify-center rounded-lg bg-black">
              <img
                src={event.plate_url}
                alt="Subject Close-Up"
                style={{ transform: `scale(${zoom})`, transformOrigin: "center" }}
                className="max-w-full max-h-full object-contain transition-transform"
              />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-gray-400">2. Subject / Plate Close-Up</span>
              <a href={event.plate_url} download className="inline-flex items-center gap-1 text-emerald-400 hover:underline">
                <Download className="w-3.5 h-3.5" /> Download
              </a>
            </div>
          </div>

          <div className="bg-[#090d16] border border-gray-800 rounded-xl p-3 flex flex-col justify-between">
            <div className="h-72 flex items-center justify-center rounded-lg bg-black overflow-hidden">
              <video src={event.video_url} controls autoPlay loop className="w-full h-full object-contain" />
            </div>
            <div className="flex items-center justify-between mt-2.5 text-xs">
              <span className="text-gray-400">3. Detection Video Clip (MP4)</span>
              <a href={event.video_url} download className="inline-flex items-center gap-1 text-emerald-400 hover:underline">
                <Download className="w-3.5 h-3.5" /> Download MP4
              </a>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
