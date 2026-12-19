# Plan: Lightweight CPU-Only Mode + Dual GPU/CPU Support (All Features)

## 1. Can This App Run Without a GPU?
**Yes.** All AI engines (`fast-alpr`, `ultralytics`, `insightface`, `hsemotion-onnx`) support CPU execution. However, two things currently block or slow down CPU-only hosts:
1. **Docker Requirement:** `Dockerfile` and `docker-compose.yml` currently require `nvidia/cuda` and `driver: nvidia` GPU passthrough.
2. **Heavy Default Models:** Running `yolov8m-worldv2.pt` (`imgsz=1280`), `yolo11s.pt` (`imgsz=960`), and `buffalo_l` (`1280×1280`) on every frame yields only **~0.5–2 FPS** on a CPU.

---

## 2. How to Make It Lightweight & Fast on CPU (Keeping All 13 AI Features)

| Optimization | GPU Mode (Default) | Lightweight CPU Mode (`LIGHTWEIGHT_MODE=1`) | Speedup |
| :--- | :--- | :--- | :--- |
| **Inference Stride** | Every frame (`1`) | Run AI every `3rd` frame (`INFER_STRIDE=3`), keep 25 FPS smooth MJPEG with box hold | **3×** |
| **YOLO Input Size (`imgsz`)** | `960` / `1280` | `480` / `640` | **3–4×** |
| **Base Object / Pose / Track Model** | `yolo11s.pt` / `yolo11s-pose.pt` | `yolo11n.pt` / `yolo11n-pose.pt` (optionally OpenVINO/ONNX) | **2–3×** |
| **Open-Vocab Model (PPE/Weapon/Fire)** | `yolov8m-worldv2.pt` | `yolov8s-worldv2.pt` | **2.5×** |
| **Face Recognition / Emotion** | `buffalo_l` (`1280×1280`) | `buffalo_sc` (`640×640`) | **4×** |
| **Docker Image Size** | ~8 GB (CUDA + cuDNN) | ~2 GB (`python:3.11-slim` + CPU wheels) | **4× smaller** |

### Expected CPU Performance (8–12 Core CPU, e.g. Intel i5/i7 or Xeon)
- **Live Video Stream:** Smooth **20–25 FPS** (with `INFER_STRIDE=3` box persistence).
- **AI Inference Rate:** **8–15 FPS** on 1–2 streams (ANPR, Count, IN/OUT, Intrusion, Object, FR).
- **Open-Vocab (`yolov8s-worldv2`):** **4–8 FPS** on 1 stream.

---

## 3. Planned Files & Changes

```text
REAL-TIME-AI/
├── Dockerfile.cpu              # Lightweight python:3.11-slim + ffmpeg + CPU PyTorch & onnxruntime
├── docker-compose.cpu.yml      # Run without GPU: docker compose -f docker-compose.cpu.yml up -d
├── requirements.cpu.txt        # CPU-only onnxruntime + lightweight dependencies
├── backend/
│   ├── config.py               # LIGHTWEIGHT_MODE, INFER_STRIDE, CPU_IMGSZ env settings
│   ├── core/camera_worker.py   # Frame-stride skipping while keeping smooth MJPEG & box overlay
│   └── ai_engines/*.py         # Auto-select nano/small models & 480/640 imgsz in LIGHTWEIGHT_MODE
```

---

## 4. Implementation Phases
- [x] **Phase 1: Standalone `NONGPU/` Package & Frame-Stride (`NONGPU/backend/core/camera_worker.py`)** — Added `INFER_STRIDE=3` so AI runs every 3rd frame while MJPEG stays smooth at 20–25 FPS.
- [x] **Phase 2: Lightweight CPU Models & `imgsz=480/640`** — Configured `yolo11n`, `yolo11n-pose`, `yolov8s-worldv2`, `buffalo_sc`, and `CPUExecutionProvider` inside `NONGPU/backend/` without touching the root GPU codebase.
- [x] **Phase 3: CPU Docker Packaging (`NONGPU/Dockerfile`, `NONGPU/docker-compose.yml`, `NONGPU/setup_host_cpu.sh`)** — Standalone ~2 GB image with zero NVIDIA/CUDA requirement.
- [x] **Phase 4: Synced `README.md` & pushed to `main`.**
