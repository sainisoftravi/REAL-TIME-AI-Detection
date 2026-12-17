import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_PPE_CLASSES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VIOLATION_KEYWORDS = ("no-", "no_", "missing", "without", "violation", "bare")

# Maps UI PPE selections to zero-shot prompts and custom-model class aliases
PPE_CLASS_MAP = {
    "helmet": {
        "prompts": ["safety helmet", "hard hat", "person without helmet"],
        "aliases": ("helmet", "hardhat", "hard-hat", "hard hat"),
    },
    "jacket": {
        "prompts": ["safety vest", "high visibility jacket", "person without safety vest"],
        "aliases": ("jacket", "vest", "safety-vest", "safety vest", "hi-vis"),
    },
    "gloves": {
        "prompts": ["safety gloves", "work gloves", "bare hands"],
        "aliases": ("glove", "gloves"),
    },
    "shoes": {
        "prompts": ["safety boots", "safety shoes", "work boots"],
        "aliases": ("shoe", "shoes", "boot", "boots", "footwear"),
    },
    "mask": {
        "prompts": ["face mask", "respirator mask"],
        "aliases": ("mask", "respirator", "goggles"),
    },
}


class PPEEngine(BaseAIEngine):
    """Real-time Selective PPE Detection (Helmet, Jacket/Vest, Gloves, Shoes, Mask)."""

    ai_type = "ppe"

    def __init__(self):
        super().__init__()
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.is_world = False
        self._active_prompts: tuple[str, ...] = ()

        custom_path = os.environ.get("PPE_MODEL_PATH", os.path.join(MODELS_DIR, "ppe_best.pt"))
        if os.path.exists(custom_path):
            print(f"[PPE] Loading custom PPE model {custom_path} on {self.device}...")
            self.model = YOLO(custom_path)
        else:
            world_path = os.path.join(MODELS_DIR, "yolov8s-worldv2.pt")
            model_ref = world_path if os.path.exists(world_path) else "yolov8s-worldv2.pt"
            try:
                print(f"[PPE] Custom weights not found; loading YOLO-World ({model_ref}) on {self.device}...")
                self.model = YOLOWorld(model_ref)
                self.is_world = True
                self._sync_world_classes(DEFAULT_PPE_CLASSES)
            except Exception as exc:
                fallback = os.path.join(MODELS_DIR, "yolo11n.pt")
                fb_ref = fallback if os.path.exists(fallback) else "yolo11n.pt"
                print(f"[PPE] YOLO-World init failed ({exc}); falling back to {fb_ref}.")
                self.model = YOLO(fb_ref)

    def _sync_world_classes(self, selected_keys: list[str]):
        prompts = []
        for key in selected_keys:
            cfg = PPE_CLASS_MAP.get(key)
            if cfg:
                prompts.extend(cfg["prompts"])
        if not prompts:
            prompts = PPE_CLASS_MAP["helmet"]["prompts"]
        prompt_tuple = tuple(prompts)
        if prompt_tuple != self._active_prompts:
            self.model.set_classes(list(prompt_tuple))
            self._active_prompts = prompt_tuple

    @staticmethod
    def _matches_selected(cls_name: str, selected_keys: list[str]) -> bool:
        if not selected_keys:
            return True
        lower = cls_name.lower()
        for key in selected_keys:
            cfg = PPE_CLASS_MAP.get(key)
            if not cfg:
                continue
            if any(alias in lower for alias in cfg["aliases"]):
                return True
        return False

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        selected_keys = [k.lower() for k in (options.get("ppe_classes") or DEFAULT_PPE_CLASSES)]
        violations_only = bool(options.get("ppe_violations_only", False))
        # Open-vocabulary YOLO-World typically scores lower than fine-tuned models; use 0.25 floor
        infer_conf = min(conf_thresh, 0.25) if self.is_world else min(conf_thresh, 0.45)

        with self.lock:
            if self.is_world:
                self._sync_world_classes(selected_keys)
            results = self.model.predict(img, conf=infer_conf, device=self.device, verbose=False)

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                eff_thresh = min(conf_thresh, 0.35) if self.is_world else conf_thresh
                if conf < eff_thresh:
                    continue
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id))
                if not self._matches_selected(cls_name, selected_keys):
                    continue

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
