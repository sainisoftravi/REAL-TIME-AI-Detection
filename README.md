# Real-Time Multi-AI Video Analytics Platform (ANPR + PPE + Object Detection + FR)

A GPU-accelerated, multi-camera RTSP video analytics platform built with **FastAPI**, **OpenCV**, **FFmpeg**, and **NVIDIA CUDA** (tuned for RTX 3060).

> **Documentation Workflow:**
> - Feature & architecture designs are planned in [PLAN.md](PLAN.md) before implementation.
> - Setup & Docker deployment instructions live in [INSTALLATION.md](INSTALLATION.md).
> - After each completed milestone/commit, this `README.md` is updated with the latest architecture and usage details.

---

## Features

- **Multi-Source Video Support (RTSP, YouTube, HTTP, Local File Upload):** Add live RTSP cameras, paste any **YouTube / web video URL** (`yt-dlp`), paste a direct `.mp4` / `.m3u8` URL, or **upload a local video file** (`.mp4`, `.avi`, `.mkv`, `.mov`) with **Pause/Play, -10s Reverse, +10s Forward, and Timeline Scrollbar Seeking**.
- **Per-Camera AI Selection:** Assign one or multiple AI pipelines per RTSP stream:
  - **ANPR:** Car/bus, auto-rickshaw, e-rickshaw, & 2-line bike/scooty license plate recognition (`fast-alpr`) with dual-pass lower-road zooming so small plates are captured even alongside cars.
  - **PPE Detection (`ppe`):** Person-centric compliance checking with per-item **With / Without / Both / Off** rules for **Helmet** (distinguishing caps/hats), **Jacket / Vest** (HSV hi-vis verified), **Gloves**, **Shoes / Boots**, and **Mask** (e.g., `WITHOUT HELMET | WITH JACKET`).
  - **Object Detection:** Searchable & selectable list of **all 80 COCO objects** (`yolo11s.pt` at `imgsz=960`) plus **custom objects** (`auto rickshaw`, `e-rickshaw`, `scooty`, `dustbin`, `scooter`, `crate`, `camera`, `bag`, `luggage`, `stand`, `fridge`, etc.) via YOLO-World.
  - **Face Recognition (FR):** Live multi-face detection (`1280×1280`), high-clarity head+shoulders crops, multi-photo per person enrollment, **1-click Web / Google Images Auto-Enrollment**, & **Zero-Enrollment Auto-Identify** (automatically identifies `UNKNOWN` faces via YouTube metadata + Reverse Web Search and enrolls them live).
  - **People & Vehicle Counting (`count`):** Selective counting (`Person`, `Car`, `Bike`, `Scooty`, `Auto-Rickshaw`, `E-Rickshaw`, `Bus`, `Truck`, `Bicycle`) with numbered boxes, on-video HUD counter, live UI counter bar, and automatic snapshot pictures + MP4 clips when counts change (`CAR=1, BIKE=2, AUTO=1, ...`).
  - **Fire & Smoke Detection (`fire`):** Dedicated real-time `FIRE` (flame-core verified to prevent red truck/brick false positives) and `SMOKE` (plume + `YOLO-World`) detection with alert clips.
  - **Weapon Detection (`weapon`):** Comprehensive global weapon-type identification across firearms (`ASSAULT RIFLE`, `SNIPER RIFLE`, `LMG/HMG`, `SMG`, `SHOTGUN`, `PISTOL`, `REVOLVER`, `TASER`), blades & melee (`COMBAT KNIFE`, `DAGGER`, `MACHETE`, `KATANA/SWORD`, `BAT`, `CROWBAR`, `BRASS KNUCKLES`), ranged (`CROSSBOW`, `BOW`), explosives (`GRENADES`, `MOLOTOV`, `RPG`, `LANDMINE`, `BOMB`), and aerial/heavy military (`FIGHTER JET`, `ATTACK HELICOPTER`, `DRONE/UAV`, `MISSILE`, `TANK`, `APC`, `ARTILLERY`).
  - **Emotion / Mood Recognition (`emotion`):** Real-time facial expression detection (`HAPPY`, `SAD`, `ANGRY`, `NEUTRAL`, `SURPRISE`, `FEAR`) using `InsightFace` + `HSEmotion ONNX`.
  - **Behavior & Fight Instigator Detection (`behavior`):** Tracks groups of people via `yolo11s-pose.pt` + `ByteTrack`, detects sudden fighting/strikes, identifies **`INSTIGATOR: PERSON #X (STARTED FIRST)`** from a rolling 5s timeline, and saves pre-fight + fight MP4 clips.
  - **Traffic Violations + ANPR (`traffic`):** Detects **Wrong-Way** and **Illegal Overtake** with configurable allowed traffic direction (`Up`, `Down`, `Left`, `Right`) and automatic **ANPR** plate capture on violators.
  - **No-Parking & Wrong-Parking + ANPR (`parking`):** Tracks stationary vehicle dwell time (`5s–60s`) in No-Parking zones and multi-slot straddling (`WRONG PARKING`) with automatic **ANPR** plate capture.
  - **Virtual Laser Fencing / Intrusion (`intrusion`):** Draw **1 or multiple Polygon ROIs** per camera; triggers immediate **`INTRUSION`** alerts with person/vehicle/animal close-up picture, full context picture, and H.264 MP4 clip whenever someone enters any fenced zone.
  - **2-Lane IN / OUT Person & Vehicle Counter (`in_out`):** Mark Polygon ROIs as **`IN Lane`** or **`OUT Lane`** (or use the automatic center tripwire line); tracks People & Vehicles via `ByteTrack` without double-counting, shows live `IN` / `OUT` / `NET` counts with **`Reset IN/OUT`**, and saves crossing pictures + MP4 clips.
