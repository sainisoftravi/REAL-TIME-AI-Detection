# Plan: Traffic Violations (Wrong-Way, Wrong-Lane, Overtake) & No-Parking + Automatic ANPR

## 1. Overview
Add two new vehicle-analytics AI modules that automatically trigger **ANPR (License Plate Recognition)** when a violation occurs, saving the offending vehicle's **plate number**, **dual-crop picture**, and **H.264 MP4 clip**:

1. **Wrong-Way / Wrong-Lane / Illegal Overtake + ANPR (`traffic_violation`)**
2. **No-Parking / Wrong-Parking Dwell Time + ANPR (`parking_violation`)**

---

## 2. Use Case 1: Wrong-Way, Wrong-Lane & Overtake (`traffic_engine.py`)

### How It Works
1. **ROI Lane & Direction Setup (UI):**
   - When drawing a Polygon ROI on a road camera, the user sets the **Allowed Traffic Direction** (`Up`, `Down`, `Left`, `Right`, or 2-point directional arrow) and an optional **No-Overtake Divider Line**.
2. **Vehicle Tracking (`yolo11s.pt` + `ByteTrack`):**
   - Tracks `car`, `motorcycle`, `bus`, `truck` with persistent `track_id`s and stores the last 15 center positions `(cx, cy)` per vehicle.
3. **Violation Rules:**
   - **Wrong-Way:** Vehicle displacement vector `(dx, dy)` opposes the ROI's allowed direction vector (`cosine_similarity < -0.45`) over `>= 10` frames.
   - **Wrong-Lane / Illegal Overtake:** Vehicle trajectory crosses the divider line into the opposite lane or overtakes inside a no-overtake zone.
4. **Automatic ANPR on Violator:**
   - Cropping the violating vehicle (with 2× upscaling) and passing it to `ANPREngine` attaches the plate number directly to the alert:
     - e.g. `WRONG WAY | RJ14AB1234` or `ILLEGAL OVERTAKE | DL01CD5678` (or `WRONG WAY | PLATE UNREADABLE` if plate is occluded).

---

## 3. Use Case 2: No-Parking / Wrong-Parking + ANPR (`parking_engine.py`)

### How It Works
1. **No-Parking / Parking-Bay ROI Setup (UI):**
   - Draw one or more Polygon ROIs for **No-Parking Zones** (roadside, gate entrance, fire lane) and set a **Dwell Time Limit** (e.g., `10s`, `30s`, `60s`).
2. **Stationary Vehicle & Dwell Tracking:**
   - Tracks every vehicle inside the ROI. If a vehicle's center moves less than `15 px` over `N` seconds, its dwell timer increments (`PARKING: 12s / 30s`).
   - **Wrong-Parking (Double-Slot / Straddling):** If multiple parking-bay ROIs are defined and a single vehicle's bounding box overlaps `>= 2` bays (`> 25%` in each), flags **`WRONG PARKING (2 SLOTS)`**.
3. **Automatic ANPR on Violation:**
   - Once dwell time exceeds the limit, triggers **`NO PARKING | RJ14XY9999`** in red, runs `ANPREngine` on the parked vehicle, and saves the picture + MP4 clip.

---

## 4. Planned Files & UI Changes

```text
backend/
├── ai_engines/
│   ├── traffic_engine.py     # Wrong-way, wrong-lane, overtake + ANPR trigger
│   ├── parking_engine.py     # No-parking dwell timer, wrong-parking + ANPR trigger
│   └── registry.py           # Register "traffic" and "parking"
├── config.py                 # Store ROI direction vectors, divider lines, & dwell limits
frontend/
├── index.html                # Checkboxes: Traffic Violation & No-Parking + ROI direction picker
└── js/roi_drawer.js          # Direction arrow / divider line drawing inside ROI setup
```

---

## 5. Additional Vehicle AI Ideas We Can Add Later
1. **No-Helmet / Triple-Riding on Bike + ANPR:** Fuse `PPE` + `Count` + `ANPR` so if a motorcycle has `WITHOUT HELMET` or `3 persons`, it automatically reads and logs the bike's number plate.
2. **Speed Estimation (Overspeeding) + ANPR:** Calibrate two virtual lines (known meter distance) to calculate `km/h` and log plates above speed limit.
3. **Stopped / Breakdown Vehicle & Accident Alert:** Detect vehicles stopped in active highway lanes + sudden congestion/smoke/fire.
4. **Red-Light / Stop-Line Jump + ANPR:** Detect vehicles crossing a stop-line ROI while traffic signal ROI is red.
