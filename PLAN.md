# Multi-AI Real-Time Video Analytics Platform — Idea & Implementation Plan

> **Workflow Convention:** Every feature/architecture plan is documented in a `.md` plan file first. Once implemented and committed, key architecture and usage details are synced into [README.md](README.md).

---

## 1. Core Idea & Vision

Transform the single-file ANPR application (`web_anpr_app_video.py`) into a **modular, developer-grade, Dockerized Multi-AI Video Analytics Platform** running on NVIDIA RTX 3060 GPU.

### Supported AI Use Cases
1. **ANPR (Automatic Number Plate Recognition)** — Car, bus, truck, and 2-line bike/scooty plates with dual-capture (plate crop + vehicle context) and OCR voting.
2. **PPE Detection (Personal Protective Equipment)** — Real-time detection of `Hardhat`, `Safety Vest`, `Mask`, `Gloves`, `Boots`, and violations (`NO-Hardhat`, `NO-Safety Vest`, etc.) with violation-triggered alerts and clips.
3. **Object Detection** — General/custom object detection (`person`, `car`, `truck`, `motorcycle`, `bicycle`, etc.) with configurable class filtering and live HUD counts.
4. **FR (Face Recognition)** — Real-time face detection, ArcFace embedding extraction, and gallery matching (`Known Name` vs `Unknown`) with a web-based Face Enrollment manager.

### Key Platform Capabilities
- **Multi-RTSP Camera Management:** Add, edit, pause/start, and delete multiple RTSP streams from the UI.
- **Per-Camera AI Selection:** Choose **which AI engine(s)** run on **which RTSP camera** (e.g., Gate Cam -> `ANPR`, Factory Floor -> `PPE + FR`, Parking -> `Object Detection`).
- **Multi-Polygon ROI Zones:** Draw, name, and manage multiple polygon ROIs per camera (with full-frame fallback when no ROI is defined).
- **Live Annotated Streaming & Rolling MP4 Clips:** MJPEG live stream with bounding boxes, labels, ROI overlays, and HUD FPS, plus H.264 MP4 event clips buffered around each detection.
- **Interactive Zoom & Video Lightbox:** Click any detection card to pan/zoom vehicle & plate/subject captures and play/download the MP4 clip.
- **Modular Codebase:** Separate files per AI use case, core streaming/tracking/clip utilities, API routers, and frontend assets—no monolithic single-file code.
- **Complete Docker Application:** CUDA-enabled `Dockerfile` + `docker-compose.yml` with GPU passthrough and persistent volumes.

---

## 2. Target Project Structure

```text
REAL-TIME-AI/
├── PLAN.md                        # This architecture & implementation plan
├── INSTALLATION.md                # Docker & local GPU installation guide
├── README.md                      # Main project overview, architecture & docs
├── docker-compose.yml             # Multi-service/GPU Docker Compose setup
├── Dockerfile                     # NVIDIA CUDA + FFmpeg + Python app image
├── requirements.txt               # Python dependencies
├── .env.example                   # Environment variables (ports, model paths)
├── data/                          # Persistent volume mounted into Docker
│   ├── config.json                # Cameras, ROIs, thresholds, per-cam AI modules
│   ├── captures/                  # Saved JPG crops & H.264 MP4 clips
│   ├── face_gallery/              # Enrolled FR photos & embeddings JSON
│   └── models/                    # Cached YOLO / InsightFace / ALPR weights
├── backend/
│   ├── main.py                    # FastAPI app, router registration, static mount
│   ├── config.py                  # Config load/save, migration, Pydantic schemas
│   ├── core/
│   │   ├── rtsp_reader.py         # Thread-safe LatestFrameReader (RTSP TCP)
│   │   ├── tracker.py             # TrackManager for event grouping & voting
│   │   ├── clip_recorder.py       # Rolling annotated buffer + FFmpeg MP4 writer
│   │   ├── roi_utils.py           # Polygon masking, crop, Lanczos4 upscale/sharpen
│   │   └── camera_worker.py       # 1 worker per RTSP -> dispatches selected AIs
│   ├── ai_engines/
│   │   ├── base.py                # BaseAIEngine interface
│   │   ├── registry.py            # Shared GPU model registry & locks
│   │   ├── anpr_engine.py         # ANPR (fast-alpr + 2-line bike/scooty pass)
│   │   ├── ppe_engine.py          # PPE (YOLOv8/custom PPE weights + violations)
│   │   ├── object_engine.py       # Object Detection (YOLO + class filter)
│   │   └── fr_engine.py           # Face Recognition (InsightFace + gallery match)
│   └── api/
│       ├── streams.py             # GET /video_feed/{cam_id}, /captures/{file}
│       ├── cameras.py             # Camera CRUD, toggle, & ROI zone endpoints
│       ├── events.py              # GET /api/state, clear, & settings endpoints
│       └── faces.py               # Face gallery CRUD (upload/enroll/delete)
└── frontend/
    ├── index.html                 # Main dashboard + modal HTML
    ├── css/
    │   └── styles.css             # Dark UI styles
    └── js/
        ├── app.js                 # State polling, camera & AI selector, feeds
        ├── roi_drawer.js          # Interactive polygon ROI canvas
        ├── inspect_modal.js       # Zoom/pan image viewer + MP4 clip player
        └── face_gallery.js        # Face enrollment UI for FR
```

