import os
import cv2
import numpy as np
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_PPE_CLASSES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

VIOLATION_KEYWORDS = ("no-", "no_", "missing", "without", "violation", "bare")

# Specific industrial prompts; competing non-PPE headwear prevents baseball caps from matching hard hats
PPE_CLASS_MAP = {
    "helmet": {
        "prompts": [
            "industrial hard hat safety helmet",
            "person without hard hat",
            "baseball cap",
            "cloth cap",
            "sun hat",
            "beanie",
        ],
        "aliases": ("helmet", "hardhat", "hard-hat", "hard hat", "baseball cap", "cloth cap", "sun hat", "beanie"),
    },
    "jacket": {
        "prompts": ["high-visibility reflective safety vest", "person without safety vest"],
        "aliases": ("jacket", "vest", "safety-vest", "safety vest", "hi-vis"),
    },
    "gloves": {
        "prompts": ["industrial safety work gloves", "bare hands"],
        "aliases": ("glove", "gloves"),
    },
    "shoes": {
        "prompts": ["industrial safety boots", "safety shoes"],
        "aliases": ("shoe", "shoes", "boot", "boots", "footwear"),
    },
    "mask": {
        "prompts": ["industrial respirator face mask", "safety goggles"],
        "aliases": ("mask", "respirator", "goggles"),
    },
}


def _is_hivis_vest(img, x1: int, y1: int, x2: int, y2: int) -> bool:
    """
    Verifies a detected safety vest/jacket actually contains high-visibility neon
    yellow/lime or safety-orange pixels, filtering out plain sweaters and winter jackets.
    """
    crop = img[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    if crop is None or crop.size == 0 or crop.shape[0] < 12 or crop.shape[1] < 12:
        return False

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Neon yellow / lime-green safety vest (H: 18..42) or safety orange vest (H: 3..18)
    neon_yellow = (h >= 18) & (h <= 42) & (s >= 100) & (v >= 120)
    safety_orange = (h >= 3) & (h < 18) & (s >= 120) & (v >= 120)
    hivis_ratio = float(np.count_nonzero(neon_yellow | safety_orange)) / float(crop.shape[0] * crop.shape[1])

    return hivis_ratio >= 0.12


class PPEEngine(BaseAIEngine):
    """Real-time Selective PPE Detection (Helmet, Hi-Vis Vest, Gloves, Shoes, Mask)."""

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
            world_name = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            world_path = os.path.join(MODELS_DIR, world_name)
            model_ref = world_path if os.path.exists(world_path) else world_name
            try:
                print(f"[PPE] Custom weights not found; loading YOLO-World ({model_ref}) on {self.device}...")
                self.model = YOLOWorld(model_ref)
                self.is_world = True
                self._sync_world_classes(DEFAULT_PPE_CLASSES)
            except Exception as exc:
                fallback = os.path.join(MODELS_DIR, "yolo11s.pt")
                fb_ref = fallback if os.path.exists(fallback) else "yolo11s.pt"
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

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        selected_keys = [k.lower() for k in (options.get("ppe_classes") or DEFAULT_PPE_CLASSES)]
        violations_only = bool(options.get("ppe_violations_only", False))
        eff_thresh = float(options.get("world_confidence", conf_thresh)) if self.is_world else conf_thresh

        with self.lock:
            if self.is_world:
                self._sync_world_classes(selected_keys)
            results = self.model.predict(
                img,
                conf=eff_thresh,
                iou=0.45,
                agnostic_nms=True,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_thresh:
                    continue
                cls_id = int(box.cls[0])
                cls_name = str(names.get(cls_id, cls_id))
                if not self._matches_selected(cls_name, selected_keys):
                    continue

                lx1, ly1, lx2, ly2 = [int(v) for v in box.xyxy[0].tolist()]
                lower_cls = cls_name.lower()
                is_non_ppe_hat = any(k in lower_cls for k in ("baseball cap", "cloth cap", "sun hat", "beanie"))
                is_violation = is_non_ppe_hat or any(k in lower_cls for k in VIOLATION_KEYWORDS)
                display_label = "NO-HELMET (CAP/HAT)" if is_non_ppe_hat else cls_name.upper()

                # Filter out casual sweaters/jackets falsely tagged as safety vest
                if not is_violation and any(k in lower_cls for k in ("vest", "jacket", "hi-vis")):
                    if not _is_hivis_vest(img, lx1, ly1, lx2, ly2):
                        continue

                x1, y1, x2, y2 = lx1 + ox, ly1 + oy, lx2 + ox, ly2 + oy
                color = (0, 60, 255) if is_violation else (0, 210, 120)
                should_record = is_violation if violations_only else True

                items.append(
                    DetectionItem(
                        ai_type="ppe",
                        bbox=(x1, y1, x2, y2),
                        label=display_label,
                        confidence=conf,
                        alert_level="violation" if is_violation else "info",
                        color=color,
                        should_record=should_record,
                    )
                )
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"PPE: {item.label}", item.confidence, item.color)
