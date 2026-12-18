import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context, enhance_low_light

# Specific prompts covering Indian/International military & civilian weapons
WEAPON_PROMPTS = {
    "AK-47 assault rifle": "ASSAULT RIFLE (AK-47/AKM)",
    "AKM rifle": "ASSAULT RIFLE (AK-47/AKM)",
    "INSAS rifle": "ASSAULT RIFLE (INSAS)",
    "M4A1 carbine": "CARBINE / ASSAULT RIFLE (M4/AR-15)",
    "Tavor bullpup rifle": "BULLPUP RIFLE (TAVOR)",
    "military assault rifle": "ASSAULT RIFLE",
    "rifle": "RIFLE",
    "sniper rifle": "SNIPER RIFLE",
    "machine gun": "MACHINE GUN / LMG",
    "light machine gun": "MACHINE GUN / LMG",
    "submachine gun": "SUBMACHINE GUN (SMG)",
    "MP5 submachine gun": "SUBMACHINE GUN (MP5)",
    "shotgun": "SHOTGUN",
    "handgun pistol": "HANDGUN / PISTOL",
    "glock pistol": "HANDGUN / PISTOL",
    "revolver": "HANDGUN / REVOLVER",
    "gun": "GUN / FIREARM",
    "firearm": "GUN / FIREARM",
    "combat knife": "COMBAT KNIFE",
    "hunting knife": "COMBAT KNIFE",
    "dagger": "DAGGER / KNIFE",
    "kukri knife": "KUKRI / MACHETE",
    "machete": "MACHETE / SWORD",
    "sword": "SWORD",
    "bayonet": "BAYONET / KNIFE",
    "hand grenade": "HAND GRENADE",
    "frag grenade": "FRAG GRENADE",
    "smoke grenade": "SMOKE GRENADE",
    "flashbang grenade": "FLASHBANG / STUN GRENADE",
    "rifle grenade": "RIFLE GRENADE",
    "grenade": "GRENADE",
}


class WeaponEngine(BaseAIEngine):
    """Real-time Multi-Type Weapon Detection (Assault Rifles, Snipers, LMGs, SMGs, Pistols, Shotguns, Combat Knives)."""

    ai_type = "weapon"

    def __init__(self):
        super().__init__()
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.is_world = False

        custom_path = os.environ.get("WEAPON_MODEL_PATH", os.path.join(MODELS_DIR, "weapon_best.pt"))
        if os.path.exists(custom_path):
            print(f"[WEAPON] Loading custom model {custom_path} on {self.device}...")
            self.model = YOLO(custom_path)
        else:
            world_name = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            world_path = os.path.join(MODELS_DIR, world_name)
            model_ref = world_path if os.path.exists(world_path) else world_name
            print(f"[WEAPON] Loading YOLO-World ({model_ref}) on {self.device}...")
            self.model = YOLOWorld(model_ref)
            self.model.set_classes(list(WEAPON_PROMPTS.keys()))
            self.is_world = True

    @staticmethod
    def _format_label(raw_name: str) -> str:
        lower = raw_name.lower()
        for key, label in WEAPON_PROMPTS.items():
            if key.lower() == lower:
                return label
        for key, label in WEAPON_PROMPTS.items():
            if key.lower() in lower:
                return label
        return raw_name.upper()

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        infer_img = enhance_low_light(img)
        eff_thresh = float(options.get("world_confidence", conf_thresh)) if self.is_world else conf_thresh

        with self.lock:
            results = self.model.predict(
                infer_img,
                conf=eff_thresh,
                iou=0.45,
                max_det=50,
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
                raw_name = str(names.get(cls_id, cls_id))
                weapon_type = self._format_label(raw_name)
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

                items.append(
                    DetectionItem(
                        ai_type="weapon",
                        bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                        label=weapon_type,
                        confidence=conf,
                        alert_level="violation",
                        color=(0, 0, 255),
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
        return extract_subject_and_context(clean_frame, item.bbox, f"WEAPON: {item.label}", item.confidence, item.color)
