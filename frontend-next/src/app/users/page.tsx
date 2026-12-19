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
      <div className="bg-[#111827] border border-red-500/30 rounded-xl p-6 text-red-400 text-sm">
        Admin privileges are required to manage users.
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl">
      <div className="bg-[#111827] border border-gray-800 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-4">
          <UserPlus className="w-4 h-4 text-emerald-400" />
          Add New User
        </h2>
        <form onSubmit={handleCreate} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <input
            type="text"
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
          />
          <input
            type="text"
            placeholder="Full Name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
          />
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as UserRole)}
            className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
          >
            <option value="admin">Admin (Full Control)</option>
            <option value="operator">Operator (Monitor & Tag)</option>
            <option value="viewer">Viewer (Read-Only)</option>
          </select>
          <input
            type="password"
            placeholder="Password (min 4 chars)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={4}
            className="bg-[#090d16] border border-gray-700 rounded-lg px-3 py-2 text-sm text-white"
          />
          <button
            type="submit"
            className="bg-emerald-500 hover:bg-emerald-400 text-gray-950 font-semibold rounded-lg px-4 py-2 text-sm"
          >
            + Create User
          </button>
        </form>
        {msg && <p className="text-xs text-emerald-400 mt-3">{msg}</p>}
        {err && <p className="text-xs text-red-400 mt-3">{err}</p>}
      </div>

      <div className="bg-[#111827] border border-gray-800 rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-800 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Shield className="w-4 h-4 text-blue-400" />
            Registered Users ({users.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[#090d16] text-gray-400 text-xs uppercase">
              <tr>
                <th className="px-4 py-3">Username</th>
                <th className="px-4 py-3">Full Name</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Login</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-gray-800/30">
                  <td className="px-4 py-3 font-medium text-white">{u.username}</td>
                  <td className="px-4 py-3 text-gray-300">{u.full_name}</td>
                  <td className="px-4 py-3">
                    <select
                      value={u.role}
                      disabled={u.id === currentUser?.id}
                      onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                      className="bg-[#090d16] border border-gray-700 rounded px-2 py-1 text-xs text-gray-200 disabled:opacity-50"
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
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${
                        u.active
                          ? "bg-emerald-500/15 text-emerald-400"
                          : "bg-gray-700 text-gray-400"
                      }`}
                    >
                      {u.active ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                      {u.active ? "Active" : "Disabled"}
                    </button>
                  </td>
                  <td className="px-4 py-3 text-xs text-gray-400">{u.last_login || "Never"}</td>
                  <td className="px-4 py-3 text-right">
                    {u.id !== currentUser?.id && (
                      <button
                        onClick={() => handleDelete(u)}
                        className="p-1.5 rounded-md text-red-400 hover:bg-red-500/15"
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
