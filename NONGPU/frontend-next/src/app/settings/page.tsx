"use client";

import React, { useEffect, useState } from "react";
import { Cpu, HardDrive, Sliders, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { SystemStatsResponse } from "@/lib/types";
import { useAuth } from "@/components/layout/AppShell";

export default function SettingsPage() {
  const { user } = useAuth();
  const [conf, setConf] = useState(75);
  const [worldConf, setWorldConf] = useState(25);
  const [retentionDays, setRetentionDays] = useState(30);
  const [stats, setStats] = useState<SystemStatsResponse | null>(null);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const [st, sys] = await Promise.all([api.getState(), api.getSystemStats()]);
    setConf(Math.round((st.config.confidence_threshold || 0.75) * 100));
    setWorldConf(Math.round((st.config.world_confidence || 0.25) * 100));
    setRetentionDays(sys.retention_days || 30);
    setStats(sys);
  };

  useEffect(() => {
    load();
  }, []);

  const saveThresholds = async () => {
    await api.updateSettings(conf / 100, worldConf / 100);
    setMsg("Confidence thresholds saved.");
  };

  const runCleanup = async () => {
    const res = await api.runCleanup(retentionDays);
    setMsg(`Retention updated to ${res.retention_days} days. Cleaned ${res.removed_events} old events.`);
    await load();
  };

  if (user?.role !== "admin") {
    return (
      <div className="bg-white border border-rose-200 rounded-2xl p-6 text-rose-700 text-sm shadow-xs">
        Admin privileges are required to access system settings.
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>GPU Accelerator</span>
            <Cpu className="w-4 h-4 text-emerald-600" />
          </div>
          {stats?.gpu ? (
            <div className="mt-2 space-y-1">
              <div className="text-sm font-bold text-slate-900 truncate">{stats.gpu.name}</div>
              <div className="text-xs font-medium text-emerald-700">
                VRAM: {stats.gpu.vram_used_mb} / {stats.gpu.vram_total_mb} MB • {stats.gpu.temp_c}°C
              </div>
            </div>
          ) : (
            <div className="mt-2 text-sm font-bold text-amber-700">CPU Mode ({stats?.cpu_cores || 1} cores)</div>
          )}
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>System RAM</span>
            <Cpu className="w-4 h-4 text-teal-600" />
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            {stats?.ram.used_mb || 0} <span className="text-xs font-normal text-slate-500">/ {stats?.ram.total_mb || 0} MB</span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Data Disk (/app/data)</span>
            <HardDrive className="w-4 h-4 text-slate-600" />
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900">
            {stats?.disk_used_gb || 0} GB <span className="text-xs font-normal text-slate-500">/ {stats?.disk_total_gb || 0} GB ({stats?.disk_free_gb || 0} GB free)</span>
          </div>
        </div>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs">
        <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Sliders className="w-4 h-4 text-emerald-600" />
          AI Detection Confidence Thresholds
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-slate-600 font-medium">Primary Confidence (ANPR / PPE / FR / COCO)</span>
              <strong className="text-emerald-700">{conf}%</strong>
            </div>
            <input type="range" min={15} max={95} value={conf} onChange={(e) => setConf(Number(e.target.value))} className="w-full accent-emerald-600" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-slate-600 font-medium">YOLO-World / Custom Vehicle &amp; Object Confidence</span>
              <strong className="text-amber-700">{worldConf}%</strong>
            </div>
            <input type="range" min={10} max={85} value={worldConf} onChange={(e) => setWorldConf(Number(e.target.value))} className="w-full accent-amber-600" />
          </div>
        </div>
        <button onClick={saveThresholds} className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm">
          Save Thresholds
        </button>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3 shadow-xs">
        <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Trash2 className="w-4 h-4 text-rose-600" />
          Storage Retention &amp; Cleanup
        </h2>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="text-slate-600">Delete captures &amp; clips older than:</span>
          <input
            type="number"
            min={1}
            max={365}
            value={retentionDays}
            onChange={(e) => setRetentionDays(Number(e.target.value))}
            className="w-20 bg-white border border-slate-300 rounded-xl px-2.5 py-1.5 text-slate-900"
          />
          <span className="text-slate-500">days</span>
          <button onClick={runCleanup} className="px-4 py-2 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 font-semibold hover:bg-rose-100">
            Save &amp; Run Cleanup Now
          </button>
        </div>
      </div>

      {msg && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-3 py-2">{msg}</div>}
    </div>
  );
}
