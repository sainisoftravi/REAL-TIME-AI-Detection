# Real-Time Multi-AI Platform — Non-GPU (CPU Lightweight) Edition

This standalone folder runs **all 13 AI use cases** (`ANPR`, `PPE`, `Object Detection`, `FR`, `Count`, `Fire`, `Weapon`, `Emotion`, `Behavior/Fight`, `Traffic`, `Parking`, `Intrusion`, `2-Lane IN/OUT`) on **CPU-only machines** without NVIDIA GPU or CUDA.

## Lightweight CPU Optimizations Included
- **CPU-Only Docker Image (`python:3.11-slim` + PyTorch CPU + `onnxruntime`):** ~2 GB image (vs ~8 GB CUDA).
- **Frame-Stride Inference (`INFER_STRIDE=3`):** Runs AI every 3rd frame while keeping the live MJPEG stream smooth at 20–25 FPS.
- **Fast Nano/Small Models:** `yolo11n.pt`, `yolo11n-pose.pt`, `yolov8s-worldv2.pt`, and `buffalo_sc` at `480/640px`.

## Quick Start
```bash
cd NONGPU
chmod +x setup_host_cpu.sh
./setup_host_cpu.sh
docker compose up -d --build
```

Open `http://<SERVER-IP>:8090` in your browser.
