import os
import math
import time
from collections import deque
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VEHICLE_CLASS_IDS = [2, 3, 5, 7]  # car, motorcycle, bus, truck

DIRECTION_VECTORS = {
    "up": (0.0, -1.0),
    "down": (0.0, 1.0),
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
}


class TrafficEngine(BaseAIEngine):
    """Real-time Wrong-Way, Wrong-Lane & Illegal Overtake Detection with Automatic ANPR."""

    ai_type = "traffic"

    def __init__(self, registry=None):
        super().__init__()
        self.registry = registry
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[TRAFFIC] Loading Vehicle+ByteTrack model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

        # track_id -> deque of (ts, cx, cy)
        self.trajectories: dict[int, deque] = {}
        # track_id -> cached plate string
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
        best = max(valid, key=lambda it: it.confidence)
        return best.label

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        now = time.time()
        rules = set(options.get("traffic_rules") or ["wrong_way", "overtake"])
        allowed_dir = str(options.get("traffic_direction") or "down").lower()
        use_anpr = bool(options.get("traffic_anpr", True))
        dir_vec = DIRECTION_VECTORS.get(allowed_dir, (0.0, 1.0))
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

        vehicles = []
        for r in results:
            if r.boxes is None or len(r.boxes) == 0:
                continue
            ids = r.boxes.id.int().tolist() if r.boxes.id is not None else list(range(len(r.boxes)))
            names = r.names
            for idx, box in enumerate(r.boxes):
                tid = int(ids[idx])
                conf = float(box.conf[0])
                cls_name = str(names.get(int(box.cls[0]), "vehicle")).upper()
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                pw, ph = max(1, x2 - x1), max(1, y2 - y1)
                if pw < 28 or ph < 24:
                    continue
                vehicles.append({
                    "tid": tid,
                    "conf": conf,
                    "cls": cls_name,
                    "bbox": (x1, y1, x2, y2),
                    "pw": pw,
                    "ph": ph,
                    "center": ((x1 + x2) * 0.5, (y1 + y2) * 0.5),
                })

        items = []
        for v in vehicles:
            tid = v["tid"]
            cx, cy = v["center"]
            traj = self.trajectories.setdefault(tid, deque(maxlen=40))
            traj.append((now, cx, cy))
            while traj and (now - traj[0][0]) > 3.5:
                traj.popleft()

            violation_type = None
            if len(traj) >= 8:
                t0, sx, sy = traj[0]
                dt = max(0.1, now - t0)
                dx, dy = cx - sx, cy - sy
                dist = math.hypot(dx, dy)
                speed = dist / dt  # pixels per second
                min_dist = max(65.0, 0.70 * v["pw"])

                # Ignore stationary/parked vehicles (jitter or occlusion)
                if dist >= min_dist and speed >= 35.0:
                    ux, uy = dx / dist, dy / dist
                    dot = ux * dir_vec[0] + uy * dir_vec[1]

                    if "wrong_way" in rules and dot < -0.55:
                        violation_type = "WRONG WAY"
                    elif "overtake" in rules and speed >= 50.0 and dot > -0.2:
                        # Check for sharp lateral lane-shift compared to first half vs second half of trajectory
                        mid = len(traj) // 2
                        _, mx, my = traj[mid]
                        v1x, v1y = mx - sx, my - sy
                        v2x, v2y = cx - mx, cy - my
                        n1, n2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
                        if n1 >= 20.0 and n2 >= 20.0:
                            heading_cos = (v1x * v2x + v1y * v2y) / (n1 * n2)
                            perp_move = abs(dx * (-dir_vec[1]) + dy * dir_vec[0])
                            if heading_cos < 0.88 and perp_move >= 0.80 * v["pw"]:
                                for other in vehicles:
                                    if other["tid"] == tid:
                                        continue
                                    odist = math.hypot(cx - other["center"][0], cy - other["center"][1])
                                    if odist <= 2.0 * max(v["pw"], other["pw"]):
                                        violation_type = "ILLEGAL OVERTAKE"
                                        break

            x1, y1, x2, y2 = v["bbox"]
            if violation_type:
                plate = self.plate_cache.get(tid, "")
                if use_anpr and not plate:
                    plate = self._read_vehicle_plate(img, v["bbox"], conf_thresh)
                    if plate:
                        self.plate_cache[tid] = plate

                lbl = f"{violation_type} | {plate}" if plate else violation_type
                items.append(
                    DetectionItem(
                        ai_type="traffic",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=lbl,
                        confidence=v["conf"],
                        alert_level="violation",
                        color=(0, 0, 255),
                        should_record=True,
                    )
                )
            else:
                items.append(
                    DetectionItem(
                        ai_type="traffic",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=f"{v['cls']} #{tid} (OK)",
                        confidence=v["conf"],
                        alert_level="info",
                        color=(0, 215, 140),
                        should_record=False,
                    )
                )

        # Prune stale trajectories & cache
        for stale in [k for k, t in self.trajectories.items() if not t or (now - t[-1][0]) > 5.0]:
            del self.trajectories[stale]
            self.plate_cache.pop(stale, None)

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"TRAFFIC: {item.label}", item.confidence, item.color)
