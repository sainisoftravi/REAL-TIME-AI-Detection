import os
import cv2
import numpy as np
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

FIRE_SMOKE_PROMPTS = {
    "fire": "FIRE",
    "flame": "FIRE",
    "bonfire": "FIRE",
    "wildfire": "FIRE",
    "smoke": "SMOKE",
}


def _detect_flame_regions(img, min_area_ratio: float = 0.008) -> list[tuple[int, int, int, int, float]]:
    """
    Detects bright fire/flame contours using HSV + RGB color-luminance rules.
    Catches large building/vehicle/wildfire flames that open-vocab YOLO-World often misses.
    """
    h, w = img.shape[:2]
    total_area = float(max(1, h * w))

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    b, g, r = cv2.split(img)

    # Flame signature: bright warm red/orange/yellow core & glow
    hsv_mask = (hsv[:, :, 0] <= 34) & (hsv[:, :, 1] >= 65) & (hsv[:, :, 2] >= 185)
    rgb_mask = (r >= 195) & (r > g) & (g >= b) & ((r.astype(np.int16) - b.astype(np.int16)) >= 55)
    mask = (hsv_mask & rgb_mask).astype(np.uint8) * 255

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.dilate(mask, kernel, iterations=1)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        ratio = area / total_area
        if ratio < min_area_ratio:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 24 or bh < 24:
            continue
        # Confidence scales with flame coverage & intensity (0.72 .. 0.96)
        conf = min(0.96, 0.72 + min(0.24, ratio * 2.5))
        boxes.append((x, y, x + bw, y + bh, conf))
    return boxes


class FireEngine(BaseAIEngine):
    """Real-time Hybrid Fire & Smoke Detection (Custom/YOLO-World + CV Flame Detector)."""

    ai_type = "fire"

    def __init__(self):
        super().__init__()
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.is_world = False

        custom_path = os.environ.get("FIRE_MODEL_PATH", os.path.join(MODELS_DIR, "fire_best.pt"))
        if os.path.exists(custom_path):
            print(f"[FIRE] Loading custom model {custom_path} on {self.device}...")
            self.model = YOLO(custom_path)
        else:
            world_name = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            world_path = os.path.join(MODELS_DIR, world_name)
            model_ref = world_path if os.path.exists(world_path) else world_name
            print(f"[FIRE] Loading YOLO-World ({model_ref}) + CV Flame Detector on {self.device}...")
            self.model = YOLOWorld(model_ref)
            self.model.set_classes(list(FIRE_SMOKE_PROMPTS.keys()))
            self.is_world = True

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        yolo_conf = float(options.get("world_confidence", conf_thresh)) if self.is_world else conf_thresh
        with self.lock:
            results = self.model.predict(
                img,
                conf=yolo_conf,
                iou=0.45,
                agnostic_nms=True,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        items = []
        has_fire_box = False

        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if not self.is_world and conf < conf_thresh:
                    continue
                cls_id = int(box.cls[0])
                raw_name = str(names.get(cls_id, cls_id))
                clean_lbl = FIRE_SMOKE_PROMPTS.get(raw_name.lower(), raw_name.upper()) if self.is_world else raw_name.upper()
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                is_smoke = "SMOKE" in clean_lbl
                if not is_smoke:
                    has_fire_box = True
                color = (0, 140, 255) if is_smoke else (0, 60, 255)

                items.append(
                    DetectionItem(
                        ai_type="fire",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=clean_lbl,
                        confidence=conf,
                        alert_level="violation",
                        color=color,
                        should_record=True,
                    )
                )

        # Hybrid CV Flame fallback/boost when YOLO-World misses large unstructured flames
        if self.is_world and not has_fire_box:
            for fx1, fy1, fx2, fy2, fconf in _detect_flame_regions(img):
                if fconf >= conf_thresh:
                    items.append(
                        DetectionItem(
                            ai_type="fire",
                            bbox=(fx1 + ox, fy1 + oy, fx2 + ox, fy2 + oy),
                            label="FIRE",
                            confidence=fconf,
                            alert_level="violation",
                            color=(0, 60, 255),
                            should_record=True,
                        )
                    )

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"ALERT: {item.label}", item.confidence, item.color)