---

## 3. Configuration & Data Flow

### Camera Schema (`data/config.json`)
Each camera stores its selected AI modules:
```json
{
  "confidence_threshold": 0.80,
  "cameras": [
    {
      "id": "cam-1",
      "name": "Track / Gate Camera",
      "rtsp_url": "rtsp://10.10.10.50:8554/stream",
      "enabled": true,
      "ai_modules": ["anpr"],
      "ai_options": {
        "ppe_violations_only": true,
        "object_classes": ["person", "car", "truck", "motorcycle"],
        "fr_threshold": 0.45
      },
      "rois": []
    }
  ]
}
```

### Frame Processing Pipeline (`CameraWorker`)
1. `LatestFrameReader` continuously grabs the latest RTSP frame (TCP transport, buffer size 1).
2. `CameraWorker` checks the camera's `ai_modules` list (`["anpr", "ppe", "object", "fr"]`).
3. If `rois` exist, it masks/crops each polygon zone; otherwise it runs on the full frame.
4. For each enabled AI module in `ai_modules`, `AIRegistry` runs thread-safe GPU inference using the shared model instance.
5. Each engine returns standardized detections (`bbox`, `label`, `confidence`, `ai_type`, `alert_level`, `crops`).
6. `CameraWorker` draws color-coded overlays on the live view, pushes the annotated frame to `clip_recorder` (6.5s rolling buffer), updates the MJPEG stream, and records finalized events + H.264 MP4 clips.

---

## 4. Model & VRAM Budget (RTX 3060 — 12 GB)

| Use Case | Recommended Stack | Approx. VRAM |
| :--- | :--- | :--- |
| **ANPR** | `fast-alpr` (`yolo-v9-t-640` + `cct-s-v2-global`) | ~0.8 GB |
| **PPE Detection** | `ultralytics` YOLOv8n/s PPE weights (configurable `.pt`/`.onnx`) | ~0.6 GB |
| **Object Detection** | `ultralytics` `yolo11n.pt` / `yolov8n.pt` | ~0.5 GB |
| **Face Recognition** | `insightface` (`buffalo_l` / `buffalo_sc` on `CUDAExecutionProvider`) | ~1.0 GB |
| **Total (All 4 Active)** | Shared singleton models via `AIRegistry` | **~3.0 – 4.5 GB** |

---

## 5. Implementation Phases

- [x] **Phase 1: Core Extraction** — Split `web_anpr_app_video.py` into `backend/config.py`, `backend/core/` (`rtsp_reader.py`, `tracker.py`, `clip_recorder.py`, `roi_utils.py`, `camera_worker.py`), and `backend/api/`.
- [x] **Phase 2: AI Engine Modules** — Implement `BaseAIEngine`, `AIRegistry`, and `anpr_engine.py`, `ppe_engine.py`, `object_engine.py`, `fr_engine.py`.
- [x] **Phase 3: Frontend Upgrade** — Split HTML/CSS/JS into `frontend/`, add per-camera AI checkboxes, feed filter tabs (`All`, `ANPR`, `PPE`, `Objects`, `FR`), and Face Gallery enrollment UI.
- [x] **Phase 4: Dockerization** — Create `Dockerfile`, `docker-compose.yml`, `requirements.txt`, and `.env.example`; verify CUDA GPU passthrough and FFmpeg H.264 encoding inside container.
- [ ] **Phase 5: Verification & Docs Sync** — Test multi-RTSP streams with mixed AI selections on host GPU (`setup_host.sh` + `docker compose up -d --build`).
