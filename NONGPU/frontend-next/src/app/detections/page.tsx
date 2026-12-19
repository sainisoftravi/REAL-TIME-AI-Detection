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
      <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-base font-bold text-slate-900">Detection &amp; Evidence Archive</h1>
            <p className="text-xs text-slate-500">Showing {items.length} of {total} persisted events</p>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex bg-slate-100 border border-slate-200 rounded-xl p-0.5">
              <button
                onClick={() => setViewMode("grid")}
                className={`p-1.5 rounded-lg ${viewMode === "grid" ? "bg-white text-emerald-700 shadow-xs" : "text-slate-500"}`}
              >
                <LayoutGrid className="w-4 h-4" />
              </button>
              <button
                onClick={() => setViewMode("table")}
                className={`p-1.5 rounded-lg ${viewMode === "table" ? "bg-white text-emerald-700 shadow-xs" : "text-slate-500"}`}
              >
                <List className="w-4 h-4" />
              </button>
            </div>
            <a
              href={exportUrl()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-semibold hover:bg-emerald-100"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </a>
            {user?.role === "admin" && (
              <button
                onClick={handleClearAll}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold hover:bg-rose-100"
              >
                <Trash2 className="w-3.5 h-3.5" /> Clear All
              </button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <div className="relative lg:col-span-2">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search plate, person, weapon, zone..."
              className="w-full bg-white border border-slate-300 rounded-xl pl-9 pr-3 py-2 text-xs text-slate-900"
            />
          </div>

          <select value={aiType} onChange={(e) => setAiType(e.target.value)} className="bg-white border border-slate-300 rounded-xl px-2.5 py-2 text-xs text-slate-900">
            <option value="all">All AI Modules</option>
            {AI_MODULES.map((m) => (
              <option key={m.id} value={m.id}>{m.label}</option>
            ))}
          </select>

          <select value={cameraId} onChange={(e) => setCameraId(e.target.value)} className="bg-white border border-slate-300 rounded-xl px-2.5 py-2 text-xs text-slate-900">
            <option value="all">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>

          <select value={alertLevel} onChange={(e) => setAlertLevel(e.target.value)} className="bg-white border border-slate-300 rounded-xl px-2.5 py-2 text-xs text-slate-900">
            <option value="all">All Severities</option>
            <option value="critical">Critical</option>
            <option value="warning">Warning</option>
            <option value="info">Info</option>
          </select>

          <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-white border border-slate-300 rounded-xl px-2.5 py-2 text-xs text-slate-900">
            <option value="all">All Statuses</option>
            <option value="new">New</option>
            <option value="verified">Verified</option>
            <option value="false_positive">False Positive</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span>Date Range:</span>
          <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-900" />
          <span>to</span>
          <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-900" />
          <button onClick={load} className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold">
            Apply Search
          </button>
        </div>
      </div>

      {viewMode === "grid" ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {items.map((ev) => (
            <div
              key={ev.id}
              onClick={() => setSelected(ev)}
              className="bg-white border border-slate-200 hover:border-emerald-400 rounded-2xl overflow-hidden cursor-pointer transition flex flex-col shadow-xs"
            >
              <div className="grid grid-cols-2 gap-0.5 bg-slate-900 h-32">
                <img src={ev.vehicle_url} alt="Context" className="w-full h-full object-cover" />
                <img src={ev.plate_url} alt="Detail" className="w-full h-full object-cover" />
              </div>
              <div className="p-3.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 uppercase font-bold">
                    {ev.ai_type}
                  </span>
                  <span className="text-[11px] font-semibold text-slate-500">{ev.conf}%</span>
                </div>
                <div className="text-sm font-bold text-slate-900 truncate">{ev.text}</div>
                <div className="text-[11px] text-slate-500 truncate">
                  {ev.camera} • {ev.zone}
                </div>
                <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1">
                  <span>{ev.time}</span>
                  <span className="uppercase font-semibold text-slate-500">{ev.status || "new"}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-2xl overflow-x-auto shadow-xs">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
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
            <tbody className="divide-y divide-slate-200">
              {items.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 text-slate-500">{ev.time}</td>
                  <td className="px-4 py-2.5 uppercase font-bold text-emerald-700">{ev.ai_type}</td>
                  <td className="px-4 py-2.5 font-semibold text-slate-900">{ev.text}</td>
                  <td className="px-4 py-2.5 text-slate-600">{ev.camera} ({ev.zone})</td>
                  <td className="px-4 py-2.5 text-slate-600">{ev.conf}%</td>
                  <td className="px-4 py-2.5 uppercase text-slate-500">{ev.status || "new"}</td>
                  <td className="px-4 py-2.5 text-right">
                    <button onClick={() => setSelected(ev)} className="px-3 py-1 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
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
        <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center text-sm text-slate-500 shadow-xs">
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
