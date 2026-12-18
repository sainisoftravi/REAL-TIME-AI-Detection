# Plan: Fire, Smoke & Multi-Type Weapon Detection (`fire_weapon`)

## 1. Goal
Add a new real-time AI use case **`fire_weapon`** that detects **Fire**, **Smoke**, and **All Types of Weapons** (identifying the specific weapon type such as Handgun/Pistol, Rifle, Shotgun, Knife, Machete/Sword, Bat/Club, Axe) on any RTSP stream, YouTube URL, or uploaded video.

## 2. Architecture
- **Engine (`backend/ai_engines/fire_weapon_engine.py`):**
  - Supports custom trained weights (`FIRE_WEAPON_MODEL_PATH=/app/data/models/fire_weapon_best.pt`) if available.
  - Defaults to `YOLOWorld` (`yolov8s-worldv2.pt`) with targeted visual prompts mapped to clear labels:
    - `FIRE`, `SMOKE`
    - `WEAPON: HANDGUN / PISTOL`, `WEAPON: RIFLE`, `WEAPON: SHOTGUN`, `WEAPON: KNIFE`, `WEAPON: MACHETE / SWORD`, `WEAPON: BAT / CLUB`, `WEAPON: AXE`
  - Emits `alert_level="violation"` (red alert card + red bounding box + automatic dual-crop & MP4 clip).
- **Frontend (`frontend/`):**
  - Checkbox `Fire & Weapon` in the per-camera AI selector, with sub-options for `Fire`, `Smoke`, and `Weapons (All Types)`.
  - `Fire/Weapon` filter tab in the Live AI Detections feed.
