"use client";

import React, { useEffect, useState } from "react";
import { UserPlus, Trash2, Search, Globe, Sparkles, X, ZoomIn, ZoomOut, RotateCcw, Check } from "lucide-react";
import { api } from "@/lib/api";
import type { FaceProfile } from "@/lib/types";

const CATEGORY_PRESETS = [
  { label: "Indian Anchors", query: "indian television news anchor" },
  { label: "World Anchors", query: "world news anchor" },
  { label: "Indian Actors", query: "indian actor" },
  { label: "Chief Ministers", query: "chief minister" },
  { label: "Indian Ministers", query: "indian minister" },
  { label: "World Presidents & PMs", query: "world president prime minister" },
  { label: "Global Celebrities", query: "celebrity" },
];

export default function FacesPage() {
  const [faces, setFaces] = useState<FaceProfile[]>([]);
  const [name, setName] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [webNames, setWebNames] = useState("");
  const [catQuery, setCatQuery] = useState("");
  const [catMaxPeople, setCatMaxPeople] = useState(30);
  const [catSamples, setCatSamples] = useState(4);
  const [samplesCount, setSamplesCount] = useState(4);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [webBusy, setWebBusy] = useState(false);
  const [catStatus, setCatStatus] = useState<{
    running: boolean;
    query: string;
    done: number;
    total: number;
    current: string;
    enrolled_total: number;
  } | null>(null);
  const [previewFace, setPreviewFace] = useState<FaceProfile | null>(null);
  const [previewZoom, setPreviewZoom] = useState(1);
  const [renameText, setRenameText] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    const [res, st] = await Promise.all([api.listFaces(), api.getEnrollStatus()]);
    setFaces(res.faces || []);
    setCatStatus(st);
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (!catStatus?.running) return;
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, [catStatus?.running]);

  const openPreview = (f: FaceProfile) => {
    setPreviewFace(f);
    setPreviewZoom(1);
    setRenameText(f.name);
  };

  const handleRename = async () => {
    if (!previewFace || !renameText.trim()) return;
    await api.renameFace(previewFace.id, renameText.trim());
    setPreviewFace(null);
    await load();
  };

  const handleEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || files.length === 0) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await api.enrollFace(name.trim(), files);
      setName("");
      setFiles([]);
      setMsg(`Enrolled ${files.length} photo(s) successfully.`);
      await load();
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : "Failed to enroll face");
    } finally {
      setBusy(false);
    }
  };

  const handleWebAutoEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    const names = webNames
      .split(/[\n,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (names.length === 0) return;
    setWebBusy(true);
    setErr("");
    setMsg("");
    try {
      const res = await api.autoEnrollFaces(names, samplesCount);
      const summary = res.results.map((r) => `${r.name}: ${r.enrolled_count} enrolled`).join(" • ");
      setMsg(`Web Auto-Enroll complete — ${summary}`);
      setWebNames("");
      await load();
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : "Web auto-enroll failed");
    } finally {
      setWebBusy(false);
    }
  };

  const startCategoryEnroll = async (queryText: string) => {
    const q = queryText.trim();
    if (!q) return;
    setErr("");
    setMsg("");
    try {
      const res = await api.autoEnrollCategory(q, catMaxPeople, catSamples);
      setMsg(`Started bulk enrollment for "${q}" (${res.total} people, up to ${catSamples} angles each). Faces will appear below automatically...`);
      setCatQuery("");
      await load();
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : "Category auto-enroll failed");
    }
  };

  const handleDelete = async (f: FaceProfile) => {
    if (!confirm(`Remove this photo of "${f.name}" from FR Gallery?`)) return;
    await api.deleteFace(f.id);
    if (previewFace?.id === f.id) setPreviewFace(null);
    await load();
  };

  const handleDeletePerson = async (personName: string) => {
    if (!confirm(`Remove ALL enrolled photos of "${personName}"?`)) return;
    await api.deletePerson(personName);
    await load();
  };

  const filtered = faces.filter((f) => f.name.toLowerCase().includes(search.toLowerCase()));

  const grouped = filtered.reduce<Record<string, FaceProfile[]>>((acc, f) => {
    const key = f.name || "Unknown";
    if (!acc[key]) acc[key] = [];
    acc[key].push(f);
    return acc;
  }, {});

  return (
    <div className="space-y-6 max-w-6xl">
      {/* Bulk Category / Role Auto-Enroll */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-emerald-600" />
            Bulk Auto-Enroll by Role / Category (e.g. indian anchor, indian actor, world anchor)
          </h2>
          <span className="text-[11px] text-slate-500">Collects multi-angle faces (front + interview + side)</span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            startCategoryEnroll(catQuery);
          }}
          className="flex flex-wrap items-center gap-3"
        >
          <input
            type="text"
            placeholder="Type any role or topic (e.g. indian actor, indian anchor, world anchor)"
            value={catQuery}
            onChange={(e) => setCatQuery(e.target.value)}
            required
            className="flex-1 min-w-[240px] bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={catMaxPeople}
            onChange={(e) => setCatMaxPeople(Number(e.target.value))}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-xs text-slate-900"
          >
            <option value={20}>Up to 20 people</option>
            <option value={30}>Up to 30 people</option>
            <option value={50}>Up to 50 people</option>
          </select>
          <select
            value={catSamples}
            onChange={(e) => setCatSamples(Number(e.target.value))}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-xs text-slate-900"
          >
            <option value={3}>3 angles / person</option>
            <option value={4}>4 angles / person</option>
            <option value={5}>5 angles / person</option>
          </select>
          <button
            type="submit"
            disabled={Boolean(catStatus?.running)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50 shadow-sm"
          >
            <Search className="w-3.5 h-3.5" />
            {catStatus?.running ? `Enrolling ${catStatus.done}/${catStatus.total}...` : "Search & Enroll"}
          </button>
          {catStatus?.running && (
            <button
              type="button"
              onClick={async () => {
                await api.stopCategoryEnroll();
                setMsg("Stopped category auto-enrollment.");
                await load();
              }}
              className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm"
            >
              Stop
            </button>
          )}
        </form>

        <div className="flex flex-wrap gap-2">
          {CATEGORY_PRESETS.map((p) => (
            <button
              key={p.query}
              type="button"
              disabled={Boolean(catStatus?.running)}
              onClick={() => startCategoryEnroll(p.query)}
              className="text-xs px-3 py-1 rounded-full bg-slate-100 hover:bg-emerald-50 text-slate-700 hover:text-emerald-700 border border-slate-200 hover:border-emerald-200 font-medium disabled:opacity-50"
            >
              + {p.label}
            </button>
          ))}
        </div>

        {catStatus?.running && (
          <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-3 py-2 font-medium">
            Enrolling <strong>{catStatus.current}</strong> ({catStatus.done}/{catStatus.total}) • {catStatus.enrolled_total} multi-angle photos added so far...
          </div>
        )}
      </div>

      {/* Web / Google Images Auto-Enroll by Name */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Globe className="w-4 h-4 text-emerald-600" />
            Auto-Fetch &amp; Enroll by Specific Name(s)
          </h2>
          <span className="text-[11px] text-slate-500">Fetches front + 3/4 + side profile angles &amp; verifies identity</span>
        </div>
        <form onSubmit={handleWebAutoEnroll} className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Enter names (e.g. Rajat Sharma, Amitabh Bachchan, or single name Sachin)"
            value={webNames}
            onChange={(e) => setWebNames(e.target.value)}
            required
            className="flex-1 min-w-[260px] bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={samplesCount}
            onChange={(e) => setSamplesCount(Number(e.target.value))}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          >
            <option value={3}>3 angles / person</option>
            <option value={4}>4 angles / person</option>
            <option value={5}>5 angles / person</option>
            <option value={6}>6 angles / person</option>
          </select>
          <button
            type="submit"
            disabled={webBusy}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50 shadow-sm"
          >
            {webBusy ? "Fetching & Enrolling..." : "Fetch & Enroll Faces"}
          </button>
        </form>
      </div>

      {/* Manual Multi-Photo Upload */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
        <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <UserPlus className="w-4 h-4 text-emerald-600" />
          Manual Upload (Single or Multiple Photos per Person)
        </h2>
        <form onSubmit={handleEnroll} className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Person Full Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900 min-w-[220px]"
          />
          <input
            type="file"
            accept="image/*"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
            required
            className="text-xs text-slate-600"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold disabled:opacity-50 shadow-sm"
          >
            {busy ? "Enrolling..." : `+ Enroll ${files.length || ""} Photo(s)`}
          </button>
        </form>
        {msg && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-3 py-2">{msg}</div>}
        {err && <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3 py-2">{err}</div>}
      </div>

      {/* Gallery Grouped by Person */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-bold text-slate-900">
            Enrolled Identities ({Object.keys(grouped).length} people • {filtered.length} photos) — Click any photo to view full size
          </h3>
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name..."
              className="bg-white border border-slate-300 rounded-xl pl-9 pr-3 py-1.5 text-xs text-slate-900"
            />
          </div>
        </div>

        <div className="space-y-5">
          {Object.entries(grouped).map(([personName, items]) => (
            <div key={personName} className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-900">{personName}</span>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                    {items.length} sample(s)
                  </span>
                  <button
                    onClick={() => handleDeletePerson(personName)}
                    className="text-[11px] px-2 py-0.5 rounded-full bg-rose-50 text-rose-600 border border-rose-200 hover:bg-rose-100 font-medium"
                    title="Delete all photos of this person"
                  >
                    Remove Person
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-3">
                {items.map((f) => (
                  <div key={f.id} className="bg-white border border-slate-200 rounded-xl overflow-hidden flex flex-col hover:border-emerald-400 transition">
                    <button
                      type="button"
                      onClick={() => openPreview(f)}
                      className="w-full h-32 bg-slate-100 flex items-center justify-center overflow-hidden cursor-zoom-in"
                      title="Click to inspect full image"
                    >
                      <img src={f.image_url} alt={f.name} className="w-full h-full object-contain" />
                    </button>
                    <div className="px-2 py-1.5 flex items-center justify-between gap-1 border-t border-slate-100">
                      <span className="text-[10px] text-slate-500 truncate">{f.id}</span>
                      <button onClick={() => handleDelete(f)} className="text-rose-600 hover:text-rose-700" title="Remove photo">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
          {filtered.length === 0 && (
            <div className="text-center text-xs text-slate-400 py-8">No enrolled faces yet. Use Category Auto-Enroll, Web Auto-Fetch, or upload photos above.</div>
          )}
        </div>
      </div>

      {/* Click-to-Preview Face Lightbox Modal */}
      {previewFace && (
        <div
          className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setPreviewFace(null)}
        >
          <div
            className="bg-white border border-slate-200 rounded-2xl max-w-3xl w-full p-5 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">{previewFace.name}</h3>
                <p className="text-[11px] text-slate-500">{previewFace.id}</p>
              </div>
              <div className="flex items-center gap-2">
                <div className="flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-xl p-1">
                  <button
                    type="button"
                    onClick={() => setPreviewZoom((z) => Math.max(1, +(z - 0.5).toFixed(1)))}
                    className="p-1.5 text-slate-600 hover:text-slate-900"
                  >
                    <ZoomOut className="w-4 h-4" />
                  </button>
                  <span className="text-xs font-mono px-2 text-emerald-700 font-semibold">{Math.round(previewZoom * 100)}%</span>
                  <button
                    type="button"
                    onClick={() => setPreviewZoom((z) => Math.min(4, +(z + 0.5).toFixed(1)))}
                    className="p-1.5 text-slate-600 hover:text-slate-900"
                  >
                    <ZoomIn className="w-4 h-4" />
                  </button>
                  <button type="button" onClick={() => setPreviewZoom(1)} className="p-1.5 text-slate-500 hover:text-slate-900">
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(previewFace)}
                  className="p-2 rounded-xl bg-rose-50 text-rose-600 border border-rose-200 hover:bg-rose-100"
                  title="Delete this photo"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewFace(null)}
                  className="p-2 rounded-xl bg-slate-100 text-slate-600 hover:text-slate-900"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="h-[55vh] bg-slate-100 border border-slate-200 rounded-xl overflow-auto flex items-center justify-center">
              <img
                src={previewFace.image_url}
                alt={previewFace.name}
                style={{ transform: `scale(${previewZoom})`, transformOrigin: "center" }}
                className="max-w-full max-h-full object-contain transition-transform"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-200">
              <span className="text-xs font-semibold text-slate-700">Rename Identity:</span>
              <input
                type="text"
                value={renameText}
                onChange={(e) => setRenameText(e.target.value)}
                className="flex-1 min-w-[200px] bg-white border border-slate-300 rounded-xl px-3 py-1.5 text-xs text-slate-900"
              />
              <button
                type="button"
                onClick={handleRename}
                className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
              >
                <Check className="w-3.5 h-3.5" /> Save Name
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
