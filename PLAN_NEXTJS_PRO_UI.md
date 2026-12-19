# Plan: Professional Next.js UI/UX & Management Suite (`frontend-next`)

## 1. Objective
Upgrade the platform's UI from the single-page vanilla HTML/JS dashboard to a **professional, enterprise-grade Next.js 15 (App Router + TypeScript + Tailwind CSS)** web application with:
- **Executive Analytics Dashboard** (live KPIs, vehicle/people breakdown, hourly charts, multi-camera wall, live alert ticker)
- **Camera & Source Management** (RTSP / YouTube / HTTP / Video Upload, Multi-ROI Polygon Studio, Per-Camera AI Module & Sub-Option Wizard, VOD Playback Controls)
- **Detection & Evidence Management** (search, multi-filter, Pan/Zoom inspector, MP4 clip playback, CSV/evidence export, verify/delete)
- **Face Recognition (FR) Gallery Management** (enroll, tag VIP/Watchlist, search, delete)
- **User Management & Role-Based Access Control (RBAC)** (`Admin`, `Operator`, `Viewer` with JWT + SQLite auth)
- **System Settings & Telemetry** (confidence thresholds, GPU/CPU status, storage retention)

---

## 2. Architecture & Docker Integration

### 2.1 Zero-CORS Single-Command Setup (`docker-compose.yml`)
- **Backend (`realtime-ai`):** Remains on FastAPI (`http://127.0.0.1:8090`). Legacy `/` UI stays untouched as a fallback.
- **Frontend (`frontend-next`):** Next.js 15 standalone production server running on port **`3000`** (`http://<server-ip>:3000`).
- **API & Stream Proxying (`next.config.ts`):**
  - Next.js `rewrites` proxy `/api/*`, `/video_feed/*`, `/captures/*`, and `/faces/*` directly to `http://127.0.0.1:8090/*`.
  - **Benefit:** Zero CORS issues, single URL for users (`:3000`), works identically on both **GPU** and **`NONGPU`** Docker Compose setups.

### 2.2 Folder Structure
```text
REAL-TIME-AI/
├── backend/
│   ├── api/
│   │   ├── auth.py              # NEW: /api/auth/login, /api/auth/me, /api/users/* (RBAC)
│   │   ├── events.py            # ENHANCED: pagination, search, filters, CSV export, delete/verify
│   │   ├── system.py            # NEW: /api/system/stats (GPU/CPU/Disk/Retention)
│   │   └── ...
│   └── core/
│       └── db.py                # NEW: Lightweight SQLite (users + persistent detection history)
└── frontend-next/               # NEW: Next.js 15 App Router + TypeScript + Tailwind CSS
    ├── Dockerfile
    ├── next.config.ts
    ├── package.json
    └── src/
        ├── app/
        │   ├── login/page.tsx           # Branded Login screen
        │   ├── page.tsx                 # Executive Dashboard (KPIs, Charts, Camera Wall, Alerts)
        │   ├── cameras/page.tsx         # Camera Management + ROI Drawer + AI Config Wizard
        │   ├── detections/page.tsx      # Detection History + Filters + Inspector + CSV Export
        │   ├── faces/page.tsx           # FR Gallery Management
        │   ├── users/page.tsx           # User & Role Management (Admin only)
        │   └── settings/page.tsx        # Confidence, Hardware Health, Storage Retention
        ├── components/
        │   ├── layout/Sidebar.tsx       # Collapsible NOC Sidebar + Role-aware nav
        │   ├── layout/Topbar.tsx        # Live status, Alert Sound toggle, User menu
        │   ├── cameras/RoiStudio.tsx    # Interactive Polygon & IN/OUT Zone Drawer
        │   ├── cameras/AiConfigModal.tsx# 13 AI Modules + Per-AI Sub-Options
        │   ├── detections/InspectorModal.tsx # Pan/Zoom Context + Crop + MP4 Clip + Download
        │   └── charts/AnalyticsCharts.tsx    # Hourly & Vehicle Breakdown charts
        └── lib/
            ├── api.ts                   # Typed API client
            └── auth.ts                  # Session & RBAC helpers
```

---

## 3. Page-by-Page Design & Features

### 3.1 Executive Dashboard (`/`)
- **Top KPI Strip:** Active Cameras (`Online / Total`), Total Detections Today, Critical Alerts (`Fire / Weapon / Fight / Intrusion`), Live People & Vehicle Counts (`Cars`, `Bikes`, `Scooty`, `Auto`, `E-Rickshaw`, `Bus`, `Truck`), IN/OUT Net Count.
- **Live Camera Wall:** Switchable `1×1`, `2×2`, `3×3`, `4×4` grid with fullscreen focus, live HUD overlays, and VOD scrubber bar for uploaded/YouTube videos.
- **Analytics Charts (`Recharts`):**
  - Hourly Detection Trend (area/bar chart).
  - Detections by AI Module & Vehicle Type breakdown (donut/bar chart).
- **Live Alert Ticker:** Real-time right-hand feed of latest detections with severity badges (`CRITICAL` red, `WARNING` amber, `INFO` emerald) and optional browser alert chime.

