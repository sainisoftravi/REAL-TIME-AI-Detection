import os
import cv2
import numpy as np
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_PPE_RULES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

PPE_DISPLAY_NAMES = {
    "helmet": "HELMET",
    "jacket": "JACKET",
    "gloves": "GLOVES",
    "shoes": "SHOES",
    "mask": "MASK",
}

# Competing non-PPE headwear prevents normal caps/hats from matching hard hats
PPE_CLASS_MAP = {
    "helmet": {
        "prompts": [
            "yellow or white construction hard hat",
            "industrial safety helmet",
            "baseball cap",
            "blue baseball cap",
            "baseball cap with visor",
            "cloth cap",
            "bucket hat",
            "sun hat",
            "beanie",
        ],
        "positive_aliases": ("hard hat", "safety helmet", "hardhat"),
        "negative_aliases": ("baseball cap", "cloth cap", "bucket hat", "sun hat", "beanie", "visor", "no-hardhat", "no-helmet"),
    },
    "jacket": {
        "prompts": ["high-visibility reflective safety vest"],
        "positive_aliases": ("jacket", "vest", "safety-vest", "safety vest", "hi-vis"),
        "negative_aliases": ("no-safety vest", "no-vest", "no-jacket"),
    },
    "gloves": {
        "prompts": ["safety gloves", "work gloves", "white work gloves"],
        "positive_aliases": ("glove", "gloves"),
        "negative_aliases": ("no-gloves", "bare hands"),
    },
    "shoes": {
        "prompts": ["safety boots", "work boots", "safety shoes", "boots"],
        "positive_aliases": ("shoe", "shoes", "boot", "boots", "footwear"),
        "negative_aliases": ("no-shoes", "no-boots"),
    },
    "mask": {
        "prompts": ["industrial respirator face mask"],
        "positive_aliases": ("mask", "respirator"),
        "negative_aliases": ("no-mask",),
    },
}


