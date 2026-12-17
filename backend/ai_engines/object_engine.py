import os
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context


class ObjectDetectionEngine(BaseAIEngine):
    """Real-time Multi-Class Object Detection."""

    ai_type = "object"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11n.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[OBJECT] Loading model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []
        allowed = {c.strip().lower() for c in options.get("object_classes", []) if c.strip()}
        with self.lock:
            results = self.model.predict(img, conf=min(conf_thresh, 0.45), device=self.device, verbose=False)

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < conf_thresh:
                    continue
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id))
                if allowed and cls_name.lower() not in allowed:
                    continue
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                items.append(
                    DetectionItem(
                        ai_type="object",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=cls_name.upper(),
                        confidence=conf,
                        alert_level="info",
                        color=(255, 190, 0),
                        should_record=True,
                    )
                )
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"OBJ: {item.label}", item.confidence, item.color)
