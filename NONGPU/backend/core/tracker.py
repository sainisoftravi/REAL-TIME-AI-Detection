import math
import time
from datetime import datetime
from collections import Counter


def _bbox_iou(box_a: tuple, box_b: tuple) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw = max(0, ix2 - ix1)
    ih = max(0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(area_a + area_b - inter)


class EventTrackManager:
    """Groups consecutive detections of the same target into finalized events without merging nearby people."""

    def __init__(self, max_dist: float = 180.0, exit_timeout: float = 1.0):
        self.tracks = []
        self.max_dist = max_dist
        self.exit_timeout = exit_timeout

    def update(
        self,
        ai_type: str,
        bbox: tuple,
        label: str,
        conf: float,
        detail_crop,
        context_crop,
        zone_name: str = "Full Frame",
        alert_level: str = "info",
        frame_ts: float = 0.0,
    ):
        now = time.time()
        x1, y1, x2, y2 = bbox
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

        best_track = None
        best_metric = -1.0 if ai_type != "anpr" else self.max_dist

        for trk in self.tracks:
            if trk["ai_type"] != ai_type or (now - trk["last_seen"] > self.exit_timeout):
                continue
            # Never merge two detections from the same video frame into one track
            if frame_ts and trk.get("last_frame_ts") == frame_ts:
                continue

            dist = math.hypot(cx - trk["cx"], cy - trk["cy"])

            if ai_type == "anpr":
                if dist < best_metric:
                    best_metric = dist
                    best_track = trk
            else:
                # For OD, PPE, and FR: match same label + IoU or tight centroid distance
                if trk.get("last_label") != label:
                    continue
                iou = _bbox_iou(bbox, trk["bbox"])
                if iou >= 0.18 or dist <= 75.0:
                    metric = iou * 1000.0 - dist
                    if metric > best_metric:
                        best_metric = metric
                        best_track = trk

        if best_track is None:
            best_track = {
                "ai_type": ai_type,
                "bbox": bbox,
                "cx": cx,
                "cy": cy,
                "last_label": label,
                "last_frame_ts": frame_ts,
                "first_seen": now,
                "last_seen": now,
                "reads": [],
                "best_detail_crop": detail_crop,
                "best_context_crop": context_crop,
                "best_score": -1.0,
                "zone": zone_name,
                "alert_level": alert_level,
            }
            self.tracks.append(best_track)

        best_track["bbox"] = bbox
        best_track["cx"] = cx
        best_track["cy"] = cy
        best_track["last_label"] = label
        best_track["last_frame_ts"] = frame_ts
        best_track["last_seen"] = now
        if zone_name:
            best_track["zone"] = zone_name
        if alert_level == "violation":
            best_track["alert_level"] = "violation"

        if label:
            length_bonus = 0.15 * len(label) if ai_type == "anpr" else 0.0
            score = conf * (1.0 + length_bonus)
            best_track["reads"].append((label, conf, score))
            if score > best_track["best_score"] and detail_crop is not None and detail_crop.size > 0:
                best_track["best_score"] = score
                best_track["best_detail_crop"] = detail_crop
                best_track["best_context_crop"] = context_crop

    def flush_completed(self):
        now = time.time()
        completed = []
        active = []

        for trk in self.tracks:
            if now - trk["last_seen"] > self.exit_timeout:
                if trk["reads"]:
                    votes = Counter()
                    best_conf_map = {}
                    for lbl, conf, score in trk["reads"]:
                        votes[lbl] += score
                        best_conf_map[lbl] = max(best_conf_map.get(lbl, 0.0), conf)

                    winner_label = votes.most_common(1)[0][0]
                    completed.append({
                        "ai_type": trk["ai_type"],
                        "text": winner_label,
                        "conf": best_conf_map[winner_label],
                        "detail_crop": trk["best_detail_crop"],
                        "context_crop": trk["best_context_crop"],
                        "zone": trk["zone"],
                        "alert_level": trk["alert_level"],
                        "first_seen": trk["first_seen"],
                        "last_seen": trk["last_seen"],
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    })
            else:
                active.append(trk)

        self.tracks = active
        return completed
