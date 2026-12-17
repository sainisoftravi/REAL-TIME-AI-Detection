import uuid
from fastapi import APIRouter, HTTPException

from backend.config import (
    AVAILABLE_AI_MODULES,
    DEFAULT_AI_OPTIONS,
    CameraPayload,
    ROIZonePayload,
    save_config,
)


def create_cameras_router(manager):
    r = APIRouter(prefix="/api/cameras", tags=["cameras"])

    @r.post("")
    def add_camera(payload: CameraPayload):
        idx = len(manager.cfg["cameras"]) + 1
        modules = [m for m in payload.ai_modules if m in AVAILABLE_AI_MODULES] or ["anpr"]
        new_cam = {
            "id": f"cam-{uuid.uuid4().hex[:6]}",
            "name": payload.name.strip() or f"Camera {idx}",
            "rtsp_url": payload.rtsp_url.strip(),
            "enabled": True,
            "ai_modules": modules,
            "ai_options": payload.ai_options or dict(DEFAULT_AI_OPTIONS),
            "rois": [],
        }
        manager.cfg["cameras"].append(new_cam)
        save_config(manager.cfg)
        manager.sync_workers()
        return {"status": "ok", "camera": new_cam}

    @r.put("/{cam_id}")
    def edit_camera(cam_id: str, payload: CameraPayload):
        modules = [m for m in payload.ai_modules if m in AVAILABLE_AI_MODULES] or ["anpr"]
        for cam in manager.cfg["cameras"]:
            if cam["id"] == cam_id:
                cam["name"] = payload.name.strip() or cam["name"]
                cam["rtsp_url"] = payload.rtsp_url.strip()
                cam["enabled"] = payload.enabled
                cam["ai_modules"] = modules
                if payload.ai_options is not None:
                    cam["ai_options"] = payload.ai_options
                save_config(manager.cfg)
                manager.sync_workers()
                return {"status": "ok", "camera": cam}
        raise HTTPException(status_code=404, detail="Camera not found")

    @r.post("/{cam_id}/rois")
    def add_camera_roi(cam_id: str, payload: ROIZonePayload):
        cleaned = [
            [round(max(0.0, min(1.0, float(pt[0]))), 4), round(max(0.0, min(1.0, float(pt[1]))), 4)]
            for pt in payload.points
            if len(pt) >= 2
        ]
        if len(cleaned) < 3:
            raise HTTPException(status_code=400, detail="Polygon requires at least 3 points")

        for cam in manager.cfg["cameras"]:
            if cam["id"] == cam_id:
                cam.setdefault("rois", [])
                zone_idx = len(cam["rois"]) + 1
                new_roi = {
                    "id": f"roi-{uuid.uuid4().hex[:5]}",
                    "name": payload.name.strip() or f"Zone {zone_idx}",
                    "points": cleaned,
                }
                cam["rois"].append(new_roi)
                save_config(manager.cfg)
                manager.sync_workers()
                return {"status": "ok", "roi": new_roi}
        raise HTTPException(status_code=404, detail="Camera not found")

    @r.delete("/{cam_id}/rois/{roi_id}")
    def delete_camera_roi(cam_id: str, roi_id: str):
        for cam in manager.cfg["cameras"]:
            if cam["id"] == cam_id:
                cam["rois"] = [r for r in cam.get("rois", []) if r["id"] != roi_id]
                save_config(manager.cfg)
                manager.sync_workers()
                return {"status": "ok"}
        raise HTTPException(status_code=404, detail="Camera not found")

    @r.delete("/{cam_id}/rois")
    def clear_camera_rois(cam_id: str):
        for cam in manager.cfg["cameras"]:
            if cam["id"] == cam_id:
                cam["rois"] = []
                save_config(manager.cfg)
                manager.sync_workers()
                return {"status": "ok"}
        raise HTTPException(status_code=404, detail="Camera not found")

    @r.post("/{cam_id}/toggle")
    def toggle_camera(cam_id: str):
        for cam in manager.cfg["cameras"]:
            if cam["id"] == cam_id:
                cam["enabled"] = not cam.get("enabled", True)
                save_config(manager.cfg)
                manager.sync_workers()
                return {"status": "ok", "enabled": cam["enabled"]}
        raise HTTPException(status_code=404, detail="Camera not found")

    @r.delete("/{cam_id}")
    def delete_camera(cam_id: str):
        manager.cfg["cameras"] = [c for c in manager.cfg["cameras"] if c["id"] != cam_id]
        save_config(manager.cfg)
        manager.sync_workers()
        return {"status": "ok"}

    return r