### 3.2 Camera & AI Management (`/cameras`)
- **Camera Table & Cards:** Name, Source Type badge (`RTSP`, `YouTube`, `File`, `HTTP`), Status (`Live` / `Paused`), Active AI pills, ROI count, and quick actions (`Edit`, `Draw ROI`, `Pause/Resume`, `Delete`).
- **Add / Edit Camera + AI Selection Wizard:**
  - Select any combination of the **13 AI modules**: `ANPR`, `PPE`, `Object`, `FR`, `Count`, `Fire`, `Weapon`, `Emotion`, `Behavior/Fight`, `Traffic`, `Parking`, `Intrusion`, `IN/OUT`.
  - Dynamic sub-option panels:
    - **PPE:** Per-item `With / Without / Both / Off` (`Helmet`, `Jacket`, `Gloves`, `Shoes`, `Mask`) + `Violations Only`.
    - **Object:** Searchable 80+ COCO chip selector + custom tags (`auto rickshaw`, `e-rickshaw`, `scooty`, `dustbin`, etc.).
    - **Count & IN/OUT:** Checkboxes for `Person`, `Car`, `Bike`, `Scooty`, `Auto-Rickshaw`, `E-Rickshaw`, `Bus`, `Truck`, `Bicycle`.
    - **Traffic / Parking / Intrusion:** Allowed direction, dwell timer, auto-ANPR toggle, target types.
- **ROI Polygon Studio:** Interactive HTML5 canvas over the live MJPEG feed to draw named polygons (e.g., `IN Lane`, `OUT Lane`, `No Parking`, `Laser Fence`), undo vertex, and delete individual zones.

### 3.3 Detection & Evidence Management (`/detections`)
- **Multi-Filter Toolbar:** Filter by AI Module, Camera, Zone, Alert Severity, Date/Time range, Minimum Confidence, and Keyword Search (e.g. plate `RJ14`, `SCORPIO`, `AUTO`, person name, weapon type).
- **Grid / Table View Toggle:** View as visual evidence cards or dense audit table.
- **Evidence Inspector Modal:** Synchronized Zoom/Pan on Context Picture & Subject/Plate Close-Up, H.264 MP4 Clip player, 1-click `.jpg`/`.mp4` download, and `Verify` / `False Positive` / `Delete` actions.
- **Export:** 1-click **Export CSV** of filtered detections.

### 3.4 Face Recognition (FR) Gallery (`/faces`)
- Enroll new faces with **Name**, **Tag/Role** (`Employee`, `VIP`, `Visitor`, `Watchlist`), and photo upload.
- Search, preview thumbnails, and remove enrolled faces.

### 3.5 User Management & RBAC (`/users`)
- **Roles:**
  - **Admin:** Full access (Users, Cameras, AI Config, Settings, Delete Detections).
  - **Operator:** Monitor Live Wall, Inspect/Verify/Export Detections, Manage FR Gallery, Control VOD Playback.
  - **Viewer:** Read-only access to Dashboard, Live Streams, and Detection History.
- **User CRUD:** Create user, assign role, reset password, activate/deactivate account, view last login.
- **Default Bootstrap:** Seeds `admin` / `admin123` on first startup if `users` table is empty (with a banner prompting password change).

### 3.6 System & Model Settings (`/settings`)
- Global Confidence & YOLO-World Confidence sliders.
- Live Hardware Telemetry card (GPU Name, VRAM usage, Temperature via `nvidia-smi` when available, plus CPU/RAM/Disk usage).
- Auto-cleanup retention setting (e.g. delete captures/clips older than 7 / 15 / 30 days).

---

## 4. Key Backend Enhancements & Suggestions
1. **Persistent SQLite Event Store (`/app/data/platform.db`):**
   - Currently detections are stored only in an in-memory `deque(maxlen=250)`, so history disappears on restart. Persisting events to SQLite enables real search, date filtering, dashboard charts, and CSV export.
2. **JWT Authentication Middleware:**
   - Protect mutating API routes (`/api/cameras`, `/api/users`, `/api/settings`) by role while keeping MJPEG streaming fast.
3. **Sync with `NONGPU/`:**
   - Share the exact same `frontend-next/` and backend auth/db modules in `NONGPU/` so both GPU and CPU deployments get the same Pro UI.

---

## 5. Phased Implementation Roadmap
- **Phase 1 — Backend Foundation:** Add `backend/core/db.py` (SQLite for `users` + `events`), `backend/api/auth.py` (JWT + RBAC), `backend/api/system.py` (hardware stats), and enhance `events.py` (search/filter/CSV/delete).
- **Phase 2 — Next.js App Shell & Auth:** Initialize `frontend-next/` (Next.js 15, Tailwind CSS, Lucide icons, Recharts), Sidebar/Topbar layout, `/login`, and `/users`.
- **Phase 3 — Dashboard, Cameras & ROI Studio:** Build `/` Executive Dashboard, `/cameras` Management + AI Config Wizard + Interactive `RoiStudio`.
- **Phase 4 — Detections, FR & Settings:** Build `/detections` (filters, Inspector Modal, CSV export), `/faces`, and `/settings`.
- **Phase 5 — Docker, NONGPU Sync & Docs:** Update `Dockerfile` / `docker-compose.yml` (and `NONGPU/`), update `README.md` and `INSTALLATION.md`, and push to `origin main`.
