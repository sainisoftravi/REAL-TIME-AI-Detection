import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context, enhance_low_light

# Comprehensive global weapon categories (firearms, blades, melee, ranged, explosives, aerial/heavy military)
WEAPON_PROMPTS = {
    # Assault Rifles & Carbines
    "AK-47 assault rifle": "ASSAULT RIFLE (AK-47/AKM)",
    "M4 carbine": "CARBINE (M4/AR-15)",
    "INSAS rifle": "ASSAULT RIFLE (INSAS)",
    "Tavor bullpup rifle": "BULLPUP RIFLE (TAVOR)",
    "FAMAS bullpup rifle": "BULLPUP RIFLE (FAMAS)",
    "SCAR assault rifle": "ASSAULT RIFLE (SCAR)",
    "assault rifle": "ASSAULT RIFLE",
    "bolt action rifle": "BOLT-ACTION RIFLE",
    # Snipers
    "sniper rifle": "SNIPER RIFLE",
    "scoped rifle": "SNIPER / SCOPED RIFLE",
    "anti-materiel rifle": "ANTI-MATERIEL SNIPER RIFLE",
    # Machine Guns & SMGs
    "light machine gun": "LIGHT MACHINE GUN (LMG)",
    "heavy machine gun": "HEAVY MACHINE GUN (HMG)",
    "machine gun": "MACHINE GUN",
    "submachine gun": "SUBMACHINE GUN (SMG)",
    # Shotguns
    "pump action shotgun": "SHOTGUN (PUMP-ACTION)",
    "double barrel shotgun": "SHOTGUN (DOUBLE-BARREL)",
    "shotgun": "SHOTGUN",
    # Handguns & Sidearms
    "semi-automatic pistol": "PISTOL (SEMI-AUTO)",
    "handgun": "HANDGUN / PISTOL",
    "pistol": "HANDGUN / PISTOL",
    "revolver": "REVOLVER",
    "flare gun": "FLARE GUN",
    "stun gun taser": "TASER / STUN GUN",
    # Blades & Melee
    "combat knife": "COMBAT KNIFE",
    "kitchen knife": "KNIFE",
    "switchblade knife": "SWITCHBLADE / KNIFE",
    "dagger": "DAGGER",
    "bayonet": "BAYONET",
    "kukri knife": "KUKRI / MACHETE",
    "machete": "MACHETE",
    "katana sword": "KATANA / SWORD",
    "sword": "SWORD",
    "spear": "SPEAR",
    "baseball bat": "BAT / CLUB",
    "crowbar": "CROWBAR / BLUNT WEAPON",
    "brass knuckles": "BRASS KNUCKLES",
    # Ranged Non-Firearms
    "crossbow": "CROSSBOW",
    "bow and arrow": "BOW & ARROW",
    # Grenades, Explosives & Anti-Armor
    "hand grenade": "HAND GRENADE",
    "frag grenade": "FRAG GRENADE",
    "smoke grenade": "SMOKE GRENADE",
    "flashbang grenade": "FLASHBANG / STUN GRENADE",
    "molotov cocktail": "MOLOTOV COCKTAIL",
    "rocket launcher": "ROCKET LAUNCHER / RPG",
    "shoulder-fired rocket launcher": "ROCKET LAUNCHER / RPG",
    "RPG rocket launcher": "ROCKET LAUNCHER / RPG",
    "bazooka rocket launcher": "ROCKET LAUNCHER / RPG",
    "anti-tank rocket launcher": "ANTI-TANK ROCKET LAUNCHER",
    "recoilless rifle": "RECOILLESS RIFLE / LAUNCHER",
    "grenade launcher": "GRENADE LAUNCHER",
    "anti-tank missile": "ANTI-TANK MISSILE",
    "mortar launcher": "MORTAR LAUNCHER",
    "landmine": "LANDMINE / EXPLOSIVE",
    "dynamite bomb": "EXPLOSIVE / BOMB",
    # Aerial & Heavy Military
    "missile": "MISSILE / ROCKET",
    "fighter jet": "FIGHTER JET",
    "attack helicopter": "ATTACK HELICOPTER",
    "military aircraft": "MILITARY AIRCRAFT",
    "quadcopter drone": "DRONE / UAV",
    "military drone": "MILITARY DRONE / UAV",
    "military tank": "BATTLE TANK",
    "main battle tank": "MAIN BATTLE TANK",
    "battle tank": "BATTLE TANK",
    "armored tank with cannon": "BATTLE TANK",
    "wheeled armored tank": "ARMORED TANK / IFV",
    "armored fighting vehicle": "ARMORED TANK / IFV",
    "armored vehicle": "ARMORED VEHICLE / APC",
    "tracked artillery howitzer": "SELF-PROPELLED HOWITZER / SPG",
    "Bofors artillery gun": "BOFORS HOWITZER / ARTILLERY",
    "155mm howitzer cannon": "HOWITZER / BOFORS ARTILLERY",
    "towed artillery howitzer": "TOWED HOWITZER / BOFORS",
    "field artillery gun": "FIELD ARTILLERY GUN",
    "anti-aircraft autocannon": "ANTI-AIRCRAFT GUN (BOFORS/AAA)",
    "artillery cannon": "ARTILLERY CANNON",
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
            try:
                print(f"[WEAPON] Loading YOLO-World ({model_ref}) on {self.device}...")
                self.model = YOLOWorld(model_ref)
                self.model.set_classes(list(WEAPON_PROMPTS.keys()))
            except Exception as exc:
                print(f"[WEAPON] {model_ref} failed ({exc}); falling back to yolov8s-worldv2.pt...")
                fb_path = os.path.join(MODELS_DIR, "yolov8s-worldv2.pt")
                self.model = YOLOWorld(fb_path if os.path.exists(fb_path) else "yolov8s-worldv2.pt")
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
        eff_thresh = min(float(options.get("world_confidence", conf_thresh)), 0.22) if self.is_world else conf_thresh

        with self.lock:
            results = self.model.predict(
                infer_img,
                conf=eff_thresh,
                iou=0.45,
                max_det=50,
                agnostic_nms=False,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        raw_hits = []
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
                raw_hits.append((weapon_type, conf, (x1 + ox, y1 + oy, x2 + ox, y2 + oy)))

        # Prefer specific heavy/launcher classes over generic SMG when boxes overlap
        def _rank(hit):
            lbl, c, _ = hit
            if "TANK" in lbl or "ROCKET" in lbl or "RECOILLESS" in lbl or "ANTI-TANK" in lbl or "BOFORS" in lbl:
                return c * 1.45
            if "SMG" in lbl:
                return c * 0.85
            return c

        def _iou(a, b):
            ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
            ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
            inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
            if inter <= 0:
                return 0.0
            return inter / float((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)

        raw_hits.sort(key=_rank, reverse=True)
        items = []
        kept_boxes = []
        for weapon_type, conf, bbox in raw_hits:
            if any(_iou(bbox, kb) >= 0.45 for kb in kept_boxes):
                continue
            kept_boxes.append(bbox)
            items.append(
                DetectionItem(
                    ai_type="weapon",
                    bbox=bbox,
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
