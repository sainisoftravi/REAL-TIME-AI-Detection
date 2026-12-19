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
      <div className="bg-[#111827] border border-red-500/30 rounded-xl p-6 text-red-400 text-sm">
        Admin privileges are required to access system settings.
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Hardware Telemetry */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>GPU Accelerator</span>
            <Cpu className="w-4 h-4 text-emerald-400" />
          </div>
          {stats?.gpu ? (
            <div className="mt-2 space-y-1">
              <div className="text-sm font-bold text-white truncate">{stats.gpu.name}</div>
              <div className="text-xs text-emerald-400">
                VRAM: {stats.gpu.vram_used_mb} / {stats.gpu.vram_total_mb} MB • {stats.gpu.temp_c}°C
              </div>
            </div>
          ) : (
            <div className="mt-2 text-sm font-bold text-amber-300">CPU Mode ({stats?.cpu_cores || 1} cores)</div>
          )}
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>System RAM</span>
            <Cpu className="w-4 h-4 text-blue-400" />
          </div>
          <div className="mt-2 text-lg font-bold text-white">
            {stats?.ram.used_mb || 0} <span className="text-xs font-normal text-gray-400">/ {stats?.ram.total_mb || 0} MB</span>
          </div>
        </div>

        <div className="bg-[#111827] border border-gray-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-xs text-gray-400">
            <span>Data Disk (/app/data)</span>
            <HardDrive className="w-4 h-4 text-purple-400" />
          </div>
          <div className="mt-2 text-lg font-bold text-white">
            {stats?.disk_used_gb || 0} GB <span className="text-xs font-normal text-gray-400">/ {stats?.disk_total_gb || 0} GB ({stats?.disk_free_gb || 0} GB free)</span>
          </div>
        </div>
      </div>

      {/* Confidence Sliders */}
      <div className="bg-[#111827] border border-gray-800 rounded-xl p-5 space-y-4">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Sliders className="w-4 h-4 text-emerald-400" />
          AI Detection Confidence Thresholds
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-gray-300">Primary Confidence (ANPR / PPE / FR / COCO)</span>
              <strong className="text-emerald-400">{conf}%</strong>
            </div>
            <input type="range" min={15} max={95} value={conf} onChange={(e) => setConf(Number(e.target.value))} className="w-full accent-emerald-400" />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-gray-300">YOLO-World / Custom Vehicle &amp; Object Confidence</span>
              <strong className="text-amber-400">{worldConf}%</strong>
            </div>
            <input type="range" min={10} max={85} value={worldConf} onChange={(e) => setWorldConf(Number(e.target.value))} className="w-full accent-amber-400" />
          </div>
        </div>
        <button onClick={saveThresholds} className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-gray-950 text-xs font-bold">
          Save Thresholds
        </button>
      </div>

      {/* Storage Retention */}
      <div className="bg-[#111827] border border-gray-800 rounded-xl p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <Trash2 className="w-4 h-4 text-red-400" />
          Storage Retention &amp; Cleanup
        </h2>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="text-gray-300">Delete captures &amp; clips older than:</span>
          <input
            type="number"
            min={1}
            max={365}
            value={retentionDays}
            onChange={(e) => setRetentionDays(Number(e.target.value))}
            className="w-20 bg-[#090d16] border border-gray-700 rounded-lg px-2.5 py-1.5 text-white"
          />
          <span className="text-gray-400">days</span>
          <button onClick={runCleanup} className="px-4 py-2 rounded-lg bg-red-500/20 text-red-400 border border-red-500/30 font-semibold hover:bg-red-500/30">
            Save &amp; Run Cleanup Now
          </button>
        </div>
      </div>

      {msg && <div className="text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2">{msg}</div>}
    </div>
  );
}
