# Installation & Deployment Guide

This guide covers deploying the **Multi-AI Real-Time Video Analytics Platform** (ANPR, PPE, Object Detection, Face Recognition) using **Docker with NVIDIA GPU support** (recommended) or a **local Python virtual environment**.

---

## 1. Automated Host Setup (Ubuntu 22.04 / 24.04 / 26.04 & RTX 3060 / 4060 / 5080)

Run the included host setup script once on your Ubuntu machine. It automatically checks and installs:
- Base utilities (`curl`, `gnupg`, `pciutils`)
- NVIDIA Driver (including `570-open` guidance for RTX 5080 Blackwell)
- Docker Engine & Docker Compose v2 plugin
- NVIDIA Container Toolkit (`nvidia-ctk runtime configure`)
- **Auto-detects your host driver's CUDA version** (11.8 / 12.1 / 12.4 / 12.6 / 12.8) and writes the matching `CUDA_BASE_IMAGE` and `TORCH_INDEX_URL` to `.env` so you never hit `unsatisfied condition: cuda>=12.8`
- Persistent `data/` directories and `.env`

```bash
chmod +x setup_host.sh
./setup_host.sh
```

*(If the script installs a new NVIDIA driver, reboot once before continuing.)*

---

## 2. Quick Start with Docker (Recommended)

1. **Build and start the container:**
   ```bash
   docker compose up -d --build
   ```

2. **Check logs & GPU initialization:**
   ```bash
   docker compose logs -f
   ```

3. **Open the Web Dashboard:**
   Navigate to `http://<SERVER-IP>:8090` in your browser.

---

## 3. Useful Docker Commands

- **Stop the application:**
  ```bash
  docker compose down
  ```
- **Rebuild after code changes:**
  ```bash
  docker compose up -d --build
  ```
- **Restart without rebuilding:**
  ```bash
  docker compose restart
  ```

---

## 4. Custom AI Weights

- **PPE Model:** Place your custom YOLO PPE `.pt` or `.onnx` file in `data/models/ppe_best.pt` and set `PPE_MODEL_PATH=/app/data/models/ppe_best.pt` in `.env`.
- **Object Detection Model:** Set `OBJECT_MODEL_PATH=yolo11n.pt` (or custom `.pt` in `data/models/`).
- **Face Recognition Gallery:** Enrolled faces are stored in `data/face_gallery/` and persist across container restarts.

---

## 5. Local Development Setup (Without Docker)

If running directly on the host (e.g., inside `~/live_anpr/venv`):

1. **Install system dependencies:**
   ```bash
   sudo apt-get update && sudo apt-get install -y ffmpeg libgl1 libglib2.0-0
   ```
2. **Create and activate virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. **Export NVIDIA site-packages libraries (if using pip-installed CUDA runtime libs):**
   ```bash
   NVIDIA_LIBS=$(python3 -c 'import glob, os, sys; sp = next(p for p in sys.path if "site-packages" in p); print(":".join(glob.glob(os.path.join(sp, "nvidia", "*", "lib"))))')
   export LD_LIBRARY_PATH="${NVIDIA_LIBS}:${LD_LIBRARY_PATH}"
   ```
4. **Run the FastAPI server:**
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port 8090
   ```

---

## 6. Troubleshooting

- **RTSP stream not connecting:** Ensure `network_mode: host` is enabled in `docker-compose.yml` so the container can reach cameras on local LAN/VLAN subnets, and verify TCP transport (`rtsp_transport;tcp`).
- **MP4 clips not playing in browser:** Confirm `ffmpeg` with `libx264` is installed in the container; OpenCV's fallback `mp4v` codec is not supported by all browsers.
- **CUDA out-of-memory or falling back to CPU:** Run `nvidia-smi` inside the container (`docker compose exec anpr-app nvidia-smi`) to verify GPU visibility and `onnxruntime-gpu` / `torch` CUDA versions.
