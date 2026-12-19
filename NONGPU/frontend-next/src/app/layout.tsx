import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "VisionAI Enterprise — Real-Time Multi-AI Video Analytics",
  description: "Enterprise ANPR, PPE, Object, FR, Counting, Fire, Weapon, Behavior, Traffic, Parking & Intrusion Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