def _is_hivis_vest(img, x1: int, y1: int, x2: int, y2: int, threshold: float = 0.08) -> bool:
    """Verifies a vest/jacket contains high-visibility neon yellow/lime or safety-orange pixels."""
    crop = img[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    if crop is None or crop.size == 0 or crop.shape[0] < 10 or crop.shape[1] < 10:
        return False

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    neon_yellow = (h >= 16) & (h <= 46) & (s >= 70) & (v >= 100)
    safety_orange = (h >= 2) & (h < 16) & (s >= 85) & (v >= 100)
    hivis_ratio = float(np.count_nonzero(neon_yellow | safety_orange)) / float(crop.shape[0] * crop.shape[1])
    return hivis_ratio >= threshold


def _center_in_zone(item_box, zone_box) -> bool:
    ix1, iy1, ix2, iy2 = item_box
    cx, cy = (ix1 + ix2) * 0.5, (iy1 + iy2) * 0.5
    zx1, zy1, zx2, zy2 = zone_box
    return zx1 <= cx <= zx2 and zy1 <= cy <= zy2


class PPEEngine(BaseAIEngine):
    """
    Person-Centric PPE Compliance Engine:
    Evaluates each person for WITH / WITHOUT Helmet, Jacket/Vest, Gloves, Shoes, and Mask
    according to per-item rules ('both' | 'with' | 'without' | 'off').
    """

    ai_type = "ppe"

    def __init__(self):
        super().__init__()
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.is_world = False
        self._active_prompts: tuple[str, ...] = ()

        person_ref = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_person = os.path.join(MODELS_DIR, person_ref)
        self.person_model = YOLO(local_person if os.path.exists(local_person) else person_ref)

        custom_path = os.environ.get("PPE_MODEL_PATH", os.path.join(MODELS_DIR, "ppe_best.pt"))
        if os.path.exists(custom_path):
            print(f"[PPE] Loading custom PPE model {custom_path} on {self.device}...")
            self.model = YOLO(custom_path)
        else:
            world_name = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            world_path = os.path.join(MODELS_DIR, world_name)
            model_ref = world_path if os.path.exists(world_path) else world_name
            print(f"[PPE] Loading YOLO-World ({model_ref}) + Person Compliance on {self.device}...")
            self.model = YOLOWorld(model_ref)
            self.is_world = True
            self._sync_world_classes(["helmet", "jacket", "gloves", "shoes"])

    def _sync_world_classes(self, active_keys: list[str]):
        prompts = []
        for key in active_keys:
            cfg = PPE_CLASS_MAP.get(key)
            if cfg:
                for p in cfg["prompts"]:
                    if p not in prompts:
                        prompts.append(p)
        if not prompts:
            prompts = PPE_CLASS_MAP["helmet"]["prompts"]
        prompt_tuple = tuple(prompts)
        if prompt_tuple != self._active_prompts:
            self.model.set_classes(list(prompt_tuple))
            self._active_prompts = prompt_tuple

    @staticmethod
    def _resolve_rules(options: dict) -> dict[str, str]:
        if "ppe_rules" in options and isinstance(options["ppe_rules"], dict):
            rules = {k: str(options["ppe_rules"].get(k, "off")).lower() for k in PPE_DISPLAY_NAMES}
        else:
            # Backward compatibility with old ppe_classes + ppe_violations_only
            selected = set(options.get("ppe_classes") or ["helmet", "jacket", "gloves", "shoes"])
            viol_only = bool(options.get("ppe_violations_only", False))
            mode = "without" if viol_only else "both"
            rules = {k: (mode if k in selected else "off") for k in PPE_DISPLAY_NAMES}
        return rules

    @staticmethod
    def _classify_ppe_box(cls_name: str, active_keys: list[str]):
        lower = cls_name.lower()
        for key in active_keys:
            cfg = PPE_CLASS_MAP.get(key)
            if not cfg:
                continue
            if any(neg in lower for neg in cfg["negative_aliases"]):
                return key, False
            if any(pos in lower for pos in cfg["positive_aliases"]):
                return key, True
        return None, False

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        rules = self._resolve_rules(options)
        active_keys = [k for k, mode in rules.items() if mode in ("both", "with", "without")]
        if not active_keys:
            return []

        eff_thresh = float(options.get("world_confidence", conf_thresh)) if self.is_world else conf_thresh
        person_conf = min(conf_thresh, 0.42)

        with self.lock:
            person_res = self.person_model.predict(
                img, conf=person_conf, classes=[0], imgsz=imgsz, device=self.device, verbose=False
            )
            if self.is_world:
                self._sync_world_classes(active_keys)
            ppe_res = self.model.predict(
                img, conf=eff_thresh, iou=0.45, agnostic_nms=True, imgsz=imgsz, device=self.device, verbose=False
            )

        # Collect worn PPE item boxes
        worn_items: dict[str, list[tuple[int, int, int, int, float]]] = {k: [] for k in active_keys}
        for r in ppe_res:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_thresh:
                    continue
                cls_name = str(names.get(int(box.cls[0]), ""))
                key, is_positive = self._classify_ppe_box(cls_name, active_keys)
                if not key or not is_positive:
                    continue
                if self.is_world and key == "helmet" and conf < max(eff_thresh, 0.42):
                    continue
                lx1, ly1, lx2, ly2 = [int(v) for v in box.xyxy[0].tolist()]
                if key == "jacket" and not _is_hivis_vest(img, lx1, ly1, lx2, ly2):
                    continue
                worn_items[key].append((lx1, ly1, lx2, ly2, conf))

        # Evaluate each detected person and emit separate boxes on Head, Chest, Hands, and Feet
        items = []
        for pr in person_res:
            for pbox in pr.boxes:
                pconf = float(pbox.conf[0])
                px1, py1, px2, py2 = [int(v) for v in pbox.xyxy[0].tolist()]
                pw, ph = max(1, px2 - px1), max(1, py2 - py1)
                if pw < 24 or ph < 40:
                    continue

                # Tight, accurate body-part boxes for drawing & zone matching
                pad_x = int(pw * 0.12)
                zones = {
                    "helmet": (px1 + int(pw * 0.12), py1, px2 - int(pw * 0.12), py1 + int(ph * 0.25)),
                    "mask": (px1 + int(pw * 0.18), py1 + int(ph * 0.06), px2 - int(pw * 0.18), py1 + int(ph * 0.24)),
                    "jacket": (px1 + int(pw * 0.08), py1 + int(ph * 0.18), px2 - int(pw * 0.08), py1 + int(ph * 0.56)),
                    "gloves": (px1 - int(pw * 0.05), py1 + int(ph * 0.42), px2 + int(pw * 0.05), py1 + int(ph * 0.68)),
                    "shoes": (px1 + int(pw * 0.08), py1 + int(ph * 0.78), px2 - int(pw * 0.08), py2),
                }
                match_zones = {
                    "helmet": (px1 - pad_x, py1 - int(ph * 0.10), px2 + pad_x, py1 + int(ph * 0.32)),
                    "mask": (px1 - pad_x, py1 + int(ph * 0.04), px2 + pad_x, py1 + int(ph * 0.34)),
                    "jacket": (px1 - pad_x, py1 + int(ph * 0.16), px2 + pad_x, py1 + int(ph * 0.66)),
                    "gloves": (px1 - int(pw * 0.25), py1 + int(ph * 0.25), px2 + int(pw * 0.25), py1 + int(ph * 0.78)),
                    "shoes": (px1 - pad_x, py1 + int(ph * 0.68), px2 + pad_x, py2 + int(ph * 0.10)),
                }

                for key in active_keys:
                    mode = rules[key]
                    mzone = match_zones[key]
                    draw_box = zones[key]
                    matched_boxes = [b for b in worn_items[key] if _center_in_zone(b[:4], mzone)]
                    has_item = len(matched_boxes) > 0

                    # Fallback HSV check on inner torso for hi-vis vests
                    if not has_item and key == "jacket":
                        tx1, ty1, tx2, ty2 = draw_box
                        if _is_hivis_vest(img, tx1, ty1, tx2, ty2, threshold=0.08):
                            has_item = True

                    disp = PPE_DISPLAY_NAMES[key]
                    if has_item and mode in ("both", "with"):
                        if matched_boxes:
                            best = max(matched_boxes, key=lambda b: b[4])
                            bx1, by1, bx2, by2, item_conf = best
                        else:
                            bx1, by1, bx2, by2 = draw_box
                            item_conf = pconf
                        items.append(
                            DetectionItem(
                                ai_type="ppe",
                                bbox=(bx1 + ox, by1 + oy, bx2 + ox, by2 + oy),
                                label=f"WITH {disp}",
                                confidence=item_conf,
                                alert_level="info",
                                color=(0, 210, 120),
                                should_record=True,
                            )
                        )
                    elif not has_item and mode in ("both", "without"):
                        bx1, by1, bx2, by2 = draw_box
                        items.append(
                            DetectionItem(
                                ai_type="ppe",
                                bbox=(bx1 + ox, by1 + oy, bx2 + ox, by2 + oy),
                                label=f"WITHOUT {disp}",
                                confidence=pconf,
                                alert_level="violation",
                                color=(0, 60, 255),
                                should_record=True,
                            )
                        )

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 1280 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=1280)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"PPE: {item.label}", item.confidence, item.color)
