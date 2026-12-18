# Plan: Virtual Laser Fencing / Multi-ROI Intrusion Detection (`intrusion`)

## 1. Goal
Provide a **Virtual Laser Fence / Perimeter Intrusion** AI module that works across **one or multiple Polygon ROIs** per camera (`Zone 1`, `Zone 2`, `Perimeter A`, etc.). Whenever a person (or optional vehicle/animal) enters any fenced ROI, it immediately triggers an **`INTRUSION`** alert and records:
- Close-up intruder picture
- Full context picture (showing the virtual fence polygon & zone name)
- H.264 MP4 video clip

## 2. Implementation
- **Engine (`backend/ai_engines/intrusion_engine.py`):**
  - Uses `yolo11s.pt` (`imgsz=960` for full/large ROIs) filtered by user-selected intrusion targets (`person`, `vehicle`, `animal`).
  - Emits red `violation` alerts (`INTRUSION: PERSON`, `INTRUSION: CAR`, etc.) with `should_record=True`.
- **Multi-ROI Support (`backend/core/camera_worker.py`):**
  - Existing multi-ROI polygon pipeline already supports unlimited ROIs per camera (`cam["rois"]`), running inference on every zone and tagging each event with its exact `zone` name.
- **UI (`frontend/`):**
  - Checkbox `Laser Fence / Intrusion` + target options (`Person`, `Vehicle`, `Animal`) + `Intrusion` filter tab.
