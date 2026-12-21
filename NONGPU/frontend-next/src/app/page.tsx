"use client";

import React, { useEffect, useState } from "react";
import {
  Video,
  ShieldAlert,
  AlertTriangle,
  Users,
  Car,
  Maximize2,
  Minimize2,
  Fullscreen,
  Grid2x2,
  Grid3x3,
  Play,
  Pause,
  RotateCcw,
  RotateCw,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  BarChart,
  Bar,
  CartesianGrid,
} from "recharts";
import { api, getStreamUrl } from "@/lib/api";
import type { AppStateResponse, DetectionEvent, EventStatsResponse } from "@/lib/types";
import { InspectorModal } from "@/components/detections/InspectorModal";
import { useAuth } from "@/components/layout/AppShell";

function fmtTime(sec: number) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export default function DashboardPage() {
  const { user, pollMs } = useAuth();
  const [state, setState] = useState<AppStateResponse | null>(null);
  const [stats, setStats] = useState<EventStatsResponse | null>(null);
  const [gridCols, setGridCols] = useState<1 | 2 | 3>(2);
  const [focusedCamId, setFocusedCamId] = useState<string | null>(null);
  const [selectedEvent, setSelectedEvent] = useState<DetectionEvent | null>(null);
  const [scrubPos, setScrubPos] = useState<Record<string, number>>({});

  const toggleFullscreen = (camId: string) => {
    const el = document.getElementById(`cam-stage-${camId}`);
    if (!el) return;
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    } else {
      el.requestFullscreen().catch(() => {});
    }
  };

  const load = async () => {
    try {
      const [s, st] = await Promise.all([api.getState(), api.getEventStats()]);
      setState(s);
      setStats(st);
    } catch {
      /* ignore transient poll error */
    }
  };

  useEffect(() => {
    load();
    if (!pollMs) return;
    const id = setInterval(load, pollMs);
    return () => clearInterval(id);
  }, [pollMs]);

  const cameras = state?.config.cameras || [];
  const activeCount = state?.active_workers.length || 0;
  const detections = state?.detections || [];
  const liveCounts = state?.live_counts || {};
  const inOutCounts = state?.in_out_counts || {};
  const playback = state?.playback || {};

  const totalLivePeople = Object.values(liveCounts).reduce((a, b) => a + (b.people || 0), 0);
  const totalLiveVehicles = Object.values(liveCounts).reduce((a, b) => a + (b.vehicles || 0), 0);

  const visibleCameras = focusedCamId ? cameras.filter((c) => c.id === focusedCamId) : cameras;
  const gridClass =
    focusedCamId || gridCols === 1 ? "grid-cols-1" : gridCols === 3 ? "grid-cols-1 md:grid-cols-2 xl:grid-cols-3" : "grid-cols-1 md:grid-cols-2";

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Active Cameras</span>
            <Video className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-2">
            {activeCount} <span className="text-sm font-normal text-slate-400">/ {cameras.length}</span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Detections Today</span>
            <ShieldAlert className="w-4 h-4 text-teal-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-2">{stats?.total_today ?? 0}</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Critical Alerts</span>
            <AlertTriangle className="w-4 h-4 text-rose-600" />
          </div>
          <div className="text-2xl font-bold text-rose-600 mt-2">{stats?.critical_today ?? 0}</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Live People</span>
            <Users className="w-4 h-4 text-amber-600" />
          </div>
          <div className="text-2xl font-bold text-slate-900 mt-2">{totalLivePeople}</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs col-span-2 lg:col-span-1">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Live Vehicles</span>
            <Car className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-emerald-700 mt-2">{totalLiveVehicles}</div>
        </div>
      </div>

      {/* Main Split: Camera Wall + Alert Ticker */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className={`${focusedCamId ? "xl:col-span-3" : "xl:col-span-2"} space-y-4`}>
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Live Multi-Camera Wall</h2>
            <div className="flex items-center gap-1 bg-white border border-slate-200 rounded-xl p-1 shadow-xs">
              {focusedCamId && (
                <button
                  onClick={() => setFocusedCamId(null)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-semibold mr-1"
                  title="Restore Grid"
                >
                  <Minimize2 className="w-3.5 h-3.5" /> Restore Grid
                </button>
              )}
              <button
                onClick={() => setGridCols(1)}
                className={`p-1.5 rounded-lg ${gridCols === 1 ? "bg-emerald-50 text-emerald-700" : "text-slate-400 hover:text-slate-700"}`}
                title="1x1 Focus"
              >
                <Maximize2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => setGridCols(2)}
                className={`p-1.5 rounded-lg ${gridCols === 2 ? "bg-emerald-50 text-emerald-700" : "text-slate-400 hover:text-slate-700"}`}
                title="2x2 Grid"
              >
                <Grid2x2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => setGridCols(3)}
                className={`p-1.5 rounded-lg ${gridCols === 3 ? "bg-emerald-50 text-emerald-700" : "text-slate-400 hover:text-slate-700"}`}
                title="3x3 Grid"
              >
                <Grid3x3 className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className={`grid gap-4 ${gridClass}`}>
            {visibleCameras.map((cam) => {
              const lc = liveCounts[cam.id];
              const ioc = inOutCounts[cam.id];
              const pb = playback[cam.id];
              const isMax = focusedCamId === cam.id;
              return (
                <div key={cam.id} className="bg-white border border-slate-200 rounded-2xl overflow-hidden flex flex-col shadow-xs">
                  <div className="px-3.5 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`w-2 h-2 rounded-full ${cam.enabled ? "bg-emerald-500" : "bg-slate-400"}`} />
                      <span className="text-xs font-bold text-slate-900 truncate">{cam.name}</span>
                    </div>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {(cam.ai_modules || []).map((m) => (
                        <span key={m} className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 uppercase font-semibold">
                          {m}
                        </span>
                      ))}
                      <button
                        onClick={() => setFocusedCamId(isMax ? null : cam.id)}
                        className="p-1 rounded-lg bg-white border border-slate-200 text-slate-600 hover:text-emerald-700 hover:border-emerald-300"
                        title={isMax ? "Minimize Video" : "Maximize Video"}
                      >
                        {isMax ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>

                  <div id={`cam-stage-${cam.id}`} className="flex flex-col bg-slate-950 [&:fullscreen]:h-screen [&:fullscreen]:w-screen">
                    <div className="aspect-video bg-slate-900 relative flex-1 min-h-0 flex items-center justify-center">
                      <img src={getStreamUrl(cam.id)} alt={cam.name} className="w-full h-full object-contain" />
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

                  {cam.ai_modules?.includes("count") && lc && (
                    <div className="px-3.5 py-2 bg-slate-50 border-t border-slate-200 text-[11px] text-slate-600 flex flex-wrap gap-x-3 gap-y-1">
                      <span>People: <strong className="text-slate-900">{lc.people || 0}</strong></span>
                      <span>Cars: <strong className="text-emerald-700">{lc.cars || 0}</strong></span>
                      <span>Bikes: <strong className="text-emerald-700">{lc.bikes || 0}</strong></span>
                      <span>Scooty: <strong className="text-amber-700">{lc.scooties || 0}</strong></span>
                      <span>Auto: <strong className="text-amber-700">{lc.autos || 0}</strong></span>
                      <span>E-Rick: <strong className="text-amber-700">{lc.e_rickshaws || 0}</strong></span>
                      <span>Bus: <strong className="text-slate-900">{lc.buses || 0}</strong></span>
                      <span>Truck: <strong className="text-slate-900">{lc.trucks || 0}</strong></span>
                    </div>
                  )}

                  {cam.ai_modules?.includes("in_out") && ioc && (
                    <div className="px-3.5 py-2 bg-slate-50 border-t border-slate-200 text-[11px] flex items-center justify-between font-medium">
                      <span className="text-emerald-700">IN P:{ioc.in_people || 0} V:{ioc.in_vehicles || 0}</span>
                      <span className="text-amber-700">OUT P:{ioc.out_people || 0} V:{ioc.out_vehicles || 0}</span>
                      <span className="text-slate-700">NET P:{ioc.net_people || 0} V:{ioc.net_vehicles || 0}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Live Alert Ticker */}
        <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col h-[560px] shadow-xs">
          <div className="flex items-center justify-between pb-3 border-b border-slate-200">
            <h2 className="text-sm font-bold text-slate-900">Live Detection Ticker</h2>
            <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
              {detections.length} recent
            </span>
          </div>
          <div className="flex-1 overflow-y-auto space-y-2.5 pt-3 pr-1">
            {detections.slice(0, 25).map((ev, idx) => (
              <button
                key={`${ev.id || idx}-${ev.time}`}
                onClick={() => setSelectedEvent(ev)}
                className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-xl p-2.5 flex items-center gap-3 transition"
              >
                <img src={ev.plate_url} alt={ev.text} className="w-16 h-12 rounded-lg object-cover bg-slate-900 shrink-0" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded-md font-bold uppercase ${
                        ev.alert_level === "critical"
                          ? "bg-rose-100 text-rose-700"
                          : ev.alert_level === "warning"
                          ? "bg-amber-100 text-amber-700"
                          : "bg-emerald-100 text-emerald-700"
                      }`}
                    >
                      {ev.ai_type}
                    </span>
                    <span className="text-xs font-bold text-slate-900 truncate">{ev.text}</span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1 truncate">
                    {ev.camera} • {ev.conf}% • {ev.time.slice(11)}
                  </div>
                </div>
              </button>
            ))}
            {detections.length === 0 && (
              <div className="text-xs text-slate-400 text-center py-12">Waiting for live detections...</div>
            )}
          </div>
        </div>
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Hourly Detection Activity (Today)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats?.hourly || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="hour" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#ffffff", borderColor: "#e2e8f0", borderRadius: 10, fontSize: 12 }} />
                <Area type="monotone" dataKey="count" stroke="#059669" fill="#10b981" fillOpacity={0.18} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Detections by AI Module (Today)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats?.by_ai || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="ai_type" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#ffffff", borderColor: "#e2e8f0", borderRadius: 10, fontSize: 12 }} />
                <Bar dataKey="count" fill="#0d9488" radius={[6, 6, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <InspectorModal
        event={selectedEvent}
        onClose={() => setSelectedEvent(null)}
        onUpdated={load}
        canEdit={user?.role !== "viewer"}
      />
    </div>
  );
}
