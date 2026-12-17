# Enhancement Plan: Multi-Person Tracking, Clear FR Crops, & Selective PPE (Helmet, Jacket, Gloves, Shoes)

## 1. Problems Identified
1. **Multiple People Merging into One Detection (OD, PPE, FR):**
   - `EventTrackManager` previously matched tracks using a 180px centroid distance without checking class/label or bounding-box IoU, causing nearby people or multiple PPE items on a person to merge into a single event.
2. **Blurry Face Crops in Face Recognition (FR):**
   - `extract_subject_and_context` used tight 20% padding and aggressive unsharp masking (`1.4 / -0.4`), and `fr_engine.py` used `det_size=(640, 640)` on full frames, reducing face detail.
3. **Selective PPE Detection (Helmet, Jacket, Gloves, Shoes):**
   - Users need checkboxes to select which PPE items to monitor per camera (`Helmet`, `Jacket / Vest`, `Gloves`, `Shoes / Boots`, `Mask`), plus a toggle for `Violations Only` vs `All PPE`.
   - Without a custom `ppe_best.pt`, standard COCO `yolo11n.pt` cannot detect PPE items.

---

## 2. Solutions Implemented
1. **Multi-Person / Multi-Class Tracking (`backend/core/tracker.py`):**
   - Store `bbox` on each track and match using **same `ai_type` + same `label` + IoU / tighter spatial threshold** (`max_dist = 85px` for OD/PPE/FR, `180px` for ANPR).
   - Multiple people standing side-by-side now generate separate, independent tracks and events.
2. **Clear Face Recognition Captures (`backend/core/roi_utils.py`, `backend/ai_engines/fr_engine.py`):**
   - Added `extract_face_and_context()` with generous head+shoulders padding (`45%` horizontal, `55%` top, `40%` bottom), `640px` Lanczos4 upscaling, and gentle sharpening (`1.25 / -0.25`).
   - Upgraded `FaceAnalysis` detection size to `(960, 960)` and skipped tiny/noisy faces (`< 28px`).
3. **Selective PPE + Out-of-the-Box Detection (`backend/ai_engines/ppe_engine.py`, `backend/config.py`, `frontend/`):**
   - Added `ppe_classes` (`["helmet", "jacket", "gloves", "shoes"]`) and `ppe_violations_only` to camera `ai_options`.
   - Uses custom `ppe_best.pt` if present, or **`yolov8s-worldv2.pt` (YOLO-World open-vocabulary)** automatically configured with the user's selected PPE classes (Helmet, Safety Jacket/Vest, Gloves, Safety Shoes/Boots, Mask) so it works out of the box.
   - Added PPE item checkboxes & Violations-only toggle in the camera configuration UI.
