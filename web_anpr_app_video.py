import os
import re
import json
import time
import math
import uuid
import shutil
import subprocess
import threading
from datetime import datetime
from collections import deque, Counter

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from pydantic import BaseModel
from fast_alpr import ALPR

os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"

BASE_DIR = os.path.expanduser("~/live_anpr")
SAVE_DIR = os.path.join(BASE_DIR, "captures")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
os.makedirs(SAVE_DIR, exist_ok=True)


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            cfg = json.load(f)
        for cam in cfg.get("cameras", []):
            cam.setdefault("enabled", True)
            cam.setdefault("rois", [])
            old_poly = cam.pop("roi_polygon", None)
            if old_poly and len(old_poly) >= 3 and not cam["rois"]:
                cam["rois"].append({
                    "id": f"roi-{uuid.uuid4().hex[:5]}",
                    "name": "Zone 1",
                    "points": old_poly,
                })
        return cfg

    default_cfg = {
        "confidence_threshold": 0.80,
        "cameras": [
            {
                "id": "cam-1",
                "name": "Track / Gate Camera",
                "rtsp_url": "rtsp://10.10.10.50:8554/0b2a40cc-9406-4ccb-96db-0a1d6dca23d9",
                "enabled": True,
                "rois": [],
            }
        ],
    }
    save_config(default_cfg)
    return default_cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def upscale_and_sharpen(crop, target_w):
    """Upscales small crops to target_w using Lanczos4 and applies light unsharp masking."""
    if crop is None or crop.size == 0:
        return crop
    h, w = crop.shape[:2]
    if w < target_w:
        scale = target_w / max(w, 1)
        crop = cv2.resize(crop, (target_w, max(1, int(h * scale))), interpolation=cv2.INTER_LANCZOS4)
    blur = cv2.GaussianBlur(crop, (0, 0), 1.2)
    return cv2.addWeighted(crop, 1.4, blur, -0.4, 0)


def extract_dual_captures(clean_frame, bbox, plate_text="", conf=0.0):
    """
    1. plate_crop: 640px wide close-up of the number plate (supports both 1-line car and 2-line bike plates).
    2. vehicle_img: 800px wide zoomed-in shot of the full car/bike/scooty with NO label covering the vehicle.
    """
    h, w = clean_frame.shape[:2]
    x1, y1, x2, y2 = bbox
    pw = max(1, x2 - x1)
    ph = max(1, y2 - y1)
    aspect = pw / float(ph)

    # Extra vertical margin for square 2-line bike/scooty plates
    is_two_line = aspect < 2.2
    pad_x = max(10, int(pw * 0.22))
    pad_y = max(12, int(ph * (0.35 if is_two_line else 0.28)))
    px1, py1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    px2, py2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    plate_crop = upscale_and_sharpen(clean_frame[py1:py2, px1:px2].copy(), target_w=640)

    # Wider framing for two-wheelers so rider + bike/scooty are clearly visible
    if is_two_line:
        vx1 = max(0, int(x1 - pw * 3.2))
        vx2 = min(w, int(x2 + pw * 3.2))
        vy1 = max(0, int(y1 - ph * 5.5))
        vy2 = min(h, int(y2 + ph * 2.5))
    else:
        vx1 = max(0, int(x1 - pw * 2.4))
        vx2 = min(w, int(x2 + pw * 2.4))
        vy1 = max(0, int(y1 - ph * 6.0))
        vy2 = min(h, int(y2 + ph * 2.2))

    raw_vehicle = clean_frame[vy1:vy2, vx1:vx2].copy()
    if raw_vehicle.size == 0:
        return plate_crop, clean_frame.copy()

    orig_vh, orig_vw = raw_vehicle.shape[:2]
    target_vw = 800
    scale = (target_vw / max(orig_vw, 1)) if orig_vw < target_vw else 1.0
    vehicle_img = upscale_and_sharpen(raw_vehicle, target_w=target_vw)

    bx1 = int((x1 - vx1) * scale)
    by1 = int((y1 - vy1) * scale)
    bx2 = int((x2 - vx1) * scale)
    by2 = int((y2 - vy1) * scale)
    cv2.rectangle(vehicle_img, (bx1, by1), (bx2, by2), (0, 255, 0), 2)

    if plate_text:
        bar_h = 38
        header_bar = np.full((bar_h, vehicle_img.shape[1], 3), (20, 24, 30), dtype=np.uint8)
        cv2.putText(
            header_bar,
            f"PLATE: {plate_text}   |   CONF: {conf:.0%}",
            (14, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 255, 160),
            2,
        )
        vehicle_img = np.vstack((header_bar, vehicle_img))

    return plate_crop, vehicle_img


def write_mp4_clip(frames_with_ts, out_path):
    """Encodes a list of (timestamp, annotated_BGR_frame) tuples into a browser-playable H.264 MP4 clip."""
    if not frames_with_ts:
        return False

    frames = [f for _, f in frames_with_ts]
    if len(frames_with_ts) >= 2:
        span = max(0.2, frames_with_ts[-1][0] - frames_with_ts[0][0])
        fps = max(8.0, min(30.0, (len(frames_with_ts) - 1) / span))
    else:
        fps = 15.0

    # Frames are already resized to 960x540 (even dimensions required by libx264 yuv420p)
    out_w, out_h = 960, 540
    resized_frames = [
        f if (f.shape[1] == out_w and f.shape[0] == out_h) else cv2.resize(f, (out_w, out_h))
        for f in frames
    ]

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{out_w}x{out_h}",
            "-r", f"{fps:.2f}",
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            out_path,
        ]
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for rf in resized_frames:
                proc.stdin.write(rf.tobytes())
            proc.stdin.close()
            proc.wait(timeout=15)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                return True
        except Exception as e:
            print(f"[WARN] FFmpeg clip encode fallback: {e}")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (out_w, out_h))
    for rf in resized_frames:
        writer.write(rf)
    writer.release()
    return os.path.exists(out_path)


class LatestFrameReader:
    """Thread-safe RTSP reader that always delivers the latest frame."""
    def __init__(self, url):
        self.url = url
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._update, daemon=True)
        self.thread.start()

    def _update(self):
        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        try:
            while self.running:
                ret, frame = cap.read()
                if ret:
                    with self.lock:
                        self.frame = frame
                else:
                    time.sleep(0.5)
                    if self.running:
                        cap.release()
                        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
                        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        finally:
            cap.release()

    def read(self):
        with self.lock:
            return self.frame.copy() if self.frame is not None else None

    def stop(self):
        self.running = False
        self.thread.join(timeout=3.0)


