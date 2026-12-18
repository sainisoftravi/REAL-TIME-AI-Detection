import os
import math
import time
from collections import deque
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context


def _point_in_box(pt, box, pad: float = 0.0) -> bool:
    if pt is None:
        return False
    px, py = pt
    if px <= 1.0 and py <= 1.0:
        return False
    x1, y1, x2, y2 = box
    return (x1 - pad) <= px <= (x2 + pad) and (y1 - pad) <= py <= (y2 + pad)


class BehaviorFightEngine(BaseAIEngine):
    """
    Real-time Group Behavior & Fight Detection with 'Who Started First' (Instigator) Attribution.
    Uses yolo11s-pose + ByteTrack + rolling 5s per-person wrist/lunge kinetic timeline.
    """

    ai_type = "behavior"

    def __init__(self):
        super().__init__()
        pose_name = os.environ.get("POSE_MODEL_PATH", "yolo11s-pose.pt")
        local_pose = os.path.join(MODELS_DIR, pose_name)
        model_ref = local_pose if os.path.exists(local_pose) else pose_name

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[BEHAVIOR] Loading Pose+ByteTrack model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

        # Rolling 5s history per track_id: deque of (ts, bbox, lw, rw, center, aggression, target_tid)
        self.history: dict[int, deque] = {}
        self.fight_active_until: float = 0.0
        self.instigator_id: int | None = None
        self.fight_participants: set[int] = set()

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        now = time.time()
        eff_conf = min(conf_thresh, 0.40)

        with self.lock:
            results = self.model.track(
                img,
                persist=True,
                tracker="bytetrack.yaml",
                conf=eff_conf,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        persons = []
        for r in results:
            if r.boxes is None or len(r.boxes) == 0:
                continue
            ids = r.boxes.id.int().tolist() if r.boxes.id is not None else list(range(len(r.boxes)))
            kpts_xy = r.keypoints.xy.cpu().tolist() if r.keypoints is not None else [None] * len(r.boxes)

            for idx, box in enumerate(r.boxes):
                tid = int(ids[idx])
                conf = float(box.conf[0])
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                pw, ph = max(1, x2 - x1), max(1, y2 - y1)
                if pw < 24 or ph < 40:
                    continue
                kp = kpts_xy[idx] if idx < len(kpts_xy) else None
                lw = tuple(kp[9]) if (kp and len(kp) > 9) else None
                rw = tuple(kp[10]) if (kp and len(kp) > 10) else None
                persons.append({
                    "tid": tid,
                    "conf": conf,
                    "bbox": (x1, y1, x2, y2),
                    "pw": pw,
                    "ph": ph,
                    "center": ((x1 + x2) * 0.5, (y1 + y2) * 0.5),
                    "lw": lw,
                    "rw": rw,
                })

        # Compute per-person kinetic aggression & detect physical strikes toward another person
        strike_pairs = []
        current_agg: dict[int, float] = {}

        for p in persons:
            tid = p["tid"]
            hist = self.history.setdefault(tid, deque(maxlen=150))
            agg = 0.0

            if hist:
                prev_ts, _, prev_lw, prev_rw, prev_c, _, _ = hist[-1]
                dt = max(0.02, now - prev_ts)
                if dt < 1.0:
                    for cur_w, prev_w in ((p["lw"], prev_lw), (p["rw"], prev_rw)):
                        if cur_w and prev_w and cur_w[0] > 1 and prev_w[0] > 1:
                            w_speed = math.hypot(cur_w[0] - prev_w[0], cur_w[1] - prev_w[1]) / (dt * p["ph"])
                            agg = max(agg, min(1.0, w_speed / 1.8))

                    c_speed = math.hypot(p["center"][0] - prev_c[0], p["center"][1] - prev_c[1]) / (dt * p["pw"])
                    agg = max(agg, min(0.8, c_speed / 2.2))

            # Check if this person's moving wrist enters another person's upper-body/head zone
            target_tid = None
            for other in persons:
                if other["tid"] == tid:
                    continue
                dist = math.hypot(p["center"][0] - other["center"][0], p["center"][1] - other["center"][1])
                if dist > 2.4 * max(p["pw"], other["pw"]):
                    continue

                ox1, oy1, ox2, oy2 = other["bbox"]
                upper_box = (ox1, oy1, ox2, oy1 + int(other["ph"] * 0.72))
                pad = 0.12 * other["pw"]
                hit = _point_in_box(p["lw"], upper_box, pad) or _point_in_box(p["rw"], upper_box, pad)
                if hit and agg >= 0.35:
                    agg = max(agg, 0.85)
                    target_tid = other["tid"]
                    strike_pairs.append((tid, other["tid"]))

            current_agg[tid] = agg
            hist.append((now, p["bbox"], p["lw"], p["rw"], p["center"], agg, target_tid))
            while hist and (now - hist[0][0]) > 5.0:
                hist.popleft()

        # Prune stale tracks
        for stale_tid in [k for k, h in self.history.items() if not h or (now - h[-1][0]) > 5.0]:
            del self.history[stale_tid]

        # Check if a group fight / altercation is occurring
        aggressive_nearby = set()
        for a, b in strike_pairs:
            aggressive_nearby.add(a)
            aggressive_nearby.add(b)

        if not aggressive_nearby:
            for i, pa in enumerate(persons):
                for pb in persons[i + 1:]:
                    dist = math.hypot(pa["center"][0] - pb["center"][0], pa["center"][1] - pb["center"][1])
                    if dist <= 2.2 * max(pa["pw"], pb["pw"]):
                        if current_agg.get(pa["tid"], 0.0) >= 0.52 and current_agg.get(pb["tid"], 0.0) >= 0.45:
                            aggressive_nearby.add(pa["tid"])
                            aggressive_nearby.add(pb["tid"])

        if aggressive_nearby:
            self.fight_active_until = now + 3.0
            self.fight_participants.update(aggressive_nearby)

            # Determine WHO STARTED FIRST by scanning the last 4.0s of kinetic history
            if self.instigator_id is None:
                earliest_ts = now + 1.0
                first_tid = None
                for ptid in self.fight_participants:
                    for h_ts, _, _, _, _, h_agg, h_target in self.history.get(ptid, []):
                        if (now - h_ts) <= 4.0 and (h_agg >= 0.45 or h_target is not None):
                            if h_ts < earliest_ts:
                                earliest_ts = h_ts
                                first_tid = ptid
                            break
                self.instigator_id = first_tid if first_tid is not None else min(aggressive_nearby)

        fight_on = now <= self.fight_active_until
        if not fight_on:
            self.instigator_id = None
            self.fight_participants.clear()

        items = []
        for p in persons:
            tid = p["tid"]
            x1, y1, x2, y2 = p["bbox"]
            if fight_on and tid == self.instigator_id:
                label = f"INSTIGATOR: PERSON #{tid} (STARTED FIRST)"
                color = (0, 0, 255)
                alert = "violation"
                record = True
            elif fight_on and tid in self.fight_participants:
                label = f"FIGHTING: PERSON #{tid}"
                color = (0, 140, 255)
                alert = "violation"
                record = True
            else:
                label = f"PERSON #{tid} (NORMAL)"
                color = (0, 215, 140)
                alert = "info"
                record = False

            items.append(
                DetectionItem(
                    ai_type="behavior",
                    bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                    label=label,
                    confidence=max(p["conf"], current_agg.get(tid, 0.0)),
                    alert_level=alert,
                    color=color,
                    should_record=record,
                )
            )

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"BEHAVIOR: {item.label}", item.confidence, item.color)
