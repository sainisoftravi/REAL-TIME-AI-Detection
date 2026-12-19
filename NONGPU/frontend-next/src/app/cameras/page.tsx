"use client";

import React, { useEffect, useState } from "react";
import { Plus, Pencil, Trash2, Power, Crosshair } from "lucide-react";
import { api } from "@/lib/api";
import type { CameraConfig } from "@/lib/types";
import { AiConfigModal } from "@/components/cameras/AiConfigModal";
import { RoiStudio } from "@/components/cameras/RoiStudio";
import { useAuth } from "@/components/layout/AppShell";

export default function CamerasPage() {
  const { user } = useAuth();
  const canEdit = user?.role !== "viewer";
  const [cameras, setCameras] = useState<CameraConfig[]>([]);
  const [activeWorkers, setActiveWorkers] = useState<Set<string>>(new Set());
  const [showAdd, setShowAdd] = useState(false);
  const [editingCam, setEditingCam] = useState<CameraConfig | null>(null);
  const [roiCam, setRoiCam] = useState<CameraConfig | null>(null);

  const load = async () => {
    const st = await api.getState();
    setCameras(st.config.cameras || []);
    setActiveWorkers(new Set(st.active_workers || []));
    if (roiCam) {
      const updated = (st.config.cameras || []).find((c) => c.id === roiCam.id) || null;
      setRoiCam(updated);
    }
  };

  useEffect(() => {
    load();
  }, []);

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
          <h1 className="text-lg font-bold text-white">Camera &amp; AI Pipeline Management</h1>
          <p className="text-xs text-gray-400">Configure RTSP streams, YouTube/HTTP videos, uploaded clips, ROI polygons, and 13 AI modules.</p>
        </div>
        {canEdit && (
          <button
            onClick={() => {
              setEditingCam(null);
              setShowAdd(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-gray-950 font-semibold text-xs"
          >
            <Plus className="w-4 h-4" /> Add Camera / Source
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {cameras.map((cam) => {
          const online = activeWorkers.has(cam.id);
          return (
            <div key={cam.id} className="bg-[#111827] border border-gray-800 rounded-xl overflow-hidden flex flex-col">
              <div className="aspect-video bg-black relative">
                <img src={`/video_feed/${cam.id}`} alt={cam.name} className="w-full h-full object-fill" />
                <span
                  className={`absolute top-2.5 left-2.5 text-[10px] font-bold px-2 py-0.5 rounded-full ${
                    online ? "bg-emerald-500/90 text-gray-950" : "bg-gray-800/90 text-gray-300"
                  }`}
                >
                  {online ? "LIVE" : "PAUSED"}
                </span>
              </div>

              <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                <div>
                  <h3 className="text-sm font-bold text-white">{cam.name}</h3>
                  <p className="text-[11px] text-gray-400 truncate mt-0.5">{cam.rtsp_url}</p>
                  <div className="flex flex-wrap gap-1 mt-2.5">
                    {(cam.ai_modules || []).map((m) => (
                      <span key={m} className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 uppercase font-semibold">
                        {m}
                      </span>
                    ))}
                    <span className="text-[10px] px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 font-semibold">
                      {cam.rois?.length || 0} ROI
                    </span>
                  </div>
                </div>

                {canEdit && (
                  <div className="flex items-center gap-2 pt-3 border-t border-gray-800">
                    <button
                      onClick={() => setRoiCam(cam)}
                      className="flex-1 inline-flex items-center justify-center gap-1 py-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-500/30 text-xs font-medium hover:bg-blue-600/30"
                    >
                      <Crosshair className="w-3.5 h-3.5" /> Draw ROI
                    </button>
                    <button
                      onClick={() => {
                        setEditingCam(cam);
                        setShowAdd(true);
                      }}
                      className="p-1.5 rounded-lg bg-gray-800 text-gray-200 hover:bg-gray-700"
                      title="Edit Camera & AI"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleToggle(cam.id)}
                      className={`p-1.5 rounded-lg ${cam.enabled ? "bg-amber-500/20 text-amber-400" : "bg-emerald-500/20 text-emerald-400"}`}
                      title={cam.enabled ? "Pause Camera" : "Enable Camera"}
                    >
                      <Power className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(cam)}
                      className="p-1.5 rounded-lg bg-red-500/15 text-red-400 hover:bg-red-500/25"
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