class PlateTrackManager:
    """Groups consecutive detections of the same vehicle into one finalized event."""
    def __init__(self, max_dist=180, exit_timeout=0.8):
        self.tracks = []
        self.max_dist = max_dist
        self.exit_timeout = exit_timeout

    def update(self, bbox, text, conf, plate_crop, vehicle_crop, zone_name="Full Frame"):
        now = time.time()
        x1, y1, x2, y2 = bbox
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

        best_track = None
        best_dist = self.max_dist
        for trk in self.tracks:
            if now - trk["last_seen"] <= self.exit_timeout:
                dist = math.hypot(cx - trk["cx"], cy - trk["cy"])
                if dist < best_dist:
                    best_dist = dist
                    best_track = trk

        if best_track is None:
            best_track = {
                "cx": cx,
                "cy": cy,
                "first_seen": now,
                "last_seen": now,
                "reads": [],
                "best_plate_crop": plate_crop,
                "best_vehicle_crop": vehicle_crop,
                "best_score": -1.0,
                "zone": zone_name,
            }
            self.tracks.append(best_track)

        best_track["cx"] = cx
        best_track["cy"] = cy
        best_track["last_seen"] = now
        if zone_name:
            best_track["zone"] = zone_name

        if text:
            score = conf * (1.0 + 0.15 * len(text))
            best_track["reads"].append((text, conf, score))
            if score > best_track["best_score"] and plate_crop.size > 0:
                best_track["best_score"] = score
                best_track["best_plate_crop"] = plate_crop
                best_track["best_vehicle_crop"] = vehicle_crop

    def flush_completed(self):
        now = time.time()
        completed = []
        active = []

        for trk in self.tracks:
            if now - trk["last_seen"] > self.exit_timeout:
                if trk["reads"]:
                    votes = Counter()
                    best_conf_map = {}
                    for txt, conf, score in trk["reads"]:
                        votes[txt] += score
                        best_conf_map[txt] = max(best_conf_map.get(txt, 0.0), conf)

                    winner_text = votes.most_common(1)[0][0]
                    completed.append({
                        "text": winner_text,
                        "conf": best_conf_map[winner_text],
                        "plate_crop": trk["best_plate_crop"],
                        "vehicle_crop": trk["best_vehicle_crop"],
                        "zone": trk["zone"],
                        "first_seen": trk["first_seen"],
                        "last_seen": trk["last_seen"],
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    })
            else:
                active.append(trk)

        self.tracks = active
        return completed


ROI_PALETTE = [
    (0, 215, 255),
    (255, 180, 0),
    (220, 90, 255),
    (80, 255, 140),
    (0, 140, 255),
]


