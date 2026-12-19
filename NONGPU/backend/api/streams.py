import os
import time
import cv2
import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, FileResponse

from backend.config import SAVE_DIR, FACE_DIR

router = APIRouter()


def _offline_jpeg(msg: str = "Camera Disabled") -> bytes:
    blank = np.full((480, 854, 3), (18, 20, 26), dtype=np.uint8)
    cv2.putText(blank, msg, (260, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (140, 150, 165), 2)
    _, buf = cv2.imencode(".jpg", blank)
    return buf.tobytes()


def create_streams_router(manager):
    r = APIRouter()

    @r.get("/video_feed/{cam_id}")
    def video_feed(cam_id: str):
        def stream():
            disabled_frame = _offline_jpeg("Camera Paused / Disabled")
            while True:
                worker = manager.workers.get(cam_id)
                frame_bytes = worker.latest_jpeg if worker else disabled_frame
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
                )
                time.sleep(0.035)

        return StreamingResponse(stream(), media_type="multipart/x-mixed-replace; boundary=frame")

    @r.get("/captures/{filename}")
    def get_capture(filename: str, download: bool = False):
        safe_name = os.path.basename(filename)
        path = os.path.join(SAVE_DIR, safe_name)
        if not os.path.exists(path):
            raise HTTPException(status_code=404, detail="File not ready or not found")
        media_type = "video/mp4" if safe_name.endswith(".mp4") else "image/jpeg"
        headers = {"Content-Disposition": f'attachment; filename="{safe_name}"'} if download else None
        return FileResponse(path, media_type=media_type, headers=headers)

    @r.get("/face_gallery/{filename}")
    def get_face_image(filename: str):
        safe_name = os.path.basename(filename)
        path = os.path.join(FACE_DIR, safe_name)
        if not os.path.exists(path):
            raise HTTPException(status_code=404, detail="Face image not found")
        return FileResponse(path, media_type="image/jpeg")

    return r
