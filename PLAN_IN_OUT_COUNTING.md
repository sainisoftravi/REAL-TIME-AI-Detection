# Plan: Two-Lane / Tripwire IN & OUT Person & Vehicle Counting (`in_out_count`)

## 1. Goal
Allow the user to mark **IN** and **OUT** lanes (or a virtual crossing line) on a road or gate camera, detect **People & Vehicles** (`person`, `car`, `motorcycle`, `bus`, `truck`, `bicycle`), and maintain accurate real-time **IN**, **OUT**, and **NET (Inside)** counts without double-counting the same target.

---

## 2. Two Supported Marking Modes (Flexible for Any Road)

### Mode A: Two-Lane Polygon ROIs (`IN` Lane + `OUT` Lane)
- Draw **ROI 1** on the incoming lane and tag its role as **`IN`**.
- Draw **ROI 2** on the outgoing lane and tag its role as **`OUT`**.
- Each tracked `person` / `vehicle` (`yolo11s.pt` + `ByteTrack`) is counted **once** per `track_id` when it enters and moves through that lane.

### Mode B: Virtual Tripwire Line (Single or Two-Way Road/Gate)
- Draw a **2-point Tripwire Line** across the road/gate and set which crossing direction is **`IN`** (opposite crossing = **`OUT`**).
- Uses the signed cross-product of `prev_center -> curr_center` against the line vector to detect exact crossings:
  - Side A → Side B: **`IN += 1`**
  - Side B → Side A: **`OUT += 1`**

---

## 3. Data & Counting Logic (`in_out_engine.py`)
1. **Persistent Tracking (`yolo11s.pt` + `ByteTrack`):**
   - Assigns each person/vehicle a unique `track_id`.
   - Stores `counted_in: set[int]` and `counted_out: set[int]` per camera so the same car/person is **never** counted twice while inside the frame.
2. **Per-Class Breakdown:**
   - Tracks separate `IN` and `OUT` totals for:
     - `People` (`person`)
     - `Vehicles` (`car`, `motorcycle`, `bus`, `truck`, `bicycle`)
3. **HUD & Live UI Counter Bar:**
   - On-video HUD: `IN: P:12 V:8  |  OUT: P:9 V:6  |  NET: P:3 V:2`
   - UI bar under the camera tile + **`Reset IN/OUT`** button (`POST /api/cameras/{cam_id}/reset_counts`).
4. **Optional Snapshot + MP4 Clip:**
   - Toggle to save an annotated picture + MP4 clip whenever an `IN` or `OUT` crossing occurs.

---

## 4. Planned Files
```text
backend/
├── ai_engines/
│   ├── in_out_engine.py      # ByteTrack + ROI Role (IN/OUT) & Tripwire Line crossing
│   └── registry.py           # Register "in_out"
├── api/cameras.py            # ROI role ("in"/"out"/"normal"), tripwire line, & reset_counts endpoint
├── api/events.py             # Include in_out_counts in /api/state
frontend/
├── index.html                # Checkbox "IN / OUT Counter", target filters, Reset button
└── js/roi_drawer.js          # ROI role selector (IN / OUT / Zone) + Tripwire Line drawer
```

---

## 5. Implementation Phases
- [x] **Phase 1:** Add `role` (`normal` | `in` | `out`) to ROIs in `config.py`, `roi_utils.py`, and `cameras.py`.
- [x] **Phase 2:** Implement `InOutCountingEngine` (`in_out_engine.py`) with `yolo11s.pt` + `ByteTrack` + per-`track_id` deduplication + center tripwire fallback.
- [x] **Phase 3:** Add UI controls (`IN` / `OUT` ROI role picker, `IN/OUT` live counter bar, `Reset IN/OUT` button, and class filters).
- [x] **Phase 4:** Committed and synced with `README.md`.
