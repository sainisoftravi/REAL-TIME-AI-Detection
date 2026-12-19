"use client";

import React, { useState } from "react";
import { X, Upload, Search } from "lucide-react";
import {
  AI_MODULES,
  COCO_80_CLASSES,
  COUNT_VEHICLES,
  CUSTOM_EXTRA_OBJECTS,
  type AIOptions,
  type CameraConfig,
} from "@/lib/types";
import { api } from "@/lib/api";

interface Props {
  editing: CameraConfig | null;
  onClose: () => void;
  onSaved: () => void;
}

const PPE_ITEMS = ["helmet", "jacket", "gloves", "shoes", "mask"];

export function AiConfigModal({ editing, onClose, onSaved }: Props) {
  const [name, setName] = useState(editing?.name || "");
  const [rtspUrl, setRtspUrl] = useState(editing?.rtsp_url || "");
  const [aiModules, setAiModules] = useState<string[]>(editing?.ai_modules || ["anpr"]);
  const [opts, setOpts] = useState<AIOptions>(
    editing?.ai_options || {
      ppe_rules: { helmet: "both", jacket: "both", gloves: "both", shoes: "both", mask: "off" },
      ppe_violations_only: false,
      object_classes: [],
      count_classes: COUNT_VEHICLES.map((v) => v.id),
      traffic_rules: ["wrong_way", "overtake"],
      traffic_direction: "down",
      traffic_anpr: true,
      parking_rules: ["no_parking", "wrong_parking"],
      parking_dwell_sec: 10,
      parking_anpr: true,
      intrusion_targets: ["person"],
      in_out_classes: COUNT_VEHICLES.map((v) => v.id),
      in_out_record: true,
    }
  );
  const [objSearch, setObjSearch] = useState("");
  const [customObj, setCustomObj] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  const toggleAi = (id: string) => {
    setAiModules((prev) => (prev.includes(id) ? (prev.length > 1 ? prev.filter((x) => x !== id) : prev) : [...prev, id]));
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadVideo(file);
      setRtspUrl(res.video_url);
      if (!name.trim()) setName(file.name.replace(/\.[^/.]+$/, ""));
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const toggleListOpt = (key: "count_classes" | "in_out_classes" | "intrusion_targets" | "traffic_rules" | "parking_rules", val: string) => {
    const cur = new Set(opts[key] || []);
    if (cur.has(val)) cur.delete(val);
    else cur.add(val);
    setOpts({ ...opts, [key]: Array.from(cur) });
  };

  const toggleObjectClass = (cls: string) => {
    const cur = new Set((opts.object_classes || []).map((s) => s.toLowerCase()));
    if (cur.has(cls)) cur.delete(cls);
    else cur.add(cls);
    setOpts({ ...opts, object_classes: Array.from(cur) });
  };

  const addCustomObject = () => {
    const clean = customObj.trim().toLowerCase();
    if (!clean) return;
    const cur = new Set((opts.object_classes || []).map((s) => s.toLowerCase()));
    cur.add(clean);
    setOpts({ ...opts, object_classes: Array.from(cur) });
    setCustomObj("");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setSaving(true);
    try {
      const payload = {
        name: name.trim() || "Camera",
        rtsp_url: rtspUrl.trim(),
        enabled: editing ? editing.enabled : true,
        ai_modules: aiModules,
        ai_options: opts,
      };
      if (editing) await api.updateCamera(editing.id, payload);
      else await api.addCamera(payload);
      onSaved();
      onClose();
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : "Failed to save camera");
    } finally {
      setSaving(false);
    }
  };

  const allObjTags = Array.from(new Set([...(opts.object_classes || []), ...COCO_80_CLASSES, ...CUSTOM_EXTRA_OBJECTS]));
  const filteredObjs = objSearch.trim()
    ? allObjTags.filter((t) => t.toLowerCase().includes(objSearch.trim().toLowerCase()))
    : allObjTags.slice(0, 36);

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-[#111827] border border-gray-800 rounded-2xl max-w-4xl w-full max-h-[92vh] overflow-y-auto p-6 space-y-5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-gray-800 pb-3">
          <h3 className="text-base font-bold text-white">{editing ? `Edit Camera: ${editing.name}` : "Add Camera / Video Source"}</h3>
          <button onClick={onClose} className="p-1.5 rounded-lg bg-gray-800 text-gray-300 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5">
          {/* Source Inputs */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              type="text"
              placeholder="Camera / Source Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              placeholder="RTSP / YouTube / HTTP / Uploaded URL"
              value={rtspUrl}
              onChange={(e) => setRtspUrl(e.target.value)}
              required
              className="md:col-span-2 bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>

          <div className="flex items-center gap-3">
            <label className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-blue-500/15 border border-blue-500/30 text-blue-400 text-xs font-medium cursor-pointer hover:bg-blue-500/25">
              <Upload className="w-3.5 h-3.5" />
              {uploading ? "Uploading..." : "Upload Local Video (.mp4/.avi/.mkv)"}
              <input type="file" accept="video/*" onChange={handleUpload} className="hidden" />
            </label>
          </div>

          {/* 13 AI Modules Grid */}
          <div>
            <label className="block text-xs font-semibold text-gray-300 mb-2">Select AI Analytics Modules</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {AI_MODULES.map((m) => {
                const active = aiModules.includes(m.id);
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => toggleAi(m.id)}
                    className={`text-left p-2.5 rounded-xl border transition ${
                      active
                        ? "bg-emerald-500/10 border-emerald-500/50 text-white"
                        : "bg-[#090d16] border-gray-800 text-gray-400 hover:border-gray-700"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold" style={{ color: active ? m.color : undefined }}>
                        {m.label}
                      </span>
                      <span className={`w-2.5 h-2.5 rounded-full ${active ? "bg-emerald-400" : "bg-gray-700"}`} />
                    </div>
                    <p className="text-[11px] text-gray-400 mt-0.5 line-clamp-1">{m.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Conditional Sub-Options */}
          {aiModules.includes("ppe") && (
            <div className="bg-[#090d16] border border-blue-500/30 rounded-xl p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-blue-400">PPE Compliance Rules</span>
                <label className="text-xs text-amber-300 flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={Boolean(opts.ppe_violations_only)}
                    onChange={(e) => setOpts({ ...opts, ppe_violations_only: e.target.checked })}
                  />
                  Alerts Only (Missing PPE)
                </label>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                {PPE_ITEMS.map((item) => (
                  <div key={item} className="text-xs">
                    <div className="capitalize text-gray-400 mb-1">{item}</div>
                    <select
                      value={opts.ppe_rules?.[item] || "both"}
                      onChange={(e) =>
                        setOpts({
                          ...opts,
                          ppe_rules: { ...(opts.ppe_rules || {}), [item]: e.target.value as "both" | "without" | "with" | "off" },
                        })
                      }
                      className="w-full bg-[#111827] border border-gray-700 rounded px-2 py-1 text-xs text-white"
                    >
                      <option value="both">With &amp; Without</option>
                      <option value="without">Without Only</option>
                      <option value="with">With Only</option>
                      <option value="off">Off</option>
                    </select>
                  </div>
                ))}
              </div>
            </div>
          )}

          {aiModules.includes("object") && (
            <div className="bg-[#090d16] border border-amber-500/30 rounded-xl p-3 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-amber-400">
                  Object Detection Filter ({opts.object_classes?.length ? `${opts.object_classes.length} selected` : "All 80+ COCO"})
                </span>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-gray-500 absolute left-2 top-2" />
                    <input
                      type="text"
                      value={objSearch}
                      onChange={(e) => setObjSearch(e.target.value)}
                      placeholder="Search objects..."
                      className="bg-[#111827] border border-gray-700 rounded pl-7 pr-2 py-1 text-xs text-white w-36"
                    />
                  </div>
                  <input
                    type="text"
                    value={customObj}
                    onChange={(e) => setCustomObj(e.target.value)}
                    placeholder="Custom (e.g. dustbin)"
                    className="bg-[#111827] border border-gray-700 rounded px-2 py-1 text-xs text-white w-36"
                  />
                  <button type="button" onClick={addCustomObject} className="px-2.5 py-1 rounded bg-blue-600 text-xs text-white">
                    + Add
                  </button>
                  <button
                    type="button"
                    onClick={() => setOpts({ ...opts, object_classes: [] })}
                    className="px-2 py-1 rounded bg-gray-800 text-xs text-gray-300"
                  >
                    All COCO
                  </button>
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto pt-1">
                {filteredObjs.map((tag) => {
                  const sel = (opts.object_classes || []).includes(tag);
                  return (
                    <button
                      key={tag}
                      type="button"
                      onClick={() => toggleObjectClass(tag)}
                      className={`text-[11px] px-2.5 py-0.5 rounded-full border ${
                        sel
                          ? "bg-emerald-500/20 border-emerald-500 text-emerald-300"
                          : "bg-[#111827] border-gray-800 text-gray-400"
                      }`}
                    >
                      {tag}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {aiModules.includes("count") && (
            <div className="bg-[#090d16] border border-emerald-500/30 rounded-xl p-3">
              <div className="text-xs font-semibold text-emerald-400 mb-2">Count Filter (People &amp; Vehicles)</div>
              <div className="flex flex-wrap gap-3">
                {COUNT_VEHICLES.map((v) => (
                  <label key={v.id} className="text-xs text-gray-300 flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={(opts.count_classes || []).includes(v.id)}
                      onChange={() => toggleListOpt("count_classes", v.id)}
                    />
                    {v.label}
                  </label>
                ))}
              </div>
            </div>
          )}

          {aiModules.includes("in_out") && (
            <div className="bg-[#090d16] border border-teal-500/30 rounded-xl p-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-teal-400">2-Lane IN / OUT Targets</span>
                <label className="text-xs text-amber-300 flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={opts.in_out_record !== false}
                    onChange={(e) => setOpts({ ...opts, in_out_record: e.target.checked })}
                  />
                  Save Crossing Pic &amp; Clip
                </label>
              </div>
              <div className="flex flex-wrap gap-3">
                {COUNT_VEHICLES.map((v) => (
                  <label key={v.id} className="text-xs text-gray-300 flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={(opts.in_out_classes || []).includes(v.id)}
                      onChange={() => toggleListOpt("in_out_classes", v.id)}
                    />
                    {v.label}
                  </label>
                ))}
              </div>
            </div>
          )}

          {aiModules.includes("traffic") && (
            <div className="bg-[#090d16] border border-orange-500/30 rounded-xl p-3 flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-orange-400">Traffic Rules:</span>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={(opts.traffic_rules || []).includes("wrong_way")}
                  onChange={() => toggleListOpt("traffic_rules", "wrong_way")}
                />
                Wrong Way
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={(opts.traffic_rules || []).includes("overtake")}
                  onChange={() => toggleListOpt("traffic_rules", "overtake")}
                />
                Illegal Overtake
              </label>
              <select
                value={opts.traffic_direction || "down"}
                onChange={(e) => setOpts({ ...opts, traffic_direction: e.target.value as "up" | "down" | "left" | "right" })}
                className="bg-[#111827] border border-gray-700 rounded px-2 py-1 text-white"
              >
                <option value="down">Allowed: Down</option>
                <option value="up">Allowed: Up</option>
                <option value="left">Allowed: Left</option>
                <option value="right">Allowed: Right</option>
              </select>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={opts.traffic_anpr !== false}
                  onChange={(e) => setOpts({ ...opts, traffic_anpr: e.target.checked })}
                />
                Auto-ANPR
              </label>
            </div>
          )}

          {aiModules.includes("parking") && (
            <div className="bg-[#090d16] border border-yellow-500/30 rounded-xl p-3 flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-yellow-400">Parking Rules:</span>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={(opts.parking_rules || []).includes("no_parking")}
                  onChange={() => toggleListOpt("parking_rules", "no_parking")}
                />
                No-Parking Zone
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={(opts.parking_rules || []).includes("wrong_parking")}
                  onChange={() => toggleListOpt("parking_rules", "wrong_parking")}
                />
                Wrong Parking
              </label>
              <select
                value={opts.parking_dwell_sec || 10}
                onChange={(e) => setOpts({ ...opts, parking_dwell_sec: Number(e.target.value) })}
                className="bg-[#111827] border border-gray-700 rounded px-2 py-1 text-white"
              >
                <option value={5}>Dwell: 5s</option>
                <option value={10}>Dwell: 10s</option>
                <option value={20}>Dwell: 20s</option>
                <option value={30}>Dwell: 30s</option>
                <option value={60}>Dwell: 60s</option>
              </select>
            </div>
          )}

          {aiModules.includes("intrusion") && (
            <div className="bg-[#090d16] border border-rose-500/30 rounded-xl p-3 flex flex-wrap items-center gap-4 text-xs">
              <span className="font-semibold text-rose-400">Intrusion Targets:</span>
              {["person", "vehicle", "animal"].map((t) => (
                <label key={t} className="flex items-center gap-1.5 capitalize">
                  <input
                    type="checkbox"
                    checked={(opts.intrusion_targets || []).includes(t)}
                    onChange={() => toggleListOpt("intrusion_targets", t)}
                  />
                  {t}
                </label>
              ))}
            </div>
          )}

          {err && <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2">{err}</div>}

          <div className="flex justify-end gap-2 pt-2 border-t border-gray-800">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg bg-gray-800 text-gray-300 text-xs font-medium">
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-gray-950 text-xs font-bold disabled:opacity-50"
            >
              {saving ? "Saving..." : editing ? "Save Changes" : "Add & Start Camera"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
