import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

FIRE_SMOKE_PROMPTS = {
    "fire flames": "FIRE",
    "burning fire": "FIRE",
    "thick black smoke": "SMOKE",
    "smoke plume": "SMOKE",
}


class FireEngine(BaseAIEngine):
    """Real-time Fire & Smoke Detection."""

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
            world_path = os.path.join(MODELS_DIR, "yolov8s-worldv2.pt")
            model_ref = world_path if os.path.exists(world_path) else "yolov8s-worldv2.pt"
            print(f"[FIRE] Loading YOLO-World ({model_ref}) on {self.device}...")
            self.model = YOLOWorld(model_ref)
            self.model.set_classes(list(FIRE_SMOKE_PROMPTS.keys()))
            self.is_world = True

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        with self.lock:
            results = self.model.predict(img, conf=conf_thresh, imgsz=imgsz, device=self.device, verbose=False)

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < conf_thresh:
                    continue
                cls_id = int(box.cls[0])
                raw_name = str(names.get(cls_id, cls_id))
                clean_lbl = FIRE_SMOKE_PROMPTS.get(raw_name.lower(), raw_name.upper()) if self.is_world else raw_name.upper()
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                color = (0, 140, 255) if "SMOKE" in clean_lbl else (0, 60, 255)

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
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"ALERT: {item.label}", item.confidence, item.color)
