"use client";

import React, { useEffect, useState } from "react";
import { Search, Download, Trash2, LayoutGrid, List } from "lucide-react";
import { api } from "@/lib/api";
import { AI_MODULES, type CameraConfig, type DetectionEvent } from "@/lib/types";
import { InspectorModal } from "@/components/detections/InspectorModal";
import { useAuth } from "@/components/layout/AppShell";

export default function DetectionsPage() {
  const { user } = useAuth();
  const canEdit = user?.role !== "viewer";
  const [items, setItems] = useState<DetectionEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [cameras, setCameras] = useState<CameraConfig[]>([]);

  const [aiType, setAiType] = useState("all");
  const [cameraId, setCameraId] = useState("all");
  const [alertLevel, setAlertLevel] = useState("all");
  const [status, setStatus] = useState("all");
  const [q, setQ] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [viewMode, setViewMode] = useState<"grid" | "table">("grid");
  const [selected, setSelected] = useState<DetectionEvent | null>(null);

  const load = async () => {
    const [evRes, stRes] = await Promise.all([
      api.listEvents({ ai_type: aiType, camera_id: cameraId, alert_level: alertLevel, status, q, date_from: dateFrom, date_to: dateTo, limit: 100 }),
      api.getState(),
    ]);
    setItems(evRes.items);
    setTotal(evRes.total);
    setCameras(stRes.config.cameras || []);
  };

  useEffect(() => {
    load();
  }, [aiType, cameraId, alertLevel, status, dateFrom, dateTo]);

  const exportUrl = () => {
    const qs = new URLSearchParams();
    if (aiType !== "all") qs.set("ai_type", aiType);
    if (cameraId !== "all") qs.set("camera_id", cameraId);
    if (alertLevel !== "all") qs.set("alert_level", alertLevel);
    if (status !== "all") qs.set("status", status);
    if (q) qs.set("q", q);
    if (dateFrom) qs.set("date_from", dateFrom);
    if (dateTo) qs.set("date_to", dateTo);
    return `/api/events/export.csv?${qs.toString()}`;
  };

  const handleClearAll = async () => {
    if (!confirm("Clear ALL stored detection records?")) return;
    await api.clearDetections();
    await load();
  };

  return (
    <div className="space-y-5">
      {/* Filter Bar */}
      <div className="bg-[#111827] border border-gray-800 rounded-xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-base font-bold text-white">Detection &amp; Evidence Archive</h1>
            <p className="text-xs text-gray-400">Showing {items.length} of {total} persisted events</p>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex bg-[#090d16] border border-gray-800 rounded-lg p-0.5">
              <button
                onClick={() => setViewMode("grid")}
                className={`p-1.5 rounded ${viewMode === "grid" ? "bg-emerald-500/20 text-emerald-400" : "text-gray-400"}`}
              >
                <LayoutGrid className="w-4 h-4" />
              </button>
              <button
                onClick={() => setViewMode("table")}
                className={`p-1.5 rounded ${viewMode === "table" ? "bg-emerald-500/20 text-emerald-400" : "text-gray-400"}`}
              >
                <List className="w-4 h-4" />
              </button>
            </div>
            <a
              href={exportUrl()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/20 text-blue-400 border border-blue-500/30 text-xs font-medium hover:bg-blue-600/30"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </a>
            {user?.role === "admin" && (
              <button
                onClick={handleClearAll}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-500/15 text-red-400 border border-red-500/30 text-xs font-medium"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear All
              </button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-gray-500 absolute left-3 top-2.5" />
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search plate, person, weapon, zone..."
              className="w-full bg-[#090d16] border border-gray-700 rounded-lg pl-9 pr-3 py-2 text-xs text-white"
            />
          </div>

          <select value={aiType} onChange={(e) => setAiType(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded-lg px-2.5 py-2 text-xs text-white">
            <option value="all">All AI Modules</option>
            {AI_MODULES.map((m) => (
              <option key={m.id} value={m.id}>{m.label}</option>
            ))}
          </select>

          <select value={cameraId} onChange={(e) => setCameraId(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded-lg px-2.5 py-2 text-xs text-white">
            <option value="all">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>

          <select value={alertLevel} onChange={(e) => setAlertLevel(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded-lg px-2.5 py-2 text-xs text-white">
            <option value="all">All Severities</option>
            <option value="critical">Critical</option>
            <option value="warning">Warning</option>
            <option value="info">Info</option>
          </select>

          <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded-lg px-2.5 py-2 text-xs text-white">
            <option value="all">All Statuses</option>
            <option value="new">New</option>
            <option value="verified">Verified</option>
            <option value="false_positive">False Positive</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-gray-400">
          <span>Date Range:</span>
          <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded px-2 py-1 text-white" />
          <span>to</span>
          <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="bg-[#090d16] border border-gray-700 rounded px-2 py-1 text-white" />
          <button onClick={load} className="px-3 py-1 rounded bg-emerald-500 text-gray-950 font-semibold">
            Apply Search
          </button>
        </div>
      </div>

      {/* Results */}
      {viewMode === "grid" ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {items.map((ev) => (
            <div
              key={ev.id}
              onClick={() => setSelected(ev)}
              className="bg-[#111827] border border-gray-800 hover:border-emerald-500/50 rounded-xl overflow-hidden cursor-pointer transition flex flex-col"
            >
              <div className="grid grid-cols-2 gap-0.5 bg-black h-32">
                <img src={ev.vehicle_url} alt="Context" className="w-full h-full object-cover" />
                <img src={ev.plate_url} alt="Detail" className="w-full h-full object-cover" />
              </div>
              <div className="p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 uppercase font-bold">
                    {ev.ai_type}
                  </span>
                  <span className="text-[10px] text-gray-400">{ev.conf}%</span>
                </div>
                <div className="text-sm font-bold text-white truncate">{ev.text}</div>
                <div className="text-[11px] text-gray-400 truncate">
                  {ev.camera} • {ev.zone}
                </div>
                <div className="flex items-center justify-between text-[10px] text-gray-500 pt-1">
                  <span>{ev.time}</span>
                  <span className="uppercase font-semibold text-gray-400">{ev.status || "new"}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="bg-[#111827] border border-gray-800 rounded-xl overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#090d16] text-gray-400 uppercase">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">AI</th>
                <th className="px-4 py-3">Detection Label</th>
                <th className="px-4 py-3">Camera / Zone</th>
                <th className="px-4 py-3">Conf</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {items.map((ev) => (
                <tr key={ev.id} className="hover:bg-gray-800/40">
                  <td className="px-4 py-2.5 text-gray-400">{ev.time}</td>
                  <td className="px-4 py-2.5 uppercase font-bold text-emerald-400">{ev.ai_type}</td>
                  <td className="px-4 py-2.5 font-semibold text-white">{ev.text}</td>
                  <td className="px-4 py-2.5 text-gray-300">{ev.camera} ({ev.zone})</td>
                  <td className="px-4 py-2.5 text-gray-300">{ev.conf}%</td>
                  <td className="px-4 py-2.5 uppercase text-gray-400">{ev.status || "new"}</td>
                  <td className="px-4 py-2.5 text-right">
                    <button onClick={() => setSelected(ev)} className="px-2.5 py-1 rounded bg-blue-600/20 text-blue-400">
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {items.length === 0 && (
        <div className="bg-[#111827] border border-gray-800 rounded-xl p-10 text-center text-sm text-gray-500">
          No detections match the current filters.
        </div>
      )}

      <InspectorModal
        event={selected}
        onClose={() => setSelected(null)}
        onUpdated={load}
        canEdit={canEdit}
      />
    </div>
  );
}
