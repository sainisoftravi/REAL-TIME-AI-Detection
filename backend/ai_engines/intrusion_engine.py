import os
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

INTRUSION_TARGET_MAP = {
    "person": {0},                  # person
    "vehicle": {1, 2, 3, 5, 7},     # bicycle, car, motorcycle, bus, truck
    "animal": {14, 15, 16, 17, 18, 19},  # bird, cat, dog, horse, sheep, cow
}


class IntrusionEngine(BaseAIEngine):
    """Virtual Laser Fencing / Multi-ROI Perimeter Intrusion Detection."""

    ai_type = "intrusion"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[INTRUSION] Loading model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        targets = options.get("intrusion_targets") or ["person"]
        allowed_ids = set()
        for t in targets:
            allowed_ids.update(INTRUSION_TARGET_MAP.get(t.lower(), set()))
        if not allowed_ids:
            allowed_ids = {0}

        eff_conf = min(conf_thresh, 0.45)

        with self.lock:
            results = self.model.predict(
                img,
                conf=eff_conf,
                classes=sorted(allowed_ids),
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_conf:
                    continue
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id)).upper()
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

                items.append(
                    DetectionItem(
                        ai_type="intrusion",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=f"INTRUSION: {cls_name}",
                        confidence=conf,
                        alert_level="violation",
                        color=(0, 0, 255),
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
        return extract_subject_and_context(clean_frame, item.bbox, item.label, item.confidence, item.color)
