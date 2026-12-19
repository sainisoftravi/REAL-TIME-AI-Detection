import os
import time
import threading
import cv2
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

CLASS_NAME_TO_ID = {
    "person": 0,
    "bicycle": 1,
    "car": 2,
    "motorcycle": 3,
    "bus": 5,
    "truck": 7,
}


class InOutCountingEngine(BaseAIEngine):
    """
    Two-Lane / Tripwire IN & OUT Person & Vehicle Counting Engine.
    - If camera has ROIs tagged with role='in' or role='out', counts each track_id once per zone role.
    - If no IN/OUT ROI is tagged, uses a horizontal center tripwire line (down=IN, up=OUT).
    """

    ai_type = "in_out"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[IN_OUT] Loading Pose/Object+ByteTrack model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

        self.state_lock = threading.Lock()
        # cam_id -> state dict
        self.cam_states: dict[str, dict] = {}

    def _get_cam_state(self, cam_id: str) -> dict:
        with self.state_lock:
            st = self.cam_states.get(cam_id)
            if st is None:
                st = {
                    "in_people": 0,
                    "in_vehicles": 0,
                    "out_people": 0,
                    "out_vehicles": 0,
                    "counted_in": set(),
                    "counted_out": set(),
                    "prev_y": {},
                    "last_seen": {},
                }
                self.cam_states[cam_id] = st
            return st

    def get_counts(self, cam_id: str) -> dict:
        st = self._get_cam_state(cam_id)
        with self.state_lock:
            return {
                "in_people": st["in_people"],
                "in_vehicles": st["in_vehicles"],
                "out_people": st["out_people"],
                "out_vehicles": st["out_vehicles"],
                "net_people": max(0, st["in_people"] - st["out_people"]),
                "net_vehicles": max(0, st["in_vehicles"] - st["out_vehicles"]),
            }

    def reset_counts(self, cam_id: str):
        with self.state_lock:
            self.cam_states[cam_id] = {
                "in_people": 0,
                "in_vehicles": 0,
                "out_people": 0,
                "out_vehicles": 0,
                "counted_in": set(),
                "counted_out": set(),
                "prev_y": {},
                "last_seen": {},
            }

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        now = time.time()
        cam_id = str(options.get("_cam_id", "default"))
        selected = [c.strip().lower() for c in (options.get("in_out_classes") or list(CLASS_NAME_TO_ID.keys()))]
        allowed_ids = sorted({CLASS_NAME_TO_ID[c] for c in selected if c in CLASS_NAME_TO_ID}) or [0, 2, 3, 5, 7]
        record_events = bool(options.get("in_out_record", True))
        roi_roles = options.get("_roi_roles") or []  # list of (name, role, poly_pts)
        has_in_out_rois = any(role in ("in", "out") for _, role, _ in roi_roles)

        eff_conf = min(conf_thresh, 0.40)

        with self.lock:
            results = self.model.track(
                img,
                persist=True,
                tracker="bytetrack.yaml",
                classes=allowed_ids,
                conf=eff_conf,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        h, w = img.shape[:2]
        mid_y = h * 0.5
        st = self._get_cam_state(cam_id)
        items = []

        for r in results:
            if r.boxes is None or len(r.boxes) == 0:
                continue
            ids = r.boxes.id.int().tolist() if r.boxes.id is not None else list(range(len(r.boxes)))
            names = r.names
            for idx, box in enumerate(r.boxes):
                tid = int(ids[idx])
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id)).upper()
                is_person = cls_id == 0

                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                fx1, fy1, fx2, fy2 = x1 + ox, y1 + oy, x2 + ox, y2 + oy
                cx, cy = (fx1 + fx2) * 0.5, (fy1 + fy2) * 0.5

                direction = None
                newly_counted = False

                with self.state_lock:
                    st["last_seen"][tid] = now
                    if has_in_out_rois:
                        for _, role, poly_pts in roi_roles:
                            if role not in ("in", "out"):
                                continue
                            if cv2.pointPolygonTest(poly_pts, (cx, cy), False) >= 0:
                                direction = role.upper()
                                if role == "in" and tid not in st["counted_in"]:
                                    st["counted_in"].add(tid)
                                    if is_person:
                                        st["in_people"] += 1
                                    else:
                                        st["in_vehicles"] += 1
                                    newly_counted = True
                                elif role == "out" and tid not in st["counted_out"]:
                                    st["counted_out"].add(tid)
                                    if is_person:
                                        st["out_people"] += 1
                                    else:
                                        st["out_vehicles"] += 1
                                    newly_counted = True
                                break
                    else:
                        # Horizontal center tripwire fallback (down=IN, up=OUT)
                        prev_cy = st["prev_y"].get(tid)
                        st["prev_y"][tid] = cy
                        if prev_cy is not None:
                            if prev_cy < mid_y <= cy and tid not in st["counted_in"]:
                                direction = "IN"
                                st["counted_in"].add(tid)
                                if is_person:
                                    st["in_people"] += 1
                                else:
                                    st["in_vehicles"] += 1
                                newly_counted = True
                            elif prev_cy > mid_y >= cy and tid not in st["counted_out"]:
                                direction = "OUT"
                                st["counted_out"].add(tid)
                                if is_person:
                                    st["out_people"] += 1
                                else:
                                    st["out_vehicles"] += 1
                                newly_counted = True

                    if direction is None:
                        if tid in st["counted_in"]:
                            direction = "IN"
                        elif tid in st["counted_out"]:
                            direction = "OUT"

                if direction == "IN":
                    color = (0, 230, 120)
                    lbl = f"IN: {cls_name} #{tid}"
                elif direction == "OUT":
                    color = (0, 140, 255)
                    lbl = f"OUT: {cls_name} #{tid}"
                else:
                    color = (180, 200, 220)
                    lbl = f"{cls_name} #{tid}"

                items.append(
                    DetectionItem(
                        ai_type="in_out",
                        bbox=(fx1, fy1, fx2, fy2),
                        label=lbl,
                        confidence=conf,
                        alert_level="info",
                        color=color,
                        should_record=bool(record_events and newly_counted),
                    )
                )

        # Prune stale track IDs older than 8s
        with self.state_lock:
            stale_ids = [k for k, ts in st["last_seen"].items() if (now - ts) > 8.0]
            for sid in stale_ids:
                st["last_seen"].pop(sid, None)
                st["prev_y"].pop(sid, None)
                st["counted_in"].discard(sid)
                st["counted_out"].discard(sid)

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        # in_out runs on full frame via CameraWorker so a single track_id spans both IN and OUT zones
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=640)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, item.label, item.confidence, item.color)
