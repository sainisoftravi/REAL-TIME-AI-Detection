import io
import csv
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.config import SettingsPayload, save_config
from backend.core import db


class EventStatusPayload(BaseModel):
    status: str  # "new" | "verified" | "false_positive"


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

    @r.get("/events")
    def list_events(
        ai_type: str = "",
        camera_id: str = "",
        alert_level: str = "",
        status: str = "",
        q: str = "",
        min_conf: float = 0.0,
        date_from: str = "",
        date_to: str = "",
        limit: int = 50,
        offset: int = 0,
    ):
        items, total = db.query_events(
            ai_type=ai_type,
            camera_id=camera_id,
            alert_level=alert_level,
            status=status,
            q=q,
            min_conf=min_conf,
            date_from=date_from,
            date_to=date_to,
            limit=max(1, min(200, limit)),
            offset=max(0, offset),
        )
        return {"items": items, "total": total}

    @r.get("/events/stats")
    def event_stats():
        return db.get_event_stats()

    @r.get("/events/export.csv")
    def export_events_csv(
        ai_type: str = "",
        camera_id: str = "",
        alert_level: str = "",
        status: str = "",
        q: str = "",
        min_conf: float = 0.0,
        date_from: str = "",
        date_to: str = "",
    ):
        items, _ = db.query_events(
            ai_type=ai_type,
            camera_id=camera_id,
            alert_level=alert_level,
            status=status,
            q=q,
            min_conf=min_conf,
            date_from=date_from,
            date_to=date_to,
            limit=5000,
            offset=0,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Time", "AI Module", "Alert Level", "Label", "Confidence %", "Camera", "Zone", "Status", "Context Image", "Detail Image", "Video Clip"])
        for it in items:
            writer.writerow([
                it.get("id", ""),
                it.get("time", ""),
                it.get("ai_type", ""),
                it.get("alert_level", ""),
                it.get("text", ""),
                it.get("conf", ""),
                it.get("camera", ""),
                it.get("zone", ""),
                it.get("status", "new"),
                it.get("vehicle_url", ""),
                it.get("plate_url", ""),
                it.get("video_url", ""),
            ])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="detections_export.csv"'},
        )

    @r.patch("/events/{event_id}")
    def patch_event(event_id: int, payload: EventStatusPayload):
        if not db.update_event_status(event_id, payload.status):
            raise HTTPException(status_code=404, detail="Event not found or invalid status")
        with manager.state_lock:
            for ev in manager.recent_events:
                if ev.get("id") == event_id:
                    ev["status"] = payload.status
        return {"status": "ok"}

    @r.delete("/events/{event_id}")
    def remove_event(event_id: int):
        if not db.delete_event(event_id):
            raise HTTPException(status_code=404, detail="Event not found")
        with manager.state_lock:
            manager.recent_events = type(manager.recent_events)(
                [ev for ev in manager.recent_events if ev.get("id") != event_id],
                maxlen=80,
            )
        return {"status": "ok"}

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
        db.clear_events()
        return {"status": "ok"}

    return r
