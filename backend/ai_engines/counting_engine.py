import os
import torch
from ultralytics import YOLO

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VEHICLE_CLASSES = {"car", "motorcycle", "bus", "truck", "bicycle"}
COUNT_TARGET_CLASSES = {"person"} | VEHICLE_CLASSES


class CountingEngine(BaseAIEngine):
    """Real-time People & Vehicle Counting (Person, Car, Bike/Motorcycle, Bus, Truck, Bicycle)."""

    ai_type = "count"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[COUNT] Loading model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        # Counting uses a practical floor so distant people/vehicles are still counted reliably
        eff_thresh = min(conf_thresh, 0.40)

        with self.lock:
            results = self.model.predict(img, conf=eff_thresh, imgsz=imgsz, device=self.device, verbose=False)

        items = []
        counters = {"person": 0, "car": 0, "motorcycle": 0, "bus": 0, "truck": 0, "bicycle": 0}

        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_thresh:
                    continue
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id)).lower()
                if cls_name not in COUNT_TARGET_CLASSES:
                    continue

                counters[cls_name] = counters.get(cls_name, 0) + 1
                idx_num = counters[cls_name]
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

                is_person = cls_name == "person"
                color = (80, 220, 255) if is_person else (0, 230, 140)
                display_cls = "BIKE" if cls_name == "motorcycle" else cls_name.upper()

                items.append(
                    DetectionItem(
                        ai_type="count",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=f"{display_cls} #{idx_num}",
                        confidence=conf,
                        alert_level="info",
                        color=color,
                        should_record=False,  # Live counter updates HUD & UI bar without spamming clips
                    )
                )
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"COUNT: {item.label}", item.confidence, item.color)
