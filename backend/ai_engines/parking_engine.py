import os
import math
import time
import cv2
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VEHICLE_CLASS_IDS = [2, 3, 5, 7]  # car, motorcycle, bus, truck


class ParkingEngine(BaseAIEngine):
    """Real-time No-Parking Dwell Time & Wrong-Parking Detection with Automatic ANPR."""

    ai_type = "parking"

    def __init__(self, registry=None):
        super().__init__()
        self.registry = registry
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[PARKING] Loading Vehicle+ByteTrack model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

        # track_id -> {"ax": float, "ay": float, "start_ts": float, "last_ts": float}
        self.dwell_map: dict[int, dict] = {}
        self.plate_cache: dict[int, str] = {}

    def _read_vehicle_plate(self, img, bbox: tuple[int, int, int, int], conf_thresh: float) -> str:
        if self.registry is None:
            return ""
        try:
            anpr = self.registry.get("anpr")
        except Exception:
            return ""
        h, w = img.shape[:2]
        x1, y1, x2, y2 = bbox
        pw, ph = max(1, x2 - x1), max(1, y2 - y1)
        cx1 = max(0, x1 - int(pw * 0.15))
        cy1 = max(0, y1 - int(ph * 0.10))
        cx2 = min(w, x2 + int(pw * 0.15))
        cy2 = min(h, y2 + int(ph * 0.15))
        crop = img[cy1:cy2, cx1:cx2]
        if crop is None or crop.size == 0:
            return ""
        items = anpr.infer_roi(crop, (cx1, cy1), min(conf_thresh, 0.55), {})
        valid = [it for it in items if it.label]
        if not valid:
            return ""
        return max(valid, key=lambda it: it.confidence).label

    @staticmethod
    def _count_overlapped_bays(bbox: tuple[int, int, int, int], polygons: list) -> int:
        if not polygons or len(polygons) < 2:
            return 0
        x1, y1, x2, y2 = bbox
        # Check left-bottom, right-bottom, and center points of vehicle footprint
        pts = [
            (float(x1 + (x2 - x1) * 0.2), float(y1 + (y2 - y1) * 0.7)),
            (float(x1 + (x2 - x1) * 0.8), float(y1 + (y2 - y1) * 0.7)),
            (float((x1 + x2) * 0.5), float((y1 + y2) * 0.5)),
        ]
        hit_bays = 0
        for _, poly_pts in polygons:
            if any(cv2.pointPolygonTest(poly_pts, pt, False) >= 0 for pt in pts):
                hit_bays += 1
        return hit_bays

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        now = time.time()
        rules = set(options.get("parking_rules") or ["no_parking", "wrong_parking"])
        dwell_limit = max(3, int(options.get("parking_dwell_sec", 10)))
        use_anpr = bool(options.get("parking_anpr", True))
        polygons = options.get("_polygons") or []
        eff_conf = min(conf_thresh, 0.40)

        with self.lock:
            results = self.model.track(
                img,
                persist=True,
                tracker="bytetrack.yaml",
                classes=VEHICLE_CLASS_IDS,
                conf=eff_conf,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        items = []
        for r in results:
            if r.boxes is None or len(r.boxes) == 0:
                continue
            ids = r.boxes.id.int().tolist() if r.boxes.id is not None else list(range(len(r.boxes)))
            for idx, box in enumerate(r.boxes):
                tid = int(ids[idx])
                conf = float(box.conf[0])
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                pw, ph = max(1, x2 - x1), max(1, y2 - y1)
                if pw < 28 or ph < 24:
                    continue

                cx, cy = (x1 + x2) * 0.5, (y1 + y2) * 0.5
                st = self.dwell_map.get(tid)
                if st is None:
                    st = {"ax": cx, "ay": cy, "start_ts": now, "last_ts": now}
                    self.dwell_map[tid] = st
                else:
                    move = math.hypot(cx - st["ax"], cy - st["ay"])
                    if move > max(22.0, 0.18 * pw):
                        st["ax"], st["ay"] = cx, cy
                        st["start_ts"] = now
                    st["last_ts"] = now

                dwell = now - st["start_ts"]
                full_bbox = (x1 + ox, y1 + oy, x2 + ox, y2 + oy)
                bays_hit = self._count_overlapped_bays(full_bbox, polygons) if "wrong_parking" in rules else 0

                is_wrong_slot = "wrong_parking" in rules and bays_hit >= 2 and dwell >= 2.0
                is_no_park = "no_parking" in rules and dwell >= dwell_limit

                if is_wrong_slot or is_no_park:
                    plate = self.plate_cache.get(tid, "")
                    if use_anpr and not plate:
                        plate = self._read_vehicle_plate(img, (x1, y1, x2, y2), conf_thresh)
                        if plate:
                            self.plate_cache[tid] = plate

                    v_tag = f"WRONG PARKING ({bays_hit} SLOTS)" if is_wrong_slot else f"NO PARKING ({int(dwell)}s)"
                    lbl = f"{v_tag} | {plate}" if plate else v_tag
                    items.append(
                        DetectionItem(
                            ai_type="parking",
                            bbox=full_bbox,
                            label=lbl,
                            confidence=conf,
                            alert_level="violation",
                            color=(0, 0, 255),
                            should_record=True,
                        )
                    )
                elif "no_parking" in rules and dwell >= 1.5:
                    items.append(
                        DetectionItem(
                            ai_type="parking",
                            bbox=full_bbox,
                            label=f"PARKED {int(dwell)}s/{dwell_limit}s",
                            confidence=conf,
                            alert_level="info",
                            color=(0, 215, 255),
                            should_record=False,
                        )
                    )

        for stale in [k for k, v in self.dwell_map.items() if (now - v["last_ts"]) > 5.0]:
            del self.dwell_map[stale]
            self.plate_cache.pop(stale, None)

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"PARKING: {item.label}", item.confidence, item.color)
