from fastapi import APIRouter
from backend.config import SettingsPayload, save_config


def create_events_router(manager):
    r = APIRouter(prefix="/api", tags=["events"])

    @r.get("/state")
    def get_state():
        with manager.state_lock:
            live_counts = {
                cam_id: getattr(w, "live_counts", {})
                for cam_id, w in manager.workers.items()
            }
            in_out_counts = {
                cam_id: getattr(w, "in_out_counts", {})
                for cam_id, w in manager.workers.items()
            }
            playback = {
                cam_id: w.reader.get_playback_state()
                for cam_id, w in manager.workers.items()
            }
            return {
                "config": manager.cfg,
                "detections": list(manager.recent_events),
                "active_workers": list(manager.workers.keys()),
                "live_counts": live_counts,
                "in_out_counts": in_out_counts,
                "playback": playback,
            }

    @r.post("/settings")
    def update_settings(payload: SettingsPayload):
        val = max(0.10, min(0.99, payload.confidence_threshold))
        manager.cfg["confidence_threshold"] = round(val, 2)
        if payload.world_confidence is not None:
            wval = max(0.08, min(0.95, payload.world_confidence))
            manager.cfg["world_confidence"] = round(wval, 2)
        save_config(manager.cfg)
        return {
            "status": "ok",
            "confidence_threshold": manager.cfg["confidence_threshold"],
            "world_confidence": manager.cfg.get("world_confidence", 0.25),
        }

    @r.post("/detections/clear")
    def clear_detections():
        with manager.state_lock:
            manager.recent_events.clear()
        return {"status": "ok"}

    return r
