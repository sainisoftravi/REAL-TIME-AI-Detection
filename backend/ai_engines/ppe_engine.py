import os
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VIOLATION_KEYWORDS = ("no-", "no_", "missing", "without", "violation")


class PPEEngine(BaseAIEngine):
    """Real-time PPE (Hardhat, Vest, Mask, Gloves, Violations) Detection."""

    ai_type = "ppe"

    def __init__(self):
        super().__init__()
        custom_path = os.environ.get("PPE_MODEL_PATH", os.path.join(MODELS_DIR, "ppe_best.pt"))
        if os.path.exists(custom_path):
            model_ref = custom_path
        else:
            fallback = os.path.join(MODELS_DIR, "yolo11n.pt")
            model_ref = fallback if os.path.exists(fallback) else "yolo11n.pt"
            print(f"[PPE] Custom PPE weights not found at {custom_path}; using fallback {model_ref}.")

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[PPE] Loading model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []
        violations_only = options.get("ppe_violations_only", True)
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
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                x1, y1, x2, y2 = x1 + ox, y1 + oy, x2 + ox, y2 + oy

                is_violation = any(k in cls_name.lower() for k in VIOLATION_KEYWORDS)
                color = (0, 60, 255) if is_violation else (0, 210, 120)
                should_record = is_violation if violations_only else True

                items.append(
                    DetectionItem(
                        ai_type="ppe",
                        bbox=(x1, y1, x2, y2),
                        label=cls_name.upper(),
                        confidence=conf,
                        alert_level="violation" if is_violation else "info",
                        color=color,
                        should_record=should_record,
                    )
                )
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"PPE: {item.label}", item.confidence, item.color)
