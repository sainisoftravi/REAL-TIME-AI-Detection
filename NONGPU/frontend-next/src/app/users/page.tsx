"use client";

import React, { useEffect, useState } from "react";
import { UserPlus, Trash2, Shield, CheckCircle2, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { User, UserRole } from "@/lib/types";
import { useAuth } from "@/components/layout/AppShell";

export default function UsersPage() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("operator");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = async () => {
    try {
      const res = await api.listUsers();
      setUsers(res.users);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load users");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    try {
      await api.createUser({ username, full_name: fullName, role, password });
      setUsername("");
      setFullName("");
      setPassword("");
      setMsg("User created successfully.");
      await load();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to create user");
    }
  };

  const handleToggleActive = async (u: User) => {
    await api.updateUser(u.id, { active: !u.active });
    await load();
  };

  const handleRoleChange = async (u: User, newRole: UserRole) => {
    await api.updateUser(u.id, { role: newRole });
    await load();
  };

  const handleDelete = async (u: User) => {
    if (!confirm(`Delete user "${u.username}"?`)) return;
    try {
      await api.deleteUser(u.id);
      await load();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Delete failed");
    }
  };

  if (currentUser?.role !== "admin") {
    return (
      <div className="bg-white border border-rose-200 rounded-2xl p-6 text-rose-700 text-sm shadow-sm">
        Admin privileges are required to manage users.
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm">
        <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
          <UserPlus className="w-4 h-4 text-emerald-600" />
          Add New User
        </h2>
        <form onSubmit={handleCreate} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <input
            type="text"
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <input
            type="text"
            placeholder="Full Name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as UserRole)}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          >
            <option value="admin">Admin (Full Control)</option>
            <option value="operator">Operator (Monitor &amp; Tag)</option>
            <option value="viewer">Viewer (Read-Only)</option>
          </select>
          <input
            type="password"
            placeholder="Password (min 4 chars)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={4}
            className="bg-white border border-slate-300 rounded-xl px-3 py-2 text-sm text-slate-900"
          />
          <button
            type="submit"
            className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-xl px-4 py-2 text-sm shadow-sm"
          >
            + Create User
          </button>
        </form>
        {msg && <p className="text-xs text-emerald-700 mt-3">{msg}</p>}
        {err && <p className="text-xs text-rose-700 mt-3">{err}</p>}
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Shield className="w-4 h-4 text-emerald-600" />
            Registered Users ({users.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-500 text-xs uppercase border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Username</th>
                <th className="px-4 py-3">Full Name</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Login</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-semibold text-slate-900">{u.username}</td>
                  <td className="px-4 py-3 text-slate-600">{u.full_name}</td>
                  <td className="px-4 py-3">
                    <select
                      value={u.role}
                      disabled={u.id === currentUser?.id}
                      onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                      className="bg-white border border-slate-300 rounded-lg px-2 py-1 text-xs text-slate-800 disabled:opacity-50"
                    >
                      <option value="admin">admin</option>
                      <option value="operator">operator</option>
                      <option value="viewer">viewer</option>
                    </select>
                  </td>
                  <td className="px-4 py-3">
                    <button
                      disabled={u.id === currentUser?.id}
                      onClick={() => handleToggleActive(u)}
                      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                        u.active
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                          : "bg-slate-100 text-slate-600 border-slate-200"
                      }`}
                    >
                      {u.active ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                      {u.active ? "Active" : "Disabled"}
                    </button>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">{u.last_login || "Never"}</td>
                  <td className="px-4 py-3 text-right">
                    {u.id !== currentUser?.id && (
                      <button
                        onClick={() => handleDelete(u)}
                        className="p-1.5 rounded-lg text-rose-600 hover:bg-rose-50"
                        title="Delete User"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
