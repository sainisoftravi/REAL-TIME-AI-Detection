import os
import re
import threading
from datetime import datetime
from collections import deque
import cv2

from backend.config import SAVE_DIR, load_config
from backend.core import db
from backend.ai_engines.registry import AIRegistry
from backend.core.camera_worker import CameraWorker


class MultiCameraAIManager:
    """Manages shared GPU AI engines and all active CameraWorkers."""

    def __init__(self):
        db.init_db()
        self.cfg = load_config()
        self.state_lock = threading.Lock()
        self.sync_lock = threading.Lock()
        self.workers: dict[str, CameraWorker] = {}
        past_events, _ = db.query_events(limit=80)
        self.recent_events = deque(past_events, maxlen=80)
        self.registry = AIRegistry()

        needed_ais = sorted({
            ai
            for cam in self.cfg.get("cameras", [])
            if cam.get("enabled", True)
            for ai in cam.get("ai_modules", ["anpr"])
        })
        if needed_ais:
            self.registry.preload(needed_ais)

        self.sync_workers()

    def record_detection(self, cam_id: str, cam_name: str, finalized: dict) -> str:
        safe_cam = re.sub(r"[^A-Za-z0-9_-]", "", cam_name) or cam_id
        safe_lbl = re.sub(r"[^A-Za-z0-9_-]", "", finalized["text"])[:32] or "event"
        ai_type = finalized.get("ai_type", "anpr")
        ts_prefix = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        detail_file = f"{ts_prefix}_{safe_cam}_{ai_type}_{safe_lbl}_detail.jpg"
        context_file = f"{ts_prefix}_{safe_cam}_{ai_type}_{safe_lbl}_context.jpg"
        video_file = f"{ts_prefix}_{safe_cam}_{ai_type}_{safe_lbl}_clip.mp4"

        cv2.imwrite(os.path.join(SAVE_DIR, detail_file), finalized["detail_crop"], [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        cv2.imwrite(os.path.join(SAVE_DIR, context_file), finalized["context_crop"], [int(cv2.IMWRITE_JPEG_QUALITY), 94])

        event_obj = {
            "ai_type": ai_type,
            "alert_level": finalized.get("alert_level", "info"),
            "text": finalized["text"],
            "conf": round(finalized["conf"] * 100, 1),
            "time": finalized["time"],
            "camera_id": cam_id,
            "camera": cam_name,
            "zone": finalized.get("zone", "Full Frame"),
            "plate_url": f"/captures/{detail_file}",
            "vehicle_url": f"/captures/{context_file}",
            "video_url": f"/captures/{video_file}",
        }

        def _persist_bg(ev):
            try:
                ev["id"] = db.insert_event(ev)
            except Exception as exc:
                print(f"[DB] Failed to persist detection event: {exc}")

        threading.Thread(target=_persist_bg, args=(event_obj,), daemon=True).start()

        with self.state_lock:
            self.recent_events.appendleft(event_obj)

        print(f"[{finalized['time']}] [{ai_type.upper()}] [{cam_name} | {finalized.get('zone')}] -> {finalized['text']} ({finalized['conf']:.0%})")
        return os.path.join(SAVE_DIR, video_file)

    def sync_workers(self):
        with self.sync_lock:
            desired = {
                c["id"]: c for c in self.cfg.get("cameras", []) if c.get("enabled", True) and c.get("rtsp_url")
            }

            for cam_id in list(self.workers.keys()):
                worker = self.workers.get(cam_id)
                if worker is None:
                    continue
                if cam_id not in desired or desired[cam_id]["rtsp_url"] != worker.rtsp_url:
                    print(f"Stopping camera worker: {worker.name} ({cam_id})")
                    self.workers.pop(cam_id, None)
                    worker.stop()
                else:
                    worker.name = desired[cam_id]["name"]
                    worker.rois = desired[cam_id].get("rois", [])
                    new_ais = desired[cam_id].get("ai_modules", ["anpr"])
                    worker.ai_modules = new_ais
                    worker.ai_options = desired[cam_id].get("ai_options", {})
                    if any(not self.registry.is_loaded(m) for m in new_ais):
                        threading.Thread(target=self.registry.preload, args=(list(new_ais),), daemon=True).start()

            for cam_id, cam_cfg in desired.items():
                if cam_id not in self.workers:
                    print(f"Starting camera worker: {cam_cfg['name']} ({cam_cfg['rtsp_url']}) -> AI: {cam_cfg.get('ai_modules', ['anpr'])}")
                    self.workers[cam_id] = CameraWorker(cam_cfg, self)
