import time
import threading
from datetime import datetime
import cv2
import numpy as np

from backend.core.rtsp_reader import LatestFrameReader
from backend.core.tracker import EventTrackManager
from backend.core.clip_recorder import ClipBuffer
from backend.core.roi_utils import compile_polygons, normalize_lighting
from backend.core.reverse_face_lookup import extract_names_from_title


class CameraWorker:
    """Dedicated capture, decoupled async multi-AI inference, smooth 30 FPS rendering, tracking, and clip recording."""

    def __init__(self, cam_cfg: dict, manager):
        self.cam_id = cam_cfg["id"]
        self.name = cam_cfg["name"]
        self.rtsp_url = cam_cfg["rtsp_url"]
        self.rois = cam_cfg.get("rois", [])
        self.ai_modules = cam_cfg.get("ai_modules", ["anpr"])
        self.ai_options = cam_cfg.get("ai_options", {})
        self.manager = manager

        self.running = True
        self.latest_jpeg = self._make_placeholder_jpeg(f"Connecting: {self.name}...")
        self.tracker = EventTrackManager(max_dist=180.0, exit_timeout=1.0)
        self.reader = LatestFrameReader(self.rtsp_url)
        self.clip_buffer = ClipBuffer(buffer_seconds=6.5, maxlen=220)
        self.live_counts = {"people": 0, "vehicles": 0, "cars": 0, "bikes": 0, "buses": 0, "trucks": 0, "bicycles": 0, "autos": 0, "e_rickshaws": 0, "scooties": 0}
        self.in_out_counts = {"in_people": 0, "in_vehicles": 0, "out_people": 0, "out_vehicles": 0, "net_people": 0, "net_vehicles": 0}
        self._last_recorded_counts = None
        self._last_count_record_ts = 0.0
        self._title_seeded = False

        # Async AI decoupling state so video rendering never blocks on GPU inference
        self._ai_lock = threading.Lock()
        self._ai_event = threading.Event()
        self._ai_busy = False
        self._ai_pending = None
        self._latest_boxes = []
        self._latest_boxes_ts = 0.0
        self._last_polygons = []
        self._last_w_h = (0, 0)

        # Preload AI models in background so video/RTSP displays immediately without blocking
        if self.ai_modules:
            threading.Thread(
                target=self.manager.registry.preload,
                args=(list(self.ai_modules),),
                daemon=True,
            ).start()

        self.ai_thread = threading.Thread(target=self._ai_loop, daemon=True)
        self.ai_thread.start()

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    @staticmethod
    def _make_placeholder_jpeg(msg: str) -> bytes:
        blank = np.full((480, 854, 3), (20, 24, 32), dtype=np.uint8)
        cv2.putText(blank, msg, (60, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 220, 180), 2)
        _, buf = cv2.imencode(".jpg", blank)
        return buf.tobytes()

    def _run_engines(self, crop, offset, is_roi: bool, conf_thresh: float, world_conf: float, polygons=None, skip_types=None):
        results = []
        opts = dict(self.ai_options or {})
        opts["world_confidence"] = world_conf
        opts["_cam_id"] = self.cam_id
        if polygons is not None:
            opts["_polygons"] = [(z, pts) for z, pts, _ in polygons]
            roi_roles = []
            for idx, (z, pts, _) in enumerate(polygons):
                role = (self.rois[idx].get("role", "normal") if idx < len(self.rois) else "normal")
                roi_roles.append((z, role, pts))
            opts["_roi_roles"] = roi_roles
        active_mods = list(self.ai_modules or [])
        norm_crop = normalize_lighting(crop) if any(m != "fire" for m in active_mods) else crop

        for ai_type in active_mods:
            if skip_types and ai_type in skip_types:
                continue
            if not self.manager.registry.is_loaded(ai_type):
                continue
            try:
                engine = self.manager.registry.get(ai_type)
                target_img = crop if ai_type == "fire" else norm_crop
                if is_roi:
                    items = engine.infer_roi(target_img, offset, conf_thresh, opts)
                else:
                    items = engine.infer_full(target_img, conf_thresh, opts)
                results.extend((engine, item) for item in items)
            except Exception as exc:
                print(f"[WARN] [{self.name}] AI '{ai_type}' inference error: {exc}")
        return results

    def _ai_loop(self):
        """Runs AI inference asynchronously on latest frame without stalling video playback."""
        while self.running:
            if not self._ai_event.wait(timeout=0.1):
                continue
            self._ai_event.clear()

            with self._ai_lock:
                job = self._ai_pending
                self._ai_pending = None
                if job is None:
                    continue
                self._ai_busy = True

            try:
                clean_frame, polygons, conf_thresh, world_conf, frame_ts = job
                if (
                    not self._title_seeded
                    and self.reader.source_title
                    and "fr" in (self.ai_modules or [])
                    and self.manager.registry.is_loaded("fr")
                ):
                    self._title_seeded = True
                    title_names = extract_names_from_title(self.reader.source_title)
                    if title_names:
                        self.manager.registry.get("fr").auto_seed_names(title_names)
                h, w = clean_frame.shape[:2]
                all_detections = []

                if polygons:
                    for zone_name, poly_pts, _ in polygons:
                        mask = np.zeros((h, w), dtype=np.uint8)
                        cv2.fillPoly(mask, [poly_pts], 255)
                        masked = cv2.bitwise_and(clean_frame, clean_frame, mask=mask)
                        rx, ry, rw, rh = cv2.boundingRect(poly_pts)
                        pad = 16
                        rx1, ry1 = max(0, rx - pad), max(0, ry - pad)
                        rx2, ry2 = min(w, rx + rw + pad), min(h, ry + rh + pad)
                        roi_crop = masked[ry1:ry2, rx1:rx2]
                        for engine, item in self._run_engines(roi_crop, (rx1, ry1), True, conf_thresh, world_conf, polygons, skip_types={"in_out"}):
                            all_detections.append((engine, item, zone_name, poly_pts))

                    if "in_out" in (self.ai_modules or []) and self.manager.registry.is_loaded("in_out"):
                        io_eng = self.manager.registry.get("in_out")
                        io_opts = dict(self.ai_options or {})
                        io_opts["_cam_id"] = self.cam_id
                        io_opts["_roi_roles"] = [
                            (z, self.rois[i].get("role", "normal") if i < len(self.rois) else "normal", pts)
                            for i, (z, pts, _) in enumerate(polygons)
                        ]
                        for item in io_eng.infer_full(normalize_lighting(clean_frame), conf_thresh, io_opts):
                            all_detections.append((io_eng, item, "IN/OUT", None))
                else:
                    for engine, item in self._run_engines(clean_frame, (0, 0), False, conf_thresh, world_conf, polygons):
                        all_detections.append((engine, item, "Full Frame", None))

                frame_counts = {"people": 0, "vehicles": 0, "cars": 0, "bikes": 0, "buses": 0, "trucks": 0, "bicycles": 0, "autos": 0, "e_rickshaws": 0, "scooties": 0}
                drawn_boxes = []

                for engine, item, zone_name, poly_pts in all_detections:
                    x1, y1, x2, y2 = item.bbox
                    x1, y1 = max(0, x1), max(0, y1)
                    x2, y2 = min(w, x2), min(h, y2)

                    if poly_pts is not None:
                        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                        if cv2.pointPolygonTest(poly_pts, (cx, cy), False) < 0:
                            continue

                    drawn_boxes.append((x1, y1, x2, y2, item.color, item.ai_type, item.label, item.confidence))

                    if item.ai_type == "count":
                        lbl_up = item.label.upper()
                        if lbl_up.startswith("PERSON"):
                            frame_counts["people"] += 1
                        elif lbl_up.startswith("CAR"):
                            frame_counts["cars"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("BIKE"):
                            frame_counts["bikes"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("BUS"):
                            frame_counts["buses"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("TRUCK"):
                            frame_counts["trucks"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("BICYCLE"):
                            frame_counts["bicycles"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("AUTO"):
                            frame_counts["autos"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("E-RICKSHAW"):
                            frame_counts["e_rickshaws"] += 1
                            frame_counts["vehicles"] += 1
                        elif lbl_up.startswith("SCOOTY"):
                            frame_counts["scooties"] += 1
                            frame_counts["vehicles"] += 1

                    if item.label and item.should_record:
                        detail_crop, context_crop = engine.extract_captures(clean_frame, item)
                        self.tracker.update(
                            ai_type=item.ai_type,
                            bbox=(x1, y1, x2, y2),
                            label=item.label,
                            conf=item.confidence,
                            detail_crop=detail_crop,
                            context_crop=context_crop,
                            zone_name=zone_name,
                            alert_level=item.alert_level,
                            frame_ts=frame_ts,
                        )

                with self._ai_lock:
                    self._latest_boxes = drawn_boxes
                    self._latest_boxes_ts = time.time()
                    self.live_counts = frame_counts

                if "in_out" in (self.ai_modules or []) and self.manager.registry.is_loaded("in_out"):
                    self.in_out_counts = self.manager.registry.get("in_out").get_counts(self.cam_id)

                for finalized in self.tracker.flush_completed():
                    video_path = self.manager.record_detection(self.cam_id, self.name, finalized)
                    clip_start = finalized["first_seen"] - 2.0
                    clip_end = finalized["last_seen"] + 1.2
                    self.clip_buffer.save_async(clip_start, clip_end, video_path)
            except Exception as exc:
                print(f"[WARN] [{self.name}] Async AI loop error: {exc}")
            finally:
                with self._ai_lock:
                    self._ai_busy = False

    def _loop(self):
        """Smooth 25-30 FPS rendering & clip-recording loop (never blocked by AI inference)."""
        last_seq = -1
        while self.running:
            frame, new_seq = self.reader.read_with_seq(last_seq)
            if frame is None:
                if getattr(self.reader, "last_error", ""):
                    self.latest_jpeg = self._make_placeholder_jpeg(self.reader.last_error)
                    time.sleep(0.5)
                else:
                    time.sleep(0.008)
                continue
            last_seq = new_seq

            start_t = time.time()
            h, w = frame.shape[:2]
            conf_thresh = float(self.manager.cfg.get("confidence_threshold", 0.75))
            world_conf = float(self.manager.cfg.get("world_confidence", 0.25))
            polygons = compile_polygons(self.rois, w, h)

            # Dispatch frame to async AI worker if idle
            with self._ai_lock:
                if not self._ai_busy:
                    self._ai_pending = (frame.copy(), polygons, conf_thresh, world_conf, start_t)
                    self._ai_event.set()
                boxes = list(self._latest_boxes) if (time.time() - self._latest_boxes_ts) <= 2.5 else []
                c = dict(self.live_counts)
                ioc = dict(self.in_out_counts)

            if polygons:
                overlay = frame.copy()
                for idx_r, (zone_name, poly_pts, color) in enumerate(polygons):
                    cv2.fillPoly(overlay, [poly_pts], color)
                    cv2.polylines(frame, [poly_pts], isClosed=True, color=color, thickness=2)
                    top_pt = poly_pts[np.argmin(poly_pts[:, 1])]
                    r_role = (self.rois[idx_r].get("role", "normal") if idx_r < len(self.rois) else "normal").upper()
                    disp_z = f"[{r_role}] {zone_name}" if r_role in ("IN", "OUT") else zone_name
                    cv2.putText(
                        frame,
                        disp_z,
                        (max(10, int(top_pt[0])), max(24, int(top_pt[1]) - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.65,
                        color,
                        2,
                    )
                cv2.addWeighted(overlay, 0.14, frame, 0.86, 0, frame)

            font_scale = max(0.36, min(0.62, h / 1150.0))
            font_thick = 1 if h < 720 else 2

            for x1, y1, x2, y2, color, ai_type, lbl_txt, conf_val in boxes:
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                if lbl_txt:
                    label = f"{lbl_txt} ({conf_val:.0%})" if ai_type == "fr" else f"[{ai_type.upper()}] {lbl_txt} ({conf_val:.0%})"
                    (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, font_thick)
                    box_h = th + baseline + 8
                    lbl_y1 = min(max(0, h - box_h), y2 + 2)
                    lbl_y2 = min(h, lbl_y1 + box_h)
                    lbl_x1 = max(0, min(x1, w - tw - 8))
                    lbl_x2 = min(w, lbl_x1 + tw + 8)
                    cv2.rectangle(frame, (lbl_x1, lbl_y1), (lbl_x2, lbl_y2), color, -1)
                    cv2.putText(
                        frame,
                        label,
                        (lbl_x1 + 4, lbl_y2 - baseline - 3),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        font_scale,
                        (0, 0, 0),
                        font_thick,
                        cv2.LINE_AA,
                    )

            if "in_out" in (self.ai_modules or []) and self.manager.registry.is_loaded("in_out"):
                has_io_rois = any((r.get("role") in ("in", "out")) for r in (self.rois or []))
                if not has_io_rois:
                    cv2.line(frame, (0, h // 2), (w, h // 2), (0, 215, 255), 2)
                    cv2.putText(frame, "DOWN = IN  |  UP = OUT", (14, max(20, (h // 2) - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 215, 255), 2)
                io_hud = (
                    f"IN: P:{ioc['in_people']} V:{ioc['in_vehicles']}  |  "
                    f"OUT: P:{ioc['out_people']} V:{ioc['out_vehicles']}  |  "
                    f"NET: P:{ioc['net_people']} V:{ioc['net_vehicles']}"
                )
                y_hud = 88 if "count" in (self.ai_modules or []) else 48
                cv2.rectangle(frame, (14, y_hud), (min(w - 14, 24 + len(io_hud) * 12), y_hud + 32), (16, 20, 28), -1)
                cv2.putText(frame, io_hud, (22, y_hud + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 230, 120), 2)

            if "count" in (self.ai_modules or []):
                count_hud = (
                    f"COUNT | People:{c['people']} Vehicles:{c['vehicles']} "
                    f"(Car:{c['cars']} Bike:{c['bikes']} Scooty:{c['scooties']} Auto:{c['autos']} E-Rick:{c['e_rickshaws']} Bus:{c['buses']} Truck:{c['trucks']})"
                )
                cv2.rectangle(frame, (14, 48), (min(w - 14, 24 + len(count_hud) * 11), 82), (16, 20, 28), -1)
                cv2.putText(frame, count_hud, (22, 71), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 230, 160), 2)

                total_counted = c["people"] + c["vehicles"]
                now_cnt = time.time()
                if (
                    total_counted > 0
                    and c != self._last_recorded_counts
                    and (now_cnt - self._last_count_record_ts) >= 3.5
                ):
                    self._last_recorded_counts = dict(c)
                    self._last_count_record_ts = now_cnt
                    summary_parts = []
                    if c["people"] > 0:
                        summary_parts.append(f"PEOPLE={c['people']}")
                    if c["cars"] > 0:
                        summary_parts.append(f"CAR={c['cars']}")
                    if c["bikes"] > 0:
                        summary_parts.append(f"BIKE={c['bikes']}")
                    if c["scooties"] > 0:
                        summary_parts.append(f"SCOOTY={c['scooties']}")
                    if c["autos"] > 0:
                        summary_parts.append(f"AUTO={c['autos']}")
                    if c["e_rickshaws"] > 0:
                        summary_parts.append(f"E-RICKSHAW={c['e_rickshaws']}")
                    if c["buses"] > 0:
                        summary_parts.append(f"BUS={c['buses']}")
                    if c["trucks"] > 0:
                        summary_parts.append(f"TRUCK={c['trucks']}")
                    if c["bicycles"] > 0:
                        summary_parts.append(f"BICYCLE={c['bicycles']}")
                    summary_lbl = ", ".join(summary_parts) or "COUNT=0"
                    annotated_snap = cv2.resize(frame, (960, 540))
                    cnt_event = {
                        "ai_type": "count",
                        "text": summary_lbl,
                        "conf": 1.0,
                        "detail_crop": annotated_snap,
                        "context_crop": annotated_snap,
                        "zone": f"{len(polygons)} ROI" if polygons else "Full Frame",
                        "alert_level": "info",
                        "first_seen": now_cnt,
                        "last_seen": now_cnt,
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                    cnt_video_path = self.manager.record_detection(self.cam_id, self.name, cnt_event)
                    self.clip_buffer.save_async(now_cnt - 2.5, now_cnt + 1.5, cnt_video_path)

            fps = 1.0 / max(time.time() - start_t, 1e-5)
            roi_tag = f"{len(polygons)} ROI" if polygons else "FULL"
            failed_ais = [m.upper() for m in (self.ai_modules or []) if self.manager.registry.get_error(m)]
            loading_ais = [
                m.upper() for m in (self.ai_modules or [])
                if not self.manager.registry.is_loaded(m) and not self.manager.registry.get_error(m)
            ]
            ai_tag = "+".join(m.upper() for m in (self.ai_modules or ["anpr"]))
            if loading_ais:
                ai_tag += f" (Loading {','.join(loading_ais)}...)"
            if failed_ais:
                ai_tag += f" [ERR:{','.join(failed_ais)}]"

            cv2.putText(
                frame,
                f"{self.name} | {fps:.1f} FPS | {roi_tag} | AI: {ai_tag}",
                (18, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.70,
                (0, 255, 0),
                2,
            )

            out_view = cv2.resize(frame, (960, 540))
            self.clip_buffer.push(time.time(), out_view)

            _, jpeg = cv2.imencode(".jpg", out_view, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
            self.latest_jpeg = jpeg.tobytes()

    def stop(self):
        self.running = False
        self._ai_event.set()
        self.reader.stop()
        self.ai_thread.join(timeout=2.0)
        self.thread.join(timeout=3.0)
