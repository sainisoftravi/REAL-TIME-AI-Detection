import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "VisionAI NOC — Real-Time Multi-AI Video Analytics",
  description: "Enterprise ANPR, PPE, Object, FR, Counting, Fire, Weapon, Behavior, Traffic, Parking & Intrusion Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