- **Multi-Polygon ROI Zones:** Draw and name multiple detection zones per camera directly on the live video feed.
- **Live Annotated Video & Rolling MP4 Clips:** View live bounding boxes/labels and automatically save H.264 MP4 event clips around each detection.
- **Enterprise Next.js 15 Pro UI (`:3000`) + Legacy Fallback (`:8090`):** Dark NOC Command Center built with **Next.js 15, TypeScript, Tailwind CSS, and Recharts**, featuring:
  - **Executive Dashboard (`/`):** Live KPI cards, hourly & AI-module charts, `1×1`–`4×4` Multi-Camera Wall, and real-time Alert Ticker.
  - **Camera & AI Management (`/cameras`):** Interactive **Polygon ROI & IN/OUT Lane Studio**, **13-AI Module Configurator**, and VOD playback controls.
  - **Detection & Evidence Archive (`/detections`):** SQLite-persisted history with search, multi-filter, Pan/Zoom + MP4 **Inspector Modal**, Verify / False-Positive tagging, and **CSV Export**.
  - **Face Gallery (`/faces`) & User Management (`/users`):** Role-Based Access Control (`Admin`, `Operator`, `Viewer` with JWT auth; default `admin` / `admin123`).
  - **System Settings (`/settings`):** Confidence sliders, GPU/CPU/RAM/Disk telemetry, and auto-cleanup retention.

---

## Project Architecture & Files

| Path | Description |
| :--- | :--- |
| [setup_host.sh](setup_host.sh) | GPU host checker/installer (Ubuntu 22–26, RTX 3060/4060/5080) + auto CUDA version matching |
| [NONGPU/](NONGPU/README.md) | Standalone **CPU-Only Lightweight** package (`setup_host_cpu.sh` + `docker-compose.yml`, all 13 AI use cases, no GPU required) |
| [Dockerfile](Dockerfile) | Dynamic CUDA (`CUDA_BASE_IMAGE` / `TORCH_INDEX_URL`) + FFmpeg + Python venv image |
| [docker-compose.yml](docker-compose.yml) | Single-command GPU Docker deployment (`docker compose up -d --build`) |
| [backend/main.py](backend/main.py) | FastAPI entrypoint & router wiring |
| [backend/core/](backend/core/camera_worker.py) | RTSP reader, ROI polygon utils, event tracker, H.264 MP4 clip recorder |
| [backend/ai_engines/](backend/ai_engines/registry.py) | Modular AI engines: `anpr_engine.py`, `ppe_engine.py`, `object_engine.py`, `fr_engine.py` |
| [backend/api/](backend/api/cameras.py) | REST & MJPEG endpoints for streams, cameras, ROIs, events, and FR gallery |
| [frontend-next/](frontend-next/package.json) | **Next.js 15 Pro UI** (Dashboard, Cameras, Detections, FR Gallery, User RBAC, Settings on `:3000`) |
| [frontend/](frontend/index.html) | Legacy single-page UI fallback on `:8090` |
| [PLAN_NEXTJS_PRO_UI.md](PLAN_NEXTJS_PRO_UI.md) | Next.js 15 Pro UI, RBAC & SQLite persistence plan |
| [PLAN.md](PLAN.md) | Complete modular architecture & roadmap |
| [PLAN_PPE_FR_OD_IMPROVEMENTS.md](PLAN_PPE_FR_OD_IMPROVEMENTS.md) | Multi-person tracking, FR clarity, & selective PPE plan |
| [PLAN_FIRE_WEAPON.md](PLAN_FIRE_WEAPON.md) | Fire, Smoke & Multi-Type Weapon Detection plan |
| [PLAN_BEHAVIOR_EMOTION_FIGHT.md](PLAN_BEHAVIOR_EMOTION_FIGHT.md) | Emotion (Mood) & Group Fight Instigator Detection plan |
| [PLAN_TRAFFIC_PARKING_ANPR.md](PLAN_TRAFFIC_PARKING_ANPR.md) | Wrong-Way, Overtake & No-Parking + ANPR plan |
| [PLAN_INTRUSION_FENCING.md](PLAN_INTRUSION_FENCING.md) | Virtual Laser Fencing / Multi-ROI Intrusion plan |
| [PLAN_IN_OUT_COUNTING.md](PLAN_IN_OUT_COUNTING.md) | 2-Lane IN & OUT Person/Vehicle Counting plan |
| [PLAN_LIGHTWEIGHT_CPU.md](PLAN_LIGHTWEIGHT_CPU.md) | Standalone Non-GPU (CPU Lightweight) package plan |
| [INSTALLATION.md](INSTALLATION.md) | Host setup & Docker deployment guide |

---

## Quick Links

- **Architecture & Roadmap:** See [PLAN.md](PLAN.md)
- **Installation & Docker Guide:** See [INSTALLATION.md](INSTALLATION.md)
