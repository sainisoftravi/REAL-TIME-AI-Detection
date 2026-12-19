import os
import json
import uuid
import shutil
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from backend.config import (
    AVAILABLE_AI_MODULES,
    DEFAULT_AI_OPTIONS,
    VIDEOS_DIR,
    CameraPayload,
    ROIZonePayload,
    save_config,
)


class PlaybackPayload(BaseModel):
    action: str  # "toggle" | "pause" | "play" | "seek" | "step"
    value: float = 0.0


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
                role = payload.role.lower() if payload.role.lower() in ("normal", "in", "out") else "normal"
                new_roi = {
                    "id": f"roi-{uuid.uuid4().hex[:5]}",
                    "name": payload.name.strip() or f"Zone {zone_idx}",
                    "role": role,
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

    @r.post("/{cam_id}/playback")
    def control_playback(cam_id: str, payload: PlaybackPayload):
        worker = manager.workers.get(cam_id)
        if not worker:
            raise HTTPException(status_code=404, detail="Active worker not found")
        act = payload.action.lower()
        if act == "toggle":
            worker.reader.toggle_pause()
        elif act == "pause":
            worker.reader.set_paused(True)
        elif act == "play":
            worker.reader.set_paused(False)
        elif act == "seek":
            worker.reader.seek_seconds(payload.value)
        elif act == "step":
            worker.reader.step_seconds(payload.value)
        else:
            raise HTTPException(status_code=400, detail="Invalid playback action")
        return {"status": "ok", "playback": worker.reader.get_playback_state()}

    @r.post("/{cam_id}/reset_in_out")
    def reset_in_out_counts(cam_id: str):
        if manager.registry.is_loaded("in_out"):
            manager.registry.get("in_out").reset_counts(cam_id)
        worker = manager.workers.get(cam_id)
        if worker:
            worker.in_out_counts = {"in_people": 0, "in_vehicles": 0, "out_people": 0, "out_vehicles": 0, "net_people": 0, "net_vehicles": 0}
        return {"status": "ok"}

    @r.post("/upload_video")
    async def upload_video_source(
        name: str = Form(""),
        ai_modules: str = Form('["anpr"]'),
        ai_options: str = Form("{}"),
        file: UploadFile = File(...),
    ):
        ext = os.path.splitext(file.filename or "video.mp4")[1] or ".mp4"
        safe_fname = f"vid-{uuid.uuid4().hex[:8]}{ext}"
        dest_path = os.path.join(VIDEOS_DIR, safe_fname)

        with open(dest_path, "wb") as out_f:
            shutil.copyfileobj(file.file, out_f)

        try:
            parsed_modules = [m for m in json.loads(ai_modules) if m in AVAILABLE_AI_MODULES] or ["anpr"]
        except Exception:
            parsed_modules = ["anpr"]

        try:
            parsed_opts = json.loads(ai_options)
            if not isinstance(parsed_opts, dict):
                parsed_opts = dict(DEFAULT_AI_OPTIONS)
        except Exception:
            parsed_opts = dict(DEFAULT_AI_OPTIONS)

        idx = len(manager.cfg["cameras"]) + 1
        new_cam = {
            "id": f"cam-{uuid.uuid4().hex[:6]}",
            "name": name.strip() or os.path.splitext(file.filename or f"Video {idx}")[0],
            "rtsp_url": dest_path,
            "enabled": True,
            "ai_modules": parsed_modules,
            "ai_options": parsed_opts,
            "rois": [],
        }
        manager.cfg["cameras"].append(new_cam)
        save_config(manager.cfg)
        manager.sync_workers()
        return {"status": "ok", "camera": new_cam}

    @r.delete("/{cam_id}")
    def delete_camera(cam_id: str):
        kept = []
        for c in manager.cfg["cameras"]:
            if c["id"] == cam_id:
                src = c.get("rtsp_url", "")
                if src.startswith(VIDEOS_DIR) and os.path.exists(src):
                    try:
                        os.remove(src)
                    except OSError:
                        pass
            else:
                kept.append(c)
        manager.cfg["cameras"] = kept
        save_config(manager.cfg)
        manager.sync_workers()
        return {"status": "ok"}

    return r
