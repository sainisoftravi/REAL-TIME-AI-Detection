"use client";

import React, { useEffect, useState } from "react";
import {
  Video,
  ShieldAlert,
  AlertTriangle,
  Users,
  Car,
  Maximize2,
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
import { api } from "@/lib/api";
import type { AppStateResponse, DetectionEvent, EventStatsResponse } from "@/lib/types";
import { InspectorModal } from "@/components/detections/InspectorModal";
import { useAuth } from "@/components/layout/AppShell";

function fmtTime(sec: number) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [state, setState] = useState<AppStateResponse | null>(null);
  const [stats, setStats] = useState<EventStatsResponse | null>(null);
  const [gridCols, setGridCols] = useState<1 | 2 | 3>(2);
  const [selectedEvent, setSelectedEvent] = useState<DetectionEvent | null>(null);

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
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, []);

  const cameras = state?.config.cameras || [];
  const activeCount = state?.active_workers.length || 0;
  const detections = state?.detections || [];
  const liveCounts = state?.live_counts || {};
  const inOutCounts = state?.in_out_counts || {};
  const playback = state?.playback || {};

  const totalLivePeople = Object.values(liveCounts).reduce((a, b) => a + (b.people || 0), 0);
  const totalLiveVehicles = Object.values(liveCounts).reduce((a, b) => a + (b.vehicles || 0), 0);

  const gridClass =
    gridCols === 1 ? "grid-cols-1" : gridCols === 3 ? "grid-cols-1 md:grid-cols-2 xl:grid-cols-3" : "grid-cols-1 md:grid-cols-2";

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Active Cameras</span>
            <Video className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">
            {activeCount} <span className="text-sm font-normal text-gray-500">/ {cameras.length}</span>
          </div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Detections Today</span>
            <ShieldAlert className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-bold text-white mt-2">{stats?.total_today ?? 0}</div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Critical Alerts</span>
            <AlertTriangle className="w-4 h-4 text-red-400" />
          </div>
          <div className="text-2xl font-bold text-red-400 mt-2">{stats?.critical_today ?? 0}</div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Live People</span>
            <Users className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-2xl font-bold text-sky-400 mt-2">{totalLivePeople}</div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4 col-span-2 lg:col-span-1">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Live Vehicles</span>
            <Car className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-emerald-400 mt-2">{totalLiveVehicles}</div>
        </div>
      </div>

      {/* Main Split: Camera Wall + Alert Ticker */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Live Multi-Camera Wall</h2>
            <div className="flex items-center gap-1 bg-[#111827] border border-gray-800 rounded-lg p-1">
              <button
                onClick={() => setGridCols(1)}
                className={`p-1.5 rounded ${gridCols === 1 ? "bg-emerald-500/20 text-emerald-400" : "text-gray-400"}`}
                title="1x1 Focus"
              >
                <Maximize2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => setGridCols(2)}
                className={`p-1.5 rounded ${gridCols === 2 ? "bg-emerald-500/20 text-emerald-400" : "text-gray-400"}`}
                title="2x2 Grid"
              >
                <Grid2x2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => setGridCols(3)}
                className={`p-1.5 rounded ${gridCols === 3 ? "bg-emerald-500/20 text-emerald-400" : "text-gray-400"}`}
                title="3x3 Grid"
              >
                <Grid3x3 className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className={`grid gap-4 ${gridClass}`}>
            {cameras.map((cam) => {
              const lc = liveCounts[cam.id];
              const ioc = inOutCounts[cam.id];
              const pb = playback[cam.id];
              return (
                <div key={cam.id} className="bg-[#111827] border border-gray-800 rounded-xl overflow-hidden flex flex-col">
                  <div className="px-3.5 py-2.5 bg-[#0d1320] border-b border-gray-800 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`w-2 h-2 rounded-full ${cam.enabled ? "bg-emerald-400" : "bg-gray-600"}`} />
                      <span className="text-xs font-semibold text-white truncate">{cam.name}</span>
                    </div>
                    <div className="flex items-center gap-1 flex-wrap">
                      {(cam.ai_modules || []).map((m) => (
                        <span key={m} className="text-[10px] px-1.5 py-0.5 rounded bg-gray-800 text-emerald-300 uppercase font-semibold">
                          {m}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="aspect-video bg-black relative">
                    <img src={`/video_feed/${cam.id}`} alt={cam.name} className="w-full h-full object-fill" />
                  </div>

                  {pb?.is_vod && (
                    <div className="px-3 py-2 bg-[#090d16] border-t border-gray-800 flex items-center gap-2 text-xs">
                      <button
                        onClick={() => api.playbackAction(cam.id, pb.paused ? "play" : "pause")}
                        className="p-1 rounded bg-gray-800 text-white"
                      >
                        {pb.paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                      </button>
                      <button onClick={() => api.playbackAction(cam.id, "seek_rel", -10)} className="p-1 rounded bg-gray-800 text-gray-300">
                        <RotateCcw className="w-3.5 h-3.5" />
                      </button>
                      <button onClick={() => api.playbackAction(cam.id, "seek_rel", 10)} className="p-1 rounded bg-gray-800 text-gray-300">
                        <RotateCw className="w-3.5 h-3.5" />
                      </button>
                      <input
                        type="range"
                        min={0}
                        max={Math.max(1, pb.duration)}
                        value={pb.position}
                        onChange={(e) => api.playbackAction(cam.id, "seek_abs", Number(e.target.value))}
                        className="flex-1 accent-emerald-400"
                      />
                      <span className="font-mono text-[11px] text-gray-400">
                        {fmtTime(pb.position)} / {fmtTime(pb.duration)}
                      </span>
                    </div>
                  )}

                  {cam.ai_modules?.includes("count") && lc && (
                    <div className="px-3 py-2 bg-[#090d16] border-t border-gray-800 text-[11px] text-gray-300 flex flex-wrap gap-x-3 gap-y-1">
                      <span>People: <strong className="text-sky-400">{lc.people || 0}</strong></span>
                      <span>Cars: <strong className="text-emerald-400">{lc.cars || 0}</strong></span>
                      <span>Bikes: <strong className="text-emerald-400">{lc.bikes || 0}</strong></span>
                      <span>Scooty: <strong className="text-amber-300">{lc.scooties || 0}</strong></span>
                      <span>Auto: <strong className="text-amber-300">{lc.autos || 0}</strong></span>
                      <span>E-Rick: <strong className="text-amber-300">{lc.e_rickshaws || 0}</strong></span>
                      <span>Bus: <strong>{lc.buses || 0}</strong></span>
                      <span>Truck: <strong>{lc.trucks || 0}</strong></span>
                    </div>
                  )}

                  {cam.ai_modules?.includes("in_out") && ioc && (
                    <div className="px-3 py-2 bg-[#090d16] border-t border-gray-800 text-[11px] flex items-center justify-between">
                      <span className="text-emerald-400">IN P:{ioc.in_people || 0} V:{ioc.in_vehicles || 0}</span>
                      <span className="text-orange-400">OUT P:{ioc.out_people || 0} V:{ioc.out_vehicles || 0}</span>
                      <span className="text-blue-400">NET P:{ioc.net_people || 0} V:{ioc.net_vehicles || 0}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Live Alert Ticker */}
        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4 flex flex-col h-[560px]">
          <div className="flex items-center justify-between pb-3 border-b border-gray-800">
            <h2 className="text-sm font-semibold text-white">Live Detection Ticker</h2>
            <span className="text-[11px] text-emerald-400">{detections.length} recent</span>
          </div>
          <div className="flex-1 overflow-y-auto space-y-2.5 pt-3 pr-1">
            {detections.slice(0, 25).map((ev, idx) => (
              <button
                key={`${ev.id || idx}-${ev.time}`}
                onClick={() => setSelectedEvent(ev)}
                className="w-full text-left bg-[#090d16] hover:bg-gray-800/70 border border-gray-800 rounded-lg p-2.5 flex items-center gap-3 transition"
              >
                <img src={ev.plate_url} alt={ev.text} className="w-16 h-12 rounded object-cover bg-black shrink-0" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded font-bold uppercase ${
                        ev.alert_level === "critical"
                          ? "bg-red-500/20 text-red-400"
                          : ev.alert_level === "warning"
                          ? "bg-amber-500/20 text-amber-400"
                          : "bg-emerald-500/20 text-emerald-400"
                      }`}
                    >
                      {ev.ai_type}
                    </span>
                    <span className="text-xs font-bold text-white truncate">{ev.text}</span>
                  </div>
                  <div className="text-[11px] text-gray-400 mt-1 truncate">
                    {ev.camera} • {ev.conf}% • {ev.time.slice(11)}
                  </div>
                </div>
              </button>
            ))}
            {detections.length === 0 && (
              <div className="text-xs text-gray-500 text-center py-12">Waiting for live detections...</div>
            )}
          </div>
        </div>
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <h3 className="text-sm font-semibold text-white mb-4">Hourly Detection Activity (Today)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats?.hourly || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="hour" stroke="#6b7280" fontSize={10} />
                <YAxis stroke="#6b7280" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#0d1320", borderColor: "#1f2937", fontSize: 12 }} />
                <Area type="monotone" dataKey="count" stroke="#00e599" fill="#00e599" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <h3 className="text-sm font-semibold text-white mb-4">Detections by AI Module (Today)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats?.by_ai || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="ai_type" stroke="#6b7280" fontSize={10} />
                <YAxis stroke="#6b7280" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: "#0d1320", borderColor: "#1f2937", fontSize: 12 }} />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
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
