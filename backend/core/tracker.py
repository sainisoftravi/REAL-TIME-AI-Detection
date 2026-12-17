import math
import time
from datetime import datetime
from collections import Counter


class EventTrackManager:
    """Groups consecutive detections of the same AI type & spatial target into one finalized event."""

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
    ):
        now = time.time()
        x1, y1, x2, y2 = bbox
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

        best_track = None
        best_dist = self.max_dist
        for trk in self.tracks:
            if trk["ai_type"] == ai_type and (now - trk["last_seen"] <= self.exit_timeout):
                dist = math.hypot(cx - trk["cx"], cy - trk["cy"])
                if dist < best_dist:
                    best_dist = dist
                    best_track = trk

        if best_track is None:
            best_track = {
                "ai_type": ai_type,
                "cx": cx,
                "cy": cy,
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

        best_track["cx"] = cx
        best_track["cy"] = cy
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