class CameraWorker:
    """Dedicated capture, multi-ROI polygon inference (car/bus + bike/scooty), tracking, and clip recording."""
    def __init__(self, cam_cfg, manager):
        self.cam_id = cam_cfg["id"]
        self.name = cam_cfg["name"]
        self.rtsp_url = cam_cfg["rtsp_url"]
        self.rois = cam_cfg.get("rois", [])
        self.manager = manager
        self.running = True
        self.latest_jpeg = self._make_placeholder_jpeg(f"Connecting: {self.name}...")
        self.tracker = PlateTrackManager(max_dist=180, exit_timeout=0.8)
        self.reader = LatestFrameReader(self.rtsp_url)

        # Rolling ring buffer storing LIVE ANNOTATED frames (with bounding boxes, plate text, ROI & HUD)
        self.annotated_buffer = deque(maxlen=220)
        self.buffer_lock = threading.Lock()
        self.buffer_seconds = 6.5

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _make_placeholder_jpeg(self, msg):
        blank = np.full((480, 854, 3), (20, 24, 32), dtype=np.uint8)
        cv2.putText(blank, msg, (60, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 220, 180), 2)
        _, buf = cv2.imencode(".jpg", blank)
        return buf.tobytes()

    def _compile_polygons(self, w, h):
        compiled = []
        for idx, roi in enumerate(self.rois or []):
            pts = roi.get("points", [])
            if len(pts) >= 3:
                arr = np.array([[int(p[0] * w), int(p[1] * h)] for p in pts], dtype=np.int32)
                color = ROI_PALETTE[idx % len(ROI_PALETTE)]
                compiled.append((roi.get("name", f"Zone {idx + 1}"), arr, color))
        return compiled

    def _push_annotated_frame(self, ts, annotated_view):
        with self.buffer_lock:
            self.annotated_buffer.append((ts, annotated_view.copy()))
            while self.annotated_buffer and (ts - self.annotated_buffer[0][0]) > self.buffer_seconds:
                self.annotated_buffer.popleft()

    def _get_annotated_clip_window(self, start_ts, end_ts):
        with self.buffer_lock:
            return [(ts, f.copy()) for ts, f in self.annotated_buffer if start_ts <= ts <= end_ts]

    def _save_clip_async(self, start_ts, end_ts, video_path):
        """Waits briefly for post-event annotated frames, then encodes the live-overlay MP4 clip."""
        wait_needed = max(0.0, end_ts - time.time())
        if wait_needed > 0:
            time.sleep(wait_needed)
        frames = self._get_annotated_clip_window(start_ts, end_ts)
        if frames:
            write_mp4_clip(frames, video_path)

    def _loop(self):
        while self.running:
            frame = self.reader.read()
            if frame is None:
                time.sleep(0.03)
                continue

            start_t = time.time()
            clean_frame = frame.copy()
            h, w = frame.shape[:2]
            conf_thresh = float(self.manager.cfg.get("confidence_threshold", 0.80))
            polygons = self._compile_polygons(w, h)

            detections = []  # (x1, y1, x2, y2, ocr_text, avg_conf, zone_name, poly_pts)

            if polygons:
                overlay = frame.copy()
                for zone_name, poly_pts, color in polygons:
                    mask = np.zeros((h, w), dtype=np.uint8)
                    cv2.fillPoly(mask, [poly_pts], 255)
                    masked = cv2.bitwise_and(clean_frame, clean_frame, mask=mask)

                    rx, ry, rw, rh = cv2.boundingRect(poly_pts)
                    pad = 16
                    rx1, ry1 = max(0, rx - pad), max(0, ry - pad)
                    rx2, ry2 = min(w, rx + rw + pad), min(h, ry + rh + pad)
                    roi_crop = masked[ry1:ry2, rx1:rx2]

                    for box_xyxy, txt, conf in self.manager.run_inference_roi(roi_crop, offset=(rx1, ry1)):
                        detections.append((*box_xyxy, txt, conf, zone_name, poly_pts))

                    cv2.fillPoly(overlay, [poly_pts], color)
                    cv2.polylines(frame, [poly_pts], isClosed=True, color=color, thickness=2)
                    top_pt = poly_pts[np.argmin(poly_pts[:, 1])]
                    cv2.putText(
                        frame,
                        zone_name,
                        (max(10, int(top_pt[0])), max(24, int(top_pt[1]) - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.65,
                        color,
                        2,
                    )
                cv2.addWeighted(overlay, 0.14, frame, 0.86, 0, frame)
            else:
                for box_xyxy, txt, conf in self.manager.run_inference_full(clean_frame):
                    detections.append((*box_xyxy, txt, conf, "Full Frame", None))

            for x1, y1, x2, y2, raw_text, avg_conf, zone_name, poly_pts in detections:
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)

                if poly_pts is not None:
                    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                    if cv2.pointPolygonTest(poly_pts, (cx, cy), False) < 0:
                        continue

                # Yellow candidate box (shows both car/bus and bike/scooty plates spotted)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 255), 2)

                if raw_text:
                    plate_text = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
                    if avg_conf >= conf_thresh and len(plate_text) >= 4:
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        label = f"{plate_text} ({avg_conf:.0%})"
                        lbl_y1 = min(h - 28, y2 + 4)
                        lbl_y2 = min(h, y2 + 32)
                        cv2.rectangle(frame, (x1, lbl_y1), (x1 + len(label) * 14, lbl_y2), (0, 255, 0), -1)
                        cv2.putText(frame, label, (x1 + 4, lbl_y2 - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 0, 0), 2)

                        plate_crop, vehicle_crop = extract_dual_captures(clean_frame, (x1, y1, x2, y2), plate_text, avg_conf)
                        self.tracker.update((x1, y1, x2, y2), plate_text, avg_conf, plate_crop, vehicle_crop, zone_name=zone_name)

            fps = 1.0 / max(time.time() - start_t, 1e-5)
            roi_tag = f"{len(polygons)} ROI" if polygons else "FULL"
            cv2.putText(
                frame,
                f"{self.name} | {fps:.1f} FPS | {roi_tag} | Min: {int(conf_thresh * 100)}%",
                (18, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.76,
                (0, 255, 0),
                2,
            )

            # Resize once and use for both live MJPEG stream AND the real-time annotated video clip buffer
            out_view = cv2.resize(frame, (960, 540))
            now_ts = time.time()
            self._push_annotated_frame(now_ts, out_view)

            _, jpeg = cv2.imencode(".jpg", out_view, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
            self.latest_jpeg = jpeg.tobytes()

            for finalized in self.tracker.flush_completed():
                video_path = self.manager.record_detection(self.cam_id, self.name, finalized)
                clip_start = finalized["first_seen"] - 2.0
                clip_end = finalized["last_seen"] + 1.2
                threading.Thread(
                    target=self._save_clip_async,
                    args=(clip_start, clip_end, video_path),
                    daemon=True,
                ).start()

    def stop(self):
        self.running = False
        self.reader.stop()
        self.thread.join(timeout=3.0)


class MultiCameraANPRManager:
    """Manages shared RTX 3060 GPU models tuned for cars, buses, bikes, and scooters."""
    def __init__(self):
        self.cfg = load_config()
        self.state_lock = threading.Lock()
        self.gpu_lock = threading.Lock()
        self.workers = {}
        self.recent_plates = deque(maxlen=50)

        print("Loading YOLOv9 + OCR models on RTX 3060 (Car/Bus + Bike/Scooty tuned)...")
        # Lower detector_conf_thresh=0.06 so smaller / square 2-line bike & scooty plates are not discarded
        self.alpr = ALPR(
            detector_model="yolo-v9-t-640-license-plate-end2end",
            detector_conf_thresh=0.06,
            ocr_model="cct-s-v2-global-model",
            detector_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
            ocr_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.sync_workers()

    @staticmethod
    def _parse_predictions(preds, ox, oy, scale=1.0):
        out = []
        for res in preds:
            box = res.detection.bounding_box
            x1 = int(box.x1 / scale) + ox
            y1 = int(box.y1 / scale) + oy
            x2 = int(box.x2 / scale) + ox
            y2 = int(box.y2 / scale) + oy
            txt = res.ocr.text if (res.ocr and res.ocr.text) else ""
            if res.ocr and res.ocr.confidence is not None:
                c = res.ocr.confidence
                conf = (sum(c) / len(c)) if isinstance(c, list) and c else float(c or 0.0)
            else:
                conf = 0.0
            out.append(((x1, y1, x2, y2), txt, conf))
        return out

    def run_inference_roi(self, roi_crop, offset=(0, 0)):
        """Runs standard pass + 2x upscaled pass on small ROI crops to catch bike/scooty plates."""
        if roi_crop is None or roi_crop.size == 0:
            return []
        rh, rw = roi_crop.shape[:2]
        ox, oy = offset
        with self.gpu_lock:
            results = self._parse_predictions(self.alpr.predict(roi_crop), ox, oy, scale=1.0)
            # If no plate found or ROI is small (typical for bikes/scooties), run a 2x upscaled pass
            if not results and rw < 700 and rh < 500:
                up_roi = cv2.resize(roi_crop, (rw * 2, rh * 2), interpolation=cv2.INTER_CUBIC)
                results = self._parse_predictions(self.alpr.predict(up_roi), ox, oy, scale=2.0)
        return results

    def run_inference_full(self, frame):
        """Runs full-frame pass (cars/buses) + 2x zoomed lower/center pass (bikes/scooties)."""
        if frame is None or frame.size == 0:
            return []
        h, w = frame.shape[:2]
        with self.gpu_lock:
            results = self._parse_predictions(self.alpr.predict(frame), 0, 0, scale=1.0)
            if not results and w > 160 and h > 160:
                # Zoom into the lower-center road zone where bikes & scooters pass closest to the camera
                x_off, y_off = w // 5, h // 4
                zoom_crop = frame[y_off : h - (h // 12), x_off : w - x_off]
                zh, zw = zoom_crop.shape[:2]
                up_crop = cv2.resize(zoom_crop, (int(zw * 1.5), int(zh * 1.5)), interpolation=cv2.INTER_CUBIC)
                results = self._parse_predictions(self.alpr.predict(up_crop), x_off, y_off, scale=1.5)
        return results

    def record_detection(self, cam_id, cam_name, finalized):
        safe_cam = re.sub(r"[^A-Za-z0-9_-]", "", cam_name) or cam_id
        ts_prefix = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        plate_file = f"{ts_prefix}_{safe_cam}_{finalized['text']}_plate.jpg"
        vehicle_file = f"{ts_prefix}_{safe_cam}_{finalized['text']}_vehicle.jpg"
        video_file = f"{ts_prefix}_{safe_cam}_{finalized['text']}_clip.mp4"

        cv2.imwrite(os.path.join(SAVE_DIR, plate_file), finalized["plate_crop"], [int(cv2.IMWRITE_JPEG_QUALITY), 96])
        cv2.imwrite(os.path.join(SAVE_DIR, vehicle_file), finalized["vehicle_crop"], [int(cv2.IMWRITE_JPEG_QUALITY), 95])

        with self.state_lock:
            self.recent_plates.appendleft({
                "text": finalized["text"],
                "conf": round(finalized["conf"] * 100, 1),
                "time": finalized["time"],
                "camera_id": cam_id,
                "camera": cam_name,
                "zone": finalized.get("zone", "Full Frame"),
                "plate_url": f"/captures/{plate_file}",
                "vehicle_url": f"/captures/{vehicle_file}",
                "video_url": f"/captures/{video_file}",
            })
        print(f"[{finalized['time']}] [{cam_name} | {finalized.get('zone')}] -> {finalized['text']} ({finalized['conf']:.0%})")
        return os.path.join(SAVE_DIR, video_file)

    def sync_workers(self):
        desired = {
            c["id"]: c for c in self.cfg.get("cameras", []) if c.get("enabled", True) and c.get("rtsp_url")
        }

        for cam_id in list(self.workers.keys()):
            worker = self.workers[cam_id]
            if cam_id not in desired or desired[cam_id]["rtsp_url"] != worker.rtsp_url:
                print(f"Stopping camera worker: {worker.name} ({cam_id})")
                worker.stop()
                del self.workers[cam_id]
            else:
                worker.name = desired[cam_id]["name"]
                worker.rois = desired[cam_id].get("rois", [])

        for cam_id, cam_cfg in desired.items():
            if cam_id not in self.workers:
                print(f"Starting camera worker: {cam_cfg['name']} ({cam_cfg['rtsp_url']})")
                self.workers[cam_id] = CameraWorker(cam_cfg, self)


app = FastAPI(title="RTX 3060 Multi-Camera ANPR (Car/Bus + Bike/Scooty) + Live Video Clips")
manager = MultiCameraANPRManager()


class CameraPayload(BaseModel):
    name: str
    rtsp_url: str
    enabled: bool = True


class ROIZonePayload(BaseModel):
    name: str = "Zone"
    points: list[list[float]]


class SettingsPayload(BaseModel):
    confidence_threshold: float


def _offline_jpeg(msg="Camera Disabled"):
    blank = np.full((480, 854, 3), (18, 20, 26), dtype=np.uint8)
    cv2.putText(blank, msg, (260, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (140, 150, 165), 2)
    _, buf = cv2.imencode(".jpg", blank)
    return buf.tobytes()


@app.get("/video_feed/{cam_id}")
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


@app.get("/captures/{filename}")
def get_capture(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(SAVE_DIR, safe_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File not ready or not found")
    media_type = "video/mp4" if safe_name.endswith(".mp4") else "image/jpeg"
    return FileResponse(path, media_type=media_type)


@app.get("/api/state")
def get_state():
    with manager.state_lock:
        return {
            "config": manager.cfg,
            "detections": list(manager.recent_plates),
            "active_workers": list(manager.workers.keys()),
        }


@app.post("/api/settings")
def update_settings(payload: SettingsPayload):
    val = max(0.10, min(0.99, payload.confidence_threshold))
    manager.cfg["confidence_threshold"] = round(val, 2)
    save_config(manager.cfg)
    return {"status": "ok", "confidence_threshold": manager.cfg["confidence_threshold"]}


@app.post("/api/cameras")
def add_camera(payload: CameraPayload):
    idx = len(manager.cfg["cameras"]) + 1
    new_cam = {
        "id": f"cam-{uuid.uuid4().hex[:6]}",
        "name": payload.name.strip() or f"Camera {idx}",
        "rtsp_url": payload.rtsp_url.strip(),
        "enabled": True,
        "rois": [],
    }
    manager.cfg["cameras"].append(new_cam)
    save_config(manager.cfg)
    manager.sync_workers()
    return {"status": "ok", "camera": new_cam}


@app.put("/api/cameras/{cam_id}")
def edit_camera(cam_id: str, payload: CameraPayload):
    for cam in manager.cfg["cameras"]:
        if cam["id"] == cam_id:
            cam["name"] = payload.name.strip() or cam["name"]
            cam["rtsp_url"] = payload.rtsp_url.strip()
            cam["enabled"] = payload.enabled
            save_config(manager.cfg)
            manager.sync_workers()
            return {"status": "ok", "camera": cam}
    raise HTTPException(status_code=404, detail="Camera not found")


@app.post("/api/cameras/{cam_id}/rois")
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


@app.delete("/api/cameras/{cam_id}/rois/{roi_id}")
def delete_camera_roi(cam_id: str, roi_id: str):
    for cam in manager.cfg["cameras"]:
        if cam["id"] == cam_id:
            cam["rois"] = [r for r in cam.get("rois", []) if r["id"] != roi_id]
            save_config(manager.cfg)
            manager.sync_workers()
            return {"status": "ok"}
    raise HTTPException(status_code=404, detail="Camera not found")


@app.delete("/api/cameras/{cam_id}/rois")
def clear_camera_rois(cam_id: str):
    for cam in manager.cfg["cameras"]:
        if cam["id"] == cam_id:
            cam["rois"] = []
            save_config(manager.cfg)
            manager.sync_workers()
            return {"status": "ok"}
    raise HTTPException(status_code=404, detail="Camera not found")


@app.post("/api/cameras/{cam_id}/toggle")
def toggle_camera(cam_id: str):
    for cam in manager.cfg["cameras"]:
        if cam["id"] == cam_id:
            cam["enabled"] = not cam.get("enabled", True)
            save_config(manager.cfg)
            manager.sync_workers()
            return {"status": "ok", "enabled": cam["enabled"]}
    raise HTTPException(status_code=404, detail="Camera not found")


@app.delete("/api/cameras/{cam_id}")
def delete_camera(cam_id: str):
    manager.cfg["cameras"] = [c for c in manager.cfg["cameras"] if c["id"] != cam_id]
    save_config(manager.cfg)
    manager.sync_workers()
    return {"status": "ok"}


@app.post("/api/detections/clear")
def clear_detections():
    with manager.state_lock:
        manager.recent_plates.clear()
    return {"status": "ok"}


HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>RTX 3060 Multi-Camera ANPR + Zoom Viewer + Live Detection Video</title>
  <style>
    * { box-sizing: border-box; font-family: 'Segoe UI', Roboto, sans-serif; }
    body { margin: 0; background: #0f1117; color: #e5e7eb; }
    header { background: #161b22; padding: 12px 22px; border-bottom: 1px solid #30363d; display: flex; justify-content: space-between; align-items: center; }
    header h1 { margin: 0; font-size: 18px; color: #00e599; }
    .layout { display: grid; grid-template-columns: 1fr 460px; gap: 16px; padding: 16px; height: calc(100vh - 54px); }
    .left-col { display: flex; flex-direction: column; gap: 14px; overflow-y: auto; padding-right: 4px; }

    .video-grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(430px, 1fr)); }
    .video-grid.single-focus { grid-template-columns: 1fr; }
    .cam-tile { background: #000; border: 1px solid #30363d; border-radius: 10px; overflow: hidden; display: flex; flex-direction: column; }
    .cam-tile-header { background: #161b22; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #30363d; gap: 8px; flex-wrap: wrap; }
    .cam-tile-title { font-weight: 600; font-size: 13px; color: #00e599; }
    .video-stage { position: relative; width: 100%; aspect-ratio: 16 / 9; background: #05070a; }
    .video-stage img { width: 100%; height: 100%; object-fit: fill; display: block; }
    .roi-canvas { position: absolute; inset: 0; width: 100%; height: 100%; cursor: crosshair; display: none; }
    .roi-canvas.drawing { display: block; }
    .roi-hint { position: absolute; bottom: 10px; left: 10px; background: rgba(13, 17, 23, 0.88); color: #ffd700; padding: 6px 10px; border-radius: 6px; font-size: 12px; border: 1px solid #ffd70066; pointer-events: none; display: none; }

    .roi-chips { background: #11151c; padding: 6px 12px; border-top: 1px solid #252b34; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; min-height: 32px; }
    .roi-chip { display: inline-flex; align-items: center; gap: 6px; background: #1f2937; border: 1px solid #374151; color: #ffd700; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
    .roi-chip span.x { cursor: pointer; color: #f87171; font-weight: 700; padding-left: 2px; }

    .panel { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 14px 16px; }
    .panel h2 { margin: 0 0 10px 0; font-size: 15px; color: #58a6ff; display: flex; justify-content: space-between; align-items: center; }
    .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
    input[type="text"] { background: #0d1117; border: 1px solid #30363d; color: #fff; padding: 6px 10px; border-radius: 6px; font-size: 12px; }
    input[type="range"] { width: 220px; accent-color: #00e599; }
    button { background: #238636; color: #fff; border: none; padding: 7px 12px; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; }
    button:hover { opacity: 0.9; }
    button.sec { background: #30363d; }
    button.roi { background: #1f6feb; }
    button.warn { background: #9e6a03; }
    button.danger { background: #da3633; }

    .cam-item { display: flex; justify-content: space-between; align-items: center; background: #0d1117; padding: 9px 12px; border-radius: 6px; border: 1px solid #30363d; margin-bottom: 8px; gap: 10px; }
    .cam-item.enabled { border-left: 4px solid #00e599; }
    .cam-item.disabled { border-left: 4px solid #6e7681; opacity: 0.7; }
    .cam-meta { overflow: hidden; }
    .cam-name { font-weight: 600; font-size: 13px; }
    .cam-url { font-size: 12px; color: #8b949e; word-break: break-all; }

    .right-col { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; overflow: hidden; }
    .feed-list { overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }
    .plate-card { display: flex; flex-direction: column; gap: 8px; background: #0d1117; border: 1px solid #30363d; border-radius: 8px; padding: 10px; }
    .dual-thumbs { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    .thumb-wrap { position: relative; cursor: zoom-in; border-radius: 6px; overflow: hidden; border: 1px solid #30363d; background: #000; }
    .thumb-wrap:hover { border-color: #00e599; }
    .thumb-wrap img { width: 100%; height: 102px; object-fit: cover; display: block; background: #05070a; }
    .thumb-tag { position: absolute; bottom: 4px; left: 4px; background: rgba(0, 0, 0, 0.78); color: #e5e7eb; font-size: 10px; padding: 1px 6px; border-radius: 4px; }
    .card-footer { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .plate-num { font-size: 20px; font-weight: 700; color: #00e599; letter-spacing: 1px; }
    .plate-sub { font-size: 11px; color: #8b949e; }
    .cam-badge { display: inline-block; background: #1f6feb33; color: #58a6ff; border: 1px solid #1f6feb66; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 600; }
    .zone-badge { display: inline-block; background: #ffd70022; color: #ffd700; border: 1px solid #ffd70055; padding: 1px 6px; border-radius: 4px; font-size: 11px; font-weight: 600; }

    /* Interactive Zoom & Video Lightbox Modal */
    .modal-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.88); display: none; align-items: center; justify-content: center; z-index: 9999; padding: 18px; }
    .modal-backdrop.open { display: flex; }
    .modal-box { background: #161b22; border: 1px solid #30363d; border-radius: 12px; max-width: 1320px; width: 100%; max-height: 94vh; padding: 16px; display: flex; flex-direction: column; gap: 12px; overflow-y: auto; }
    .modal-header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #30363d; padding-bottom: 10px; flex-wrap: wrap; gap: 10px; }
    .zoom-toolbar { display: flex; align-items: center; gap: 6px; background: #0d1117; padding: 5px 10px; border-radius: 8px; border: 1px solid #30363d; }
    .modal-grid { display: grid; grid-template-columns: 1fr 1fr 1.15fr; gap: 14px; align-items: stretch; }
    @media (max-width: 1050px) { .modal-grid { grid-template-columns: 1fr; } }
    .modal-pane { background: #05070a; border: 1px solid #30363d; border-radius: 8px; padding: 10px; display: flex; flex-direction: column; justify-content: space-between; }
    .zoom-viewport { position: relative; width: 100%; height: 44vh; overflow: hidden; display: flex; align-items: center; justify-content: center; cursor: grab; background: #020408; border-radius: 6px; }
    .zoom-viewport:active { cursor: grabbing; }
    .zoom-viewport img { max-width: 100%; max-height: 100%; object-fit: contain; transform-origin: center center; transition: transform 0.06s ease-out; user-select: none; -webkit-user-drag: none; }
    .modal-video-wrap { width: 100%; height: 44vh; display: flex; align-items: center; justify-content: center; background: #020408; border-radius: 6px; overflow: hidden; }
    .modal-video-wrap video { width: 100%; height: 100%; object-fit: contain; }
    .modal-pane-label { font-size: 12px; color: #8b949e; margin-top: 8px; font-weight: 600; display: flex; justify-content: space-between; align-items: center; }
  </style>
</head>
<body>
  <header>
    <h1>RTX 3060 Multi-Camera ANPR + Zoom Viewer + Live Detection Video</h1>
    <div style="display:flex; gap:10px; align-items:center;">
      <span id="camCountBadge" style="font-size:13px; color:#8b949e;">0 Live Streams</span>
      <button class="sec" id="showAllBtn" style="display:none;" onclick="setFocusCam(null)">Show All Cameras Grid</button>
    </div>
  </header>

  <div class="layout">
    <div class="left-col">
      <div id="videoGrid" class="video-grid"></div>

      <div class="panel">
        <h2>Global ANPR Confidence Threshold</h2>
        <div class="row" style="margin-bottom:0;">
          <label for="confSlider">Minimum OCR Confidence:</label>
          <input type="range" id="confSlider" min="30" max="98" value="80" oninput="document.getElementById('confVal').innerText = this.value + '%'" />
          <strong id="confVal" style="color:#00e599; min-width:44px;">80%</strong>
          <button onclick="saveConfidence()">Apply Confidence</button>
        </div>
      </div>

      <div class="panel">
        <h2>Manage RTSP Cameras (Multi-Stream)</h2>
        <div class="row">
          <input type="hidden" id="editCamId" value="" />
          <input type="text" id="camName" placeholder="Camera Name (e.g. Gate 1)" style="width:180px;" />
          <input type="text" id="camUrl" placeholder="rtsp://user:pass@ip:554/stream" style="flex:1; min-width:260px;" />
          <button id="saveCamBtn" onclick="saveCamera()">+ Add Camera</button>
          <button class="sec" id="cancelEditBtn" style="display:none;" onclick="resetCamForm()">Cancel</button>
        </div>
        <div id="cameraList"></div>
      </div>
    </div>

    <div class="right-col">
      <h2 style="margin:0 0 12px 0; font-size:16px; color:#00e599; display:flex; justify-content:space-between; align-items:center;">
        <span>Detected Vehicles & Plates (Click to Zoom / Watch Clip)</span>
        <button class="sec" style="padding:4px 10px; font-size:12px;" onclick="clearPlates()">Clear</button>
      </h2>
      <div class="feed-list" id="plateFeed"></div>
    </div>
  </div>

  <!-- Interactive Zoom + Video Lightbox Modal -->
  <div id="inspectModal" class="modal-backdrop" onclick="if(event.target === this) closeInspectModal()">
    <div class="modal-box">
      <div class="modal-header">
        <div>
          <span id="modalPlateText" style="font-size:24px; font-weight:800; color:#00e599; letter-spacing:1.5px;"></span>
          <span id="modalMeta" style="font-size:13px; color:#8b949e; margin-left:12px;"></span>
        </div>

        <div class="zoom-toolbar">
          <span style="font-size:12px; color:#8b949e;">Image Zoom (Scroll / Drag):</span>
          <button class="sec" style="padding:4px 10px;" onclick="stepZoom(-0.4)">−</button>
          <strong id="zoomLevelLabel" style="color:#00e599; min-width:48px; text-align:center; font-size:13px;">100%</strong>
          <button class="sec" style="padding:4px 10px;" onclick="stepZoom(0.4)">+</button>
          <button class="roi" style="padding:4px 10px;" onclick="resetZoom()">Reset</button>
        </div>

        <button class="sec" onclick="closeInspectModal()">Close (Esc)</button>
      </div>

      <div class="modal-grid">
        <div class="modal-pane">
          <div class="zoom-viewport" id="vpVehicle">
            <img id="modalVehicleImg" src="" alt="Vehicle View" />
          </div>
          <div class="modal-pane-label">
            <span>1. Vehicle Capture</span>
            <span style="font-size:11px; color:#58a6ff;">Wheel to zoom • Drag to pan</span>
          </div>
        </div>

        <div class="modal-pane">
          <div class="zoom-viewport" id="vpPlate">
            <img id="modalPlateImg" src="" alt="Number Plate Close-Up" />
          </div>
          <div class="modal-pane-label">
            <span>2. Number Plate Close-Up</span>
            <span style="font-size:11px; color:#58a6ff;">Wheel to zoom • Drag to pan</span>
          </div>
        </div>

        <div class="modal-pane">
          <div class="modal-video-wrap">
            <video id="modalVideoPlayer" controls autoplay loop muted playsinline></video>
          </div>
          <div class="modal-pane-label">
            <span>3. Live Detection Video Clip</span>
            <a id="modalVideoDownload" href="#" download style="color:#00e599; text-decoration:none; font-size:11px;">⬇ Download MP4</a>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    let currentCameras = [];
    let currentDetections = [];
    let sliderDirty = false;
    let lastGridSignature = "";
    let lastFeedSignature = "";
    let focusedCamId = null;

    let editingRoiCamId = null;
    let draftRoiPoints = [];

    const zoomStates = {
      vpVehicle: { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 },
      vpPlate:   { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 }
    };

    function applyZoomTransform(vpId) {
      const st = zoomStates[vpId];
      const vp = document.getElementById(vpId);
      if (!vp) return;
      const img = vp.querySelector('img');
      if (img) {
        img.style.transform = `translate(${st.x}px, ${st.y}px) scale(${st.scale})`;
      }
      const maxScale = Math.max(zoomStates.vpVehicle.scale, zoomStates.vpPlate.scale);
      document.getElementById('zoomLevelLabel').innerText = `${Math.round(maxScale * 100)}%`;
    }

    function stepZoom(delta) {
      ['vpVehicle', 'vpPlate'].forEach(vpId => {
        const st = zoomStates[vpId];
        st.scale = Math.max(1.0, Math.min(6.0, +(st.scale + delta).toFixed(2)));
        if (st.scale === 1.0) { st.x = 0; st.y = 0; }
        applyZoomTransform(vpId);
      });
    }

    function resetZoom() {
      ['vpVehicle', 'vpPlate'].forEach(vpId => {
        zoomStates[vpId] = { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 };
        applyZoomTransform(vpId);
      });
    }

    function initZoomViewport(vpId) {
      const vp = document.getElementById(vpId);
      vp.addEventListener('wheel', (e) => {
        e.preventDefault();
        const st = zoomStates[vpId];
        const delta = e.deltaY < 0 ? 0.35 : -0.35;
        st.scale = Math.max(1.0, Math.min(6.0, +(st.scale + delta).toFixed(2)));
        if (st.scale === 1.0) { st.x = 0; st.y = 0; }
        applyZoomTransform(vpId);
      }, { passive: false });

      vp.addEventListener('mousedown', (e) => {
        const st = zoomStates[vpId];
        if (st.scale <= 1.0) return;
        st.dragging = true;
        st.startX = e.clientX - st.x;
        st.startY = e.clientY - st.y;
      });

      window.addEventListener('mousemove', (e) => {
        const st = zoomStates[vpId];
        if (!st.dragging) return;
        st.x = e.clientX - st.startX;
        st.y = e.clientY - st.startY;
        applyZoomTransform(vpId);
      });

      window.addEventListener('mouseup', () => {
        zoomStates[vpId].dragging = false;
      });
    }

    initZoomViewport('vpVehicle');
    initZoomViewport('vpPlate');

    document.getElementById('confSlider').addEventListener('mousedown', () => sliderDirty = true);
    document.getElementById('confSlider').addEventListener('mouseup', () => sliderDirty = false);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeInspectModal(); });

    function openInspectModal(idx) {
      const item = currentDetections[idx];
      if (!item) return;
      resetZoom();
      document.getElementById('modalPlateText').innerText = item.text;
      document.getElementById('modalMeta').innerText = `${item.camera} • ${item.zone} • Conf: ${item.conf}% • ${item.time}`;
      document.getElementById('modalVehicleImg').src = item.vehicle_url;
      document.getElementById('modalPlateImg').src = item.plate_url;

      const vid = document.getElementById('modalVideoPlayer');
      const dl = document.getElementById('modalVideoDownload');
      if (item.video_url) {
        vid.src = item.video_url;
        dl.href = item.video_url;
        vid.load();
      }
      document.getElementById('inspectModal').classList.add('open');
    }

    function closeInspectModal() {
      const vid = document.getElementById('modalVideoPlayer');
      vid.pause();
      vid.removeAttribute('src');
      document.getElementById('inspectModal').classList.remove('open');
    }

    function setFocusCam(camId) {
      focusedCamId = camId;
      document.getElementById('showAllBtn').style.display = camId ? 'inline-block' : 'none';
      lastGridSignature = "";
      refreshState();
    }

    function startAddRoi(camId) {
      editingRoiCamId = camId;
      draftRoiPoints = [];
      lastGridSignature = "";
      refreshState();
    }

    function cancelRoiEdit() {
      editingRoiCamId = null;
      draftRoiPoints = [];
      lastGridSignature = "";
      refreshState();
    }

    function undoRoiPoint() {
      draftRoiPoints.pop();
      redrawActiveCanvas();
    }

    async function saveNewRoi(camId) {
      if (draftRoiPoints.length < 3) {
        return alert("Click at least 3 points on the video to create a polygon.");
      }
      const nameInput = document.getElementById(`roiName-${camId}`);
      const zoneName = nameInput ? nameInput.value.trim() : "";

      await fetch(`/api/cameras/${camId}/rois`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: zoneName, points: draftRoiPoints })
      });
      editingRoiCamId = null;
      draftRoiPoints = [];
      lastGridSignature = "";
      refreshState();
    }

    async function deleteSingleRoi(camId, roiId) {
      await fetch(`/api/cameras/${camId}/rois/${roiId}`, { method: 'DELETE' });
      lastGridSignature = "";
      refreshState();
    }

    async function clearAllRois(camId) {
      await fetch(`/api/cameras/${camId}/rois`, { method: 'DELETE' });
      if (editingRoiCamId === camId) {
        editingRoiCamId = null;
        draftRoiPoints = [];
      }
      lastGridSignature = "";
      refreshState();
    }

    function onCanvasClick(event, camId) {
      if (editingRoiCamId !== camId) return;
      const canvas = event.target;
      const rect = canvas.getBoundingClientRect();
      const nx = (event.clientX - rect.left) / rect.width;
      const ny = (event.clientY - rect.top) / rect.height;
      draftRoiPoints.push([Math.max(0, Math.min(1, nx)), Math.max(0, Math.min(1, ny))]);
      redrawActiveCanvas();
    }

    function redrawActiveCanvas() {
      if (!editingRoiCamId) return;
      const canvas = document.getElementById(`canvas-${editingRoiCamId}`);
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width || 640;
      canvas.height = rect.height || 360;
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      if (!draftRoiPoints.length) return;

      ctx.beginPath();
      draftRoiPoints.forEach((pt, idx) => {
        const px = pt[0] * canvas.width;
        const py = pt[1] * canvas.height;
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      if (draftRoiPoints.length >= 3) {
        ctx.closePath();
        ctx.fillStyle = "rgba(0, 229, 153, 0.25)";
        ctx.fill();
      }
      ctx.strokeStyle = "#ffd700";
      ctx.lineWidth = 2.5;
      ctx.stroke();

      draftRoiPoints.forEach((pt, idx) => {
        const px = pt[0] * canvas.width;
        const py = pt[1] * canvas.height;
        ctx.beginPath();
        ctx.arc(px, py, 5, 0, Math.PI * 2);
        ctx.fillStyle = idx === 0 ? "#00e599" : "#ffd700";
        ctx.fill();
        ctx.strokeStyle = "#000";
        ctx.lineWidth = 1.5;
        ctx.stroke();
      });
    }

    async function saveConfidence() {
      const pct = parseInt(document.getElementById('confSlider').value, 10);
      await fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confidence_threshold: pct / 100.0 })
      });
      refreshState();
    }

    async function saveCamera() {
      const id = document.getElementById('editCamId').value;
      const name = document.getElementById('camName').value;
      const rtsp_url = document.getElementById('camUrl').value;
      if (!rtsp_url.trim()) return alert("Please enter an RTSP URL");

      if (id) {
        const existing = currentCameras.find(c => c.id === id);
        await fetch(`/api/cameras/${id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, rtsp_url, enabled: existing ? existing.enabled : true })
        });
      } else {
        await fetch('/api/cameras', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, rtsp_url, enabled: true })
        });
      }
      resetCamForm();
      refreshState();
    }

    function startEditCamera(id) {
      const cam = currentCameras.find(c => c.id === id);
      if (!cam) return;
      document.getElementById('editCamId').value = cam.id;
      document.getElementById('camName').value = cam.name;
      document.getElementById('camUrl').value = cam.rtsp_url;
      document.getElementById('saveCamBtn').innerText = "Update Camera";
      document.getElementById('cancelEditBtn').style.display = "inline-block";
    }

    function resetCamForm() {
      document.getElementById('editCamId').value = "";
      document.getElementById('camName').value = "";
      document.getElementById('camUrl').value = "";
      document.getElementById('saveCamBtn').innerText = "+ Add Camera";
      document.getElementById('cancelEditBtn').style.display = "none";
    }

    async function toggleCamera(id) {
      await fetch(`/api/cameras/${id}/toggle`, { method: 'POST' });
      if (focusedCamId === id) focusedCamId = null;
      refreshState();
    }

    async function deleteCamera(id) {
      await fetch(`/api/cameras/${id}`, { method: 'DELETE' });
      if (focusedCamId === id) focusedCamId = null;
      refreshState();
    }

    async function clearPlates() {
      await fetch('/api/detections/clear', { method: 'POST' });
      lastFeedSignature = "";
      refreshState();
    }

    function renderVideoGrid(cameras) {
      const enabledCams = cameras.filter(c => c.enabled !== false);
      const visibleCams = focusedCamId
        ? enabledCams.filter(c => c.id === focusedCamId)
        : enabledCams;

      document.getElementById('camCountBadge').innerText = `${enabledCams.length} Live Stream${enabledCams.length === 1 ? '' : 's'}`;

      const sig = JSON.stringify(visibleCams.map(c => ({ id: c.id, name: c.name, url: c.rtsp_url, rois: c.rois })))
                + "|" + (focusedCamId || "") + "|" + (editingRoiCamId || "");
      if (sig === lastGridSignature) return;
      lastGridSignature = sig;

      const grid = document.getElementById('videoGrid');
      grid.className = visibleCams.length <= 1 ? 'video-grid single-focus' : 'video-grid';

      if (!visibleCams.length) {
        grid.innerHTML = `<div class="panel" style="text-align:center; color:#8b949e;">No active RTSP streams enabled. Add or enable a camera below.</div>`;
        return;
      }

      grid.innerHTML = visibleCams.map(c => {
        const isDrawing = editingRoiCamId === c.id;
        const rois = c.rois || [];
        return `
          <div class="cam-tile">
            <div class="cam-tile-header">
              <span class="cam-tile-title">${c.name}</span>
              <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
                ${isDrawing ? `
                  <input type="text" id="roiName-${c.id}" placeholder="Zone Name (e.g. Lane ${rois.length + 1})" style="width:145px; padding:3px 7px;" />
                  <button onclick="saveNewRoi('${c.id}')" style="padding:4px 8px;">Save Polygon</button>
                  <button class="sec" onclick="undoRoiPoint()" style="padding:4px 8px;">Undo</button>
                  <button class="sec" onclick="cancelRoiEdit()" style="padding:4px 8px;">Cancel</button>
                ` : `
                  <button class="roi" onclick="startAddRoi('${c.id}')" style="padding:4px 8px;">+ Add Polygon ROI</button>
                  ${rois.length ? `<button class="danger" onclick="clearAllRois('${c.id}')" style="padding:4px 8px;">Clear All ROIs</button>` : ''}
                  ${focusedCamId
                    ? `<button class="sec" style="padding:4px 8px;" onclick="setFocusCam(null)">Grid View</button>`
                    : `<button class="sec" style="padding:4px 8px;" onclick="setFocusCam('${c.id}')">Expand</button>`}
                `}
              </div>
            </div>
            <div class="video-stage">
              <img src="/video_feed/${c.id}?t=${Date.now()}" alt="${c.name}" />
              <canvas id="canvas-${c.id}" class="roi-canvas ${isDrawing ? 'drawing' : ''}" onclick="onCanvasClick(event, '${c.id}')"></canvas>
              <div class="roi-hint" style="display:${isDrawing ? 'block' : 'none'};">Click 3 or more points around your lane/track on the video, enter a zone name, and click Save Polygon.</div>
            </div>
            <div class="roi-chips">
              ${rois.length
                ? rois.map(r => `<span class="roi-chip">${r.name} <span class="x" title="Delete Zone" onclick="deleteSingleRoi('${c.id}', '${r.id}')">×</span></span>`).join('')
                : `<span style="font-size:11px; color:#6e7681;">Mode: Full Frame Detection (click "+ Add Polygon ROI" to restrict detection zone)</span>`}
            </div>
          </div>
        `;
      }).join('');

      if (editingRoiCamId) {
        setTimeout(redrawActiveCanvas, 50);
      }
    }

    async function refreshState() {
      try {
        const res = await fetch('/api/state');
        const data = await res.json();
        const cfg = data.config;
        currentCameras = cfg.cameras || [];
        currentDetections = data.detections || [];

        renderVideoGrid(currentCameras);

        if (!sliderDirty) {
          const pct = Math.round((cfg.confidence_threshold || 0.8) * 100);
          document.getElementById('confSlider').value = pct;
          document.getElementById('confVal').innerText = pct + '%';
        }

        const camContainer = document.getElementById('cameraList');
        camContainer.innerHTML = currentCameras.map(c => {
          const isEnabled = c.enabled !== false;
          const roiCount = (c.rois || []).length;
          return `
            <div class="cam-item ${isEnabled ? 'enabled' : 'disabled'}">
              <div class="cam-meta">
                <div class="cam-name">
                  ${c.name}
                  ${isEnabled ? '<span style="color:#00e599;font-size:11px;">● LIVE</span>' : '<span style="color:#8b949e;font-size:11px;">○ PAUSED</span>'}
                  ${roiCount ? `<span style="color:#ffd700;font-size:11px;"> • ${roiCount} Polygon ROI${roiCount > 1 ? 's' : ''}</span>` : ''}
                </div>
                <div class="cam-url">${c.rtsp_url}</div>
              </div>
              <div style="display:flex; gap:6px; flex-shrink:0;">
                <button class="${isEnabled ? 'warn' : ''}" onclick="toggleCamera('${c.id}')">${isEnabled ? 'Pause' : 'Start'}</button>
                <button class="sec" onclick="startEditCamera('${c.id}')">Edit</button>
                <button class="danger" onclick="deleteCamera('${c.id}')">Del</button>
              </div>
            </div>
          `;
        }).join('');

        const feedSig = JSON.stringify(currentDetections.map(d => d.plate_url));
        if (feedSig !== lastFeedSignature) {
          lastFeedSignature = feedSig;
          const feedContainer = document.getElementById('plateFeed');
          if (!currentDetections.length) {
            feedContainer.innerHTML = `<div style="color:#8b949e; font-size:13px;">Waiting for vehicles above ${Math.round((cfg.confidence_threshold || 0.8)*100)}% confidence...</div>`;
          } else {
            feedContainer.innerHTML = currentDetections.map((d, idx) => `
              <div class="plate-card">
                <div class="dual-thumbs">
                  <div class="thumb-wrap" onclick="openInspectModal(${idx})" title="Click to zoom & watch live annotated video clip">
                    <img src="${d.vehicle_url}" alt="Vehicle" />
                    <span class="thumb-tag">Vehicle</span>
                  </div>
                  <div class="thumb-wrap" onclick="openInspectModal(${idx})" title="Click to zoom & watch live annotated video clip">
                    <img src="${d.plate_url}" alt="${d.text}" />
                    <span class="thumb-tag">Plate • 🎬 Live Clip</span>
                  </div>
                </div>
                <div class="card-footer">
                  <div class="plate-num">${d.text}</div>
                  <div style="text-align:right;">
                    <div><span class="cam-badge">${d.camera}</span> <span class="zone-badge">${d.zone || 'Full'}</span></div>
                    <div class="plate-sub">Conf: <strong>${d.conf}%</strong> • ${d.time}</div>
                  </div>
                </div>
              </div>
            `).join('');
          }
        }
      } catch (e) {
        console.error(e);
      }
    }

    window.addEventListener('resize', redrawActiveCanvas);
    setInterval(refreshState, 1200);
    refreshState();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE
