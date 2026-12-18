import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_FIRE_WEAPON_CLASSES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

# Visual prompts mapped to clean hazard & weapon-type labels
FIRE_PROMPTS = {
    "fire flames": "FIRE",
    "burning fire": "FIRE",
}

SMOKE_PROMPTS = {
    "thick black smoke": "SMOKE",
    "smoke plume": "SMOKE",
}

WEAPON_PROMPTS = {
    "handgun": "WEAPON: HANDGUN / PISTOL",
    "pistol": "WEAPON: HANDGUN / PISTOL",
    "revolver": "WEAPON: HANDGUN / PISTOL",
    "rifle": "WEAPON: RIFLE",
    "assault rifle": "WEAPON: RIFLE",
    "machine gun": "WEAPON: RIFLE",
    "shotgun": "WEAPON: SHOTGUN",
    "knife": "WEAPON: KNIFE",
    "combat knife": "WEAPON: KNIFE",
    "dagger": "WEAPON: KNIFE",
    "machete": "WEAPON: MACHETE / SWORD",
    "sword": "WEAPON: MACHETE / SWORD",
    "baseball bat": "WEAPON: BAT / CLUB",
    "axe": "WEAPON: AXE",
}

CATEGORY_PROMPT_MAP = {
    "fire": FIRE_PROMPTS,
    "smoke": SMOKE_PROMPTS,
    "weapon": WEAPON_PROMPTS,
}


class FireWeaponEngine(BaseAIEngine):
    """Real-time Fire, Smoke & Multi-Type Weapon Detection (Handgun, Rifle, Shotgun, Knife, Machete, Bat, Axe)."""

    ai_type = "fire_weapon"

    def __init__(self):
        super().__init__()
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.is_world = False
        self._active_prompts: tuple[str, ...] = ()
        self._prompt_to_label: dict[str, str] = {}

        custom_path = os.environ.get("FIRE_WEAPON_MODEL_PATH", os.path.join(MODELS_DIR, "fire_weapon_best.pt"))
        if os.path.exists(custom_path):
            print(f"[FIRE_WEAPON] Loading custom model {custom_path} on {self.device}...")
            self.model = YOLO(custom_path)
        else:
            world_path = os.path.join(MODELS_DIR, "yolov8s-worldv2.pt")
            model_ref = world_path if os.path.exists(world_path) else "yolov8s-worldv2.pt"
            print(f"[FIRE_WEAPON] Loading YOLO-World ({model_ref}) on {self.device}...")
            self.model = YOLOWorld(model_ref)
            self.is_world = True
            self._sync_world_classes(DEFAULT_FIRE_WEAPON_CLASSES)

    def _sync_world_classes(self, selected_cats: list[str]):
        prompts = []
        mapping = {}
        for cat in selected_cats:
            cat_map = CATEGORY_PROMPT_MAP.get(cat)
            if cat_map:
                for p, clean_lbl in cat_map.items():
                    if p not in mapping:
                        prompts.append(p)
                        mapping[p] = clean_lbl
        if not prompts:
            for p, clean_lbl in WEAPON_PROMPTS.items():
                prompts.append(p)
                mapping[p] = clean_lbl

        prompt_tuple = tuple(prompts)
        if prompt_tuple != self._active_prompts:
            self.model.set_classes(list(prompt_tuple))
            self._active_prompts = prompt_tuple
            self._prompt_to_label = mapping

    @staticmethod
    def _format_custom_label(raw_name: str) -> tuple[str, str]:
        lower = raw_name.lower()
        if "fire" in lower or "flame" in lower:
            return "FIRE", "fire"
        if "smoke" in lower:
            return "SMOKE", "smoke"
        if "pistol" in lower or "handgun" in lower or "revolver" in lower:
            return "WEAPON: HANDGUN / PISTOL", "weapon"
        if "rifle" in lower:
            return "WEAPON: RIFLE", "weapon"
        if "shotgun" in lower:
            return "WEAPON: SHOTGUN", "weapon"
        if "knife" in lower or "dagger" in lower:
            return "WEAPON: KNIFE", "weapon"
        if "machete" in lower or "sword" in lower:
            return "WEAPON: MACHETE / SWORD", "weapon"
        if "axe" in lower:
            return "WEAPON: AXE", "weapon"
        if "bat" in lower:
            return "WEAPON: BAT / CLUB", "weapon"
        return f"WEAPON: {raw_name.upper()}", "weapon"

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        selected_cats = [k.lower() for k in (options.get("fire_weapon_classes") or DEFAULT_FIRE_WEAPON_CLASSES)]
        eff_thresh = conf_thresh

        with self.lock:
            if self.is_world:
                self._sync_world_classes(selected_cats)
            results = self.model.predict(img, conf=eff_thresh, imgsz=imgsz, device=self.device, verbose=False)

        items = []
        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_thresh:
                    continue
                cls_id = int(box.cls[0])
                raw_name = str(names.get(cls_id, cls_id))

                if self.is_world:
                    clean_lbl = self._prompt_to_label.get(raw_name.lower(), raw_name.upper())
                else:
                    clean_lbl, cat = self._format_custom_label(raw_name)
                    if selected_cats and cat not in selected_cats:
                        continue

                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                color = (0, 140, 255) if clean_lbl == "SMOKE" else (0, 0, 255)

                items.append(
                    DetectionItem(
                        ai_type="fire_weapon",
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
