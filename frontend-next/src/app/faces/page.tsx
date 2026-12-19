"use client";

import React, { useEffect, useState } from "react";
import { UserPlus, Trash2, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { FaceProfile } from "@/lib/types";

export default function FacesPage() {
  const [faces, setFaces] = useState<FaceProfile[]>([]);
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const res = await api.listFaces();
    setFaces(res.faces || []);
  };

  useEffect(() => {
    load();
  }, []);

  const handleEnroll = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !file) return;
    setBusy(true);
    try {
      await api.enrollFace(name.trim(), file);
      setName("");
      setFile(null);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (f: FaceProfile) => {
    if (!confirm(`Remove "${f.name}" from FR Gallery?`)) return;
    await api.deleteFace(f.filename);
    await load();
  };

  const filtered = faces.filter((f) => f.name.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="bg-[#111827] border border-gray-800 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-4">
          <UserPlus className="w-4 h-4 text-purple-400" />
          Enroll Face into Recognition Gallery
        </h2>
        <form onSubmit={handleEnroll} className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            placeholder="Person Full Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white min-w-[220px]"
          />
          <input
            type="file"
            accept="image/*"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            required
            className="text-xs text-gray-300"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-gray-950 text-xs font-bold disabled:opacity-50"
          >
            {busy ? "Enrolling..." : "+ Enroll Face"}
          </button>
        </form>
      </div>

      <div className="bg-[#111827] border border-gray-800 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-white">Enrolled Identities ({filtered.length})</h3>
          <div className="relative">
            <Search className="w-4 h-4 text-gray-500 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name..."
              className="bg-[#090d16] border border-gray-700 rounded-lg pl-9 pr-3 py-1.5 text-xs text-white"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4">
          {filtered.map((f) => (
            <div key={f.filename} className="bg-[#090d16] border border-gray-800 rounded-xl overflow-hidden flex flex-col">
              <img src={f.image_url} alt={f.name} className="w-full h-36 object-cover bg-black" />
              <div className="p-2.5 flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-white truncate">{f.name}</span>
                <button onClick={() => handleDelete(f)} className="text-red-400 hover:text-red-300" title="Remove">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
