"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  Video,
  ShieldAlert,
  UserCheck,
  Users,
  Settings,
  LogOut,
  Menu,
  X,
  Activity,
  Volume2,
  VolumeX,
  RefreshCw,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  soundEnabled: boolean;
  setSoundEnabled: (v: boolean) => void;
  pollMs: number;
  setPollMs: (ms: number) => void;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({
  user: null,
  loading: true,
  soundEnabled: false,
  setSoundEnabled: () => {},
  pollMs: 2000,
  setPollMs: () => {},
  refreshUser: async () => {},
  logout: async () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard, roles: ["admin", "operator", "viewer"] },
  { href: "/cameras", label: "Cameras & AI", icon: Video, roles: ["admin", "operator", "viewer"] },
  { href: "/detections", label: "Detections", icon: ShieldAlert, roles: ["admin", "operator", "viewer"] },
  { href: "/faces", label: "Face Gallery", icon: UserCheck, roles: ["admin", "operator"] },
  { href: "/users", label: "User Management", icon: Users, roles: ["admin"] },
  { href: "/settings", label: "System Settings", icon: Settings, roles: ["admin"] },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(false);
  const [pollMs, setPollMs] = useState(2000);

  const refreshUser = async () => {
    try {
      const res = await api.me();
      setUser(res.user);
    } catch {
      setUser(null);
      if (pathname !== "/login") {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, [pathname]);

  const logout = async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      router.replace("/login");
    }
  };

  if (pathname === "/login") {
    return (
      <AuthContext.Provider value={{ user, loading, soundEnabled, setSoundEnabled, pollMs, setPollMs, refreshUser, logout }}>
        {children}
      </AuthContext.Provider>
    );
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-emerald-700">
        <div className="flex items-center gap-3 text-sm font-medium bg-white px-5 py-3 rounded-xl border border-slate-200 shadow-sm">
          <Activity className="w-5 h-5 animate-pulse text-emerald-600" />
          Loading VisionAI Enterprise...
        </div>
      </div>
    );
  }

  if (!user) return null;

  const visibleNav = NAV_ITEMS.filter((n) => n.roles.includes(user.role));

  return (
    <AuthContext.Provider value={{ user, loading, soundEnabled, setSoundEnabled, pollMs, setPollMs, refreshUser, logout }}>
      <div className="min-h-screen bg-slate-50 text-slate-900 flex">
        {/* Desktop Sidebar */}
        <aside
          className={`hidden lg:flex lg:flex-col bg-white border-r border-slate-200 shrink-0 transition-all duration-200 ${
            collapsed ? "lg:w-20" : "lg:w-64"
          }`}
        >
          <div className="h-16 px-4 flex items-center justify-between border-b border-slate-200">
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-9 h-9 rounded-xl bg-emerald-600 text-white flex items-center justify-center font-bold text-sm shadow-sm shrink-0">
                AI
              </div>
              {!collapsed && (
                <div className="min-w-0">
                  <div className="text-sm font-bold text-slate-900 tracking-tight truncate">VisionAI Suite</div>
                  <div className="text-[11px] text-emerald-600 font-medium">13-Engine Analytics</div>
                </div>
              )}
            </div>
            <button
              onClick={() => setCollapsed((c) => !c)}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              title={collapsed ? "Expand Sidebar" : "Collapse Sidebar"}
            >
              {collapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
            </button>
          </div>

          <nav className="flex-1 p-3 space-y-1">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  title={collapsed ? item.label : undefined}
                  className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                    active
                      ? "bg-emerald-50 text-emerald-700 border border-emerald-200 shadow-sm"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${active ? "text-emerald-600" : "text-slate-500"}`} />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </Link>
              );
            })}
          </nav>

          <div className="p-3 border-t border-slate-200">
            <div className="flex items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-xl p-2.5">
              {!collapsed && (
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-slate-900 truncate">{user.full_name}</div>
                  <div className="text-[10px] font-semibold text-emerald-700 uppercase tracking-wider">{user.role}</div>
                </div>
              )}
              <button
                onClick={logout}
                title="Sign Out"
                className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 mx-auto"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
            <aside className="relative w-64 bg-white border-r border-slate-200 flex flex-col z-10 shadow-xl">
              <div className="h-16 px-4 flex items-center justify-between border-b border-slate-200">
                <span className="font-bold text-slate-900">VisionAI Suite</span>
                <button onClick={() => setMobileOpen(false)} className="p-1 text-slate-500">
                  <X className="w-5 h-5" />
                </button>
              </div>
              <nav className="flex-1 p-3 space-y-1">
                {visibleNav.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium ${
                        active ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
              <div className="p-3 border-t border-slate-200">
                <button
                  onClick={logout}
                  className="w-full flex items-center justify-center gap-2 py-2 rounded-xl bg-rose-50 text-rose-600 border border-rose-200 text-sm font-medium"
                >
                  <LogOut className="w-4 h-4" /> Sign Out
                </button>
              </div>
            </aside>
          </div>
        )}

        {/* Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="h-16 px-4 lg:px-6 bg-white/95 backdrop-blur border-b border-slate-200 flex items-center justify-between sticky top-0 z-30">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileOpen(true)}
                className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              >
                <Menu className="w-5 h-5" />
              </button>
              <h1 className="text-base font-bold text-slate-900">
                {NAV_ITEMS.find((n) => n.href === pathname)?.label || "VisionAI Suite"}
              </h1>
            </div>

            <div className="flex items-center gap-2.5">
              {/* Refresh Rate Selector */}
              <div className="hidden sm:flex items-center gap-1.5 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1 text-xs text-slate-600">
                <RefreshCw className="w-3.5 h-3.5 text-emerald-600" />
                <select
                  value={pollMs}
                  onChange={(e) => setPollMs(Number(e.target.value))}
                  className="bg-transparent font-medium text-slate-700 focus:outline-none"
                  title="Live Sync Interval"
                >
                  <option value={1500}>1.5s Live</option>
                  <option value={2000}>2s Live</option>
                  <option value={5000}>5s Eco</option>
                  <option value={0}>Paused</option>
                </select>
              </div>

              {/* Alert Sound Toggle */}
              <button
                onClick={() => setSoundEnabled(!soundEnabled)}
                className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border font-medium transition ${
                  soundEnabled
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
                title="Toggle Critical Alert Chime"
              >
                {soundEnabled ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                <span className="hidden md:inline">{soundEnabled ? "Alerts On" : "Muted"}</span>
              </button>

              <span className="hidden md:inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                Engine Online
              </span>
            </div>
          </header>

          <main className="flex-1 p-4 lg:p-6 overflow-x-hidden">{children}</main>
        </div>
      </div>
    </AuthContext.Provider>
  );
}
