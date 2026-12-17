from fastapi import APIRouter
from backend.config import SettingsPayload, save_config


def create_events_router(manager):
    r = APIRouter(prefix="/api", tags=["events"])

    @r.get("/state")
    def get_state():
        with manager.state_lock:
            return {
                "config": manager.cfg,
                "detections": list(manager.recent_events),
                "active_workers": list(manager.workers.keys()),
            }

    @r.post("/settings")
    def update_settings(payload: SettingsPayload):
        val = max(0.10, min(0.99, payload.confidence_threshold))
        manager.cfg["confidence_threshold"] = round(val, 2)
        save_config(manager.cfg)
        return {"status": "ok", "confidence_threshold": manager.cfg["confidence_threshold"]}

    @r.post("/detections/clear")
    def clear_detections():
        with manager.state_lock:
            manager.recent_events.clear()
        return {"status": "ok"}

    return r
