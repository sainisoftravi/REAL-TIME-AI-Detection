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
} from "lucide-react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({
  user: null,
  loading: true,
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
      <AuthContext.Provider value={{ user, loading, refreshUser, logout }}>
        {children}
      </AuthContext.Provider>
    );
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-[#090d16] flex items-center justify-center text-emerald-400">
        <div className="flex items-center gap-3 text-sm font-medium">
          <Activity className="w-5 h-5 animate-pulse" />
          Loading VisionAI Command Center...
        </div>
      </div>
    );
  }

  if (!user) return null;

  const visibleNav = NAV_ITEMS.filter((n) => n.roles.includes(user.role));

  return (
    <AuthContext.Provider value={{ user, loading, refreshUser, logout }}>
      <div className="min-h-screen bg-[#090d16] text-gray-100 flex">
        {/* Desktop Sidebar */}
        <aside className="hidden lg:flex lg:flex-col lg:w-64 bg-[#0d1320] border-r border-gray-800/80 shrink-0">
          <div className="h-16 px-5 flex items-center gap-3 border-b border-gray-800/80">
            <div className="w-9 h-9 rounded-lg bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400 font-bold">
              AI
            </div>
            <div>
              <div className="text-sm font-bold text-white tracking-wide">VisionAI NOC</div>
              <div className="text-[11px] text-emerald-400">13-Engine Real-Time Suite</div>
            </div>
          </div>

          <nav className="flex-1 p-3 space-y-1">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition ${
                    active
                      ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                      : "text-gray-400 hover:bg-gray-800/60 hover:text-gray-100"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="p-4 border-t border-gray-800/80">
            <div className="flex items-center justify-between gap-2 bg-[#111827] border border-gray-800 rounded-lg p-2.5">
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white truncate">{user.full_name}</div>
                <div className="text-[11px] text-emerald-400 uppercase tracking-wider">{user.role}</div>
              </div>
              <button
                onClick={logout}
                title="Sign Out"
                className="p-1.5 rounded-md text-gray-400 hover:text-red-400 hover:bg-red-500/10"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
            <aside className="relative w-64 bg-[#0d1320] border-r border-gray-800 flex flex-col z-10">
              <div className="h-16 px-4 flex items-center justify-between border-b border-gray-800">
                <span className="font-bold text-emerald-400">VisionAI NOC</span>
                <button onClick={() => setMobileOpen(false)} className="p-1 text-gray-400">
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
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium ${
                        active ? "bg-emerald-500/15 text-emerald-400" : "text-gray-400 hover:bg-gray-800"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
              <div className="p-3 border-t border-gray-800">
                <button
                  onClick={logout}
                  className="w-full flex items-center justify-center gap-2 py-2 rounded-lg bg-red-500/15 text-red-400 text-sm font-medium"
                >
                  <LogOut className="w-4 h-4" /> Sign Out
                </button>
              </div>
            </aside>
          </div>
        )}

        {/* Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="h-14 px-4 lg:px-6 bg-[#0d1320]/90 backdrop-blur border-b border-gray-800/80 flex items-center justify-between sticky top-0 z-30">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileOpen(true)}
                className="lg:hidden p-1.5 rounded-md text-gray-300 hover:bg-gray-800"
              >
                <Menu className="w-5 h-5" />
              </button>
              <span className="text-sm font-semibold text-gray-200">
                {NAV_ITEMS.find((n) => n.href === pathname)?.label || "VisionAI Platform"}
              </span>
            </div>
            <div className="flex items-center gap-3">
              <span className="hidden sm:inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                Live Engine Online
              </span>
              <span className="text-xs text-gray-400 hidden md:inline">
                Signed in as <strong className="text-gray-200">{user.username}</strong>
              </span>
            </div>
          </header>

          <main className="flex-1 p-4 lg:p-6 overflow-x-hidden">{children}</main>
        </div>
      </div>
    </AuthContext.Provider>
  );
}
