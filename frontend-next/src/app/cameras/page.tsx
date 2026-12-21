"use client";

import React, { useEffect, useState } from "react";
import { Plus, Pencil, Trash2, Power, Crosshair, Maximize2, Minimize2, Fullscreen, Play, Pause, RotateCcw, RotateCw } from "lucide-react";
import { api, getStreamUrl } from "@/lib/api";
import type { CameraConfig, PlaybackState } from "@/lib/types";
import { AiConfigModal } from "@/components/cameras/AiConfigModal";
import { RoiStudio } from "@/components/cameras/RoiStudio";
import { useAuth } from "@/components/layout/AppShell";

function fmtTime(sec: number) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export default function CamerasPage() {
  const { user, pollMs } = useAuth();
  const canEdit = user?.role !== "viewer";
  const [cameras, setCameras] = useState<CameraConfig[]>([]);
  const [activeWorkers, setActiveWorkers] = useState<Set<string>>(new Set());
  const [playback, setPlayback] = useState<Record<string, PlaybackState>>({});
  const [showAdd, setShowAdd] = useState(false);
  const [editingCam, setEditingCam] = useState<CameraConfig | null>(null);
  const [roiCam, setRoiCam] = useState<CameraConfig | null>(null);
  const [focusedCamId, setFocusedCamId] = useState<string | null>(null);
  const [scrubPos, setScrubPos] = useState<Record<string, number>>({});

  const toggleFullscreen = (camId: string) => {
    const el = document.getElementById(`cam-preview-${camId}`);
    if (!el) return;
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    } else {
      el.requestFullscreen().catch(() => {});
    }
  };

  const load = async () => {
    const st = await api.getState();
    setCameras(st.config.cameras || []);
    setActiveWorkers(new Set(st.active_workers || []));
    setPlayback(st.playback || {});
    if (roiCam) {
      const updated = (st.config.cameras || []).find((c) => c.id === roiCam.id) || null;
      setRoiCam(updated);
    }
  };

  useEffect(() => {
    load();
    if (!pollMs) return;
    const id = setInterval(load, pollMs);
    return () => clearInterval(id);
  }, [pollMs]);

  const handleToggle = async (id: string) => {
    await api.toggleCamera(id);
    await load();
  };

  const handleDelete = async (cam: CameraConfig) => {
    if (!confirm(`Delete camera "${cam.name}"?`)) return;
    await api.deleteCamera(cam.id);
    await load();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Camera &amp; AI Pipeline Management</h1>
          <p className="text-xs text-slate-500">Configure RTSP streams, YouTube/HTTP videos, uploaded clips, ROI polygons, and 13 AI modules.</p>
        </div>
        {canEdit && (
          <button
            onClick={() => {
              setEditingCam(null);
              setShowAdd(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs shadow-sm"
          >
            <Plus className="w-4 h-4" /> Add Camera / Source
          </button>
        )}
      </div>

      <div className={`grid gap-4 ${focusedCamId ? "grid-cols-1" : "grid-cols-1 md:grid-cols-2 xl:grid-cols-3"}`}>
        {(focusedCamId ? cameras.filter((c) => c.id === focusedCamId) : cameras).map((cam) => {
          const online = activeWorkers.has(cam.id);
          const isMax = focusedCamId === cam.id;
          const pb = playback[cam.id];
          return (
            <div key={cam.id} className="bg-white border border-slate-200 rounded-2xl overflow-hidden flex flex-col shadow-xs">
              <div id={`cam-preview-${cam.id}`} className="flex flex-col bg-slate-950 [&:fullscreen]:h-screen [&:fullscreen]:w-screen">
                <div className="aspect-video bg-slate-900 relative flex-1 min-h-0 flex items-center justify-center">
                  <img src={getStreamUrl(cam.id)} alt={cam.name} className="w-full h-full object-contain" />
                  <span
                    className={`absolute top-2.5 left-2.5 text-[10px] font-bold px-2.5 py-0.5 rounded-full ${
                      online ? "bg-emerald-600 text-white" : "bg-slate-700 text-slate-200"
                    }`}
                  >
                    {online ? "LIVE" : "PAUSED"}
                  </span>
                  <button
                    onClick={() => setFocusedCamId(isMax ? null : cam.id)}
                    className="absolute top-2.5 right-2.5 p-1.5 rounded-lg bg-white/90 hover:bg-white text-slate-800 border border-slate-200 shadow-sm"
                    title={isMax ? "Minimize Video" : "Maximize Video"}
                  >
                    {isMax ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
                  </button>
                  <button
                    onClick={() => toggleFullscreen(cam.id)}
                    className="absolute bottom-2.5 right-2.5 p-1.5 rounded-lg bg-slate-900/75 hover:bg-slate-900 text-white border border-white/20 shadow-sm transition"
                    title="Full Screen (Esc to exit)"
                  >
                    <Fullscreen className="w-4 h-4" />
                  </button>
                </div>

                {pb?.is_vod && (
                  <div className="px-3 py-2 bg-slate-50 border-t border-slate-200 flex items-center gap-2 text-xs shrink-0">
                    <button
                      onClick={async () => {
                        await api.playbackAction(cam.id, pb.paused ? "play" : "pause");
                        load();
                      }}
                      className="p-1.5 rounded-lg bg-white border border-slate-200 text-slate-700"
                    >
                      {pb.paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                    </button>
                    <button
                      onClick={async () => {
                        await api.playbackAction(cam.id, "seek_rel", -10);
                        load();
                      }}
                      className="p-1.5 rounded-lg bg-white border border-slate-200 text-slate-600"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={async () => {
                        await api.playbackAction(cam.id, "seek_rel", 10);
                        load();
                      }}
                      className="p-1.5 rounded-lg bg-white border border-slate-200 text-slate-600"
                    >
                      <RotateCw className="w-3.5 h-3.5" />
                    </button>
                    <input
                      type="range"
                      min={0}
                      max={Math.max(1, pb.duration)}
                      step={0.5}
                      value={scrubPos[cam.id] !== undefined ? scrubPos[cam.id] : pb.position}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        setScrubPos((prev) => ({ ...prev, [cam.id]: val }));
                      }}
                      onMouseUp={async (e) => {
                        const val = Number((e.target as HTMLInputElement).value);
                        await api.playbackAction(cam.id, "seek_abs", val);
                        await load();
                        setScrubPos((prev) => {
                          const next = { ...prev };
                          delete next[cam.id];
                          return next;
                        });
                      }}
                      onTouchEnd={async (e) => {
                        const val = Number((e.target as HTMLInputElement).value);
                        await api.playbackAction(cam.id, "seek_abs", val);
                        await load();
                        setScrubPos((prev) => {
                          const next = { ...prev };
                          delete next[cam.id];
                          return next;
                        });
                      }}
                      className="flex-1 accent-emerald-600 cursor-pointer"
                    />
                    <span className="font-mono text-[11px] text-slate-500">
                      {fmtTime(scrubPos[cam.id] !== undefined ? scrubPos[cam.id] : pb.position)} / {fmtTime(pb.duration)}
                    </span>
                  </div>
                )}
              </div>

              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{cam.name}</h3>
                  <p className="text-[11px] text-slate-500 truncate mt-0.5">{cam.rtsp_url}</p>
                  <div className="flex flex-wrap gap-1 mt-2.5">
                    {(cam.ai_modules || []).map((m) => (
                      <span key={m} className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 uppercase font-semibold">
                        {m}
                      </span>
                    ))}
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 font-semibold">
                      {cam.rois?.length || 0} ROI
                    </span>
                  </div>
                </div>

                {canEdit && (
                  <div className="flex items-center gap-2 pt-3 border-t border-slate-200">
                    <button
                      onClick={() => setRoiCam(cam)}
                      className="flex-1 inline-flex items-center justify-center gap-1 py-1.5 rounded-xl bg-slate-100 text-slate-800 border border-slate-200 text-xs font-semibold hover:bg-slate-200/70"
                    >
                      <Crosshair className="w-3.5 h-3.5 text-emerald-600" /> Draw ROI
                    </button>
                    <button
                      onClick={() => {
                        setEditingCam(cam);
                        setShowAdd(true);
                      }}
                      className="p-1.5 rounded-xl bg-slate-100 text-slate-700 border border-slate-200 hover:bg-slate-200/70"
                      title="Edit Camera & AI"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleToggle(cam.id)}
                      className={`p-1.5 rounded-xl border ${
                        cam.enabled
                          ? "bg-amber-50 text-amber-700 border-amber-200"
                          : "bg-emerald-50 text-emerald-700 border-emerald-200"
                      }`}
                      title={cam.enabled ? "Pause Camera" : "Enable Camera"}
                    >
                      <Power className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(cam)}
                      className="p-1.5 rounded-xl bg-rose-50 text-rose-600 border border-rose-200 hover:bg-rose-100"
                      title="Delete Camera"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {showAdd && (
        <AiConfigModal
          editing={editingCam}
          onClose={() => setShowAdd(false)}
          onSaved={load}
        />
      )}

      {roiCam && (
        <RoiStudio
          camera={roiCam}
          onClose={() => setRoiCam(null)}
          onSaved={load}
        />
      )}
    </div>
  );
}
