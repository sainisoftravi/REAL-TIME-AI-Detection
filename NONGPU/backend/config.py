import os
import json
import uuid
from typing import Optional
from pydantic import BaseModel

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data")))
SAVE_DIR = os.path.join(DATA_DIR, "captures")
FACE_DIR = os.path.join(DATA_DIR, "face_gallery")
MODELS_DIR = os.path.join(DATA_DIR, "models")
VIDEOS_DIR = os.path.join(DATA_DIR, "videos")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

for d in (DATA_DIR, SAVE_DIR, FACE_DIR, MODELS_DIR, VIDEOS_DIR):
    os.makedirs(d, exist_ok=True)

AVAILABLE_AI_MODULES = ["anpr", "ppe", "object", "fr", "count", "fire", "weapon", "emotion", "behavior", "traffic", "parking", "intrusion", "in_out"]

DEFAULT_PPE_CLASSES = ["helmet", "jacket", "gloves", "shoes"]

DEFAULT_PPE_RULES = {
    "helmet": "both",
    "jacket": "both",
    "gloves": "both",
    "shoes": "both",
    "mask": "off",
}

DEFAULT_COUNT_CLASSES = ["person", "car", "motorcycle", "bus", "truck", "bicycle", "auto_rickshaw", "e_rickshaw", "scooty"]

DEFAULT_AI_OPTIONS = {
    "ppe_classes": list(DEFAULT_PPE_CLASSES),
    "ppe_rules": dict(DEFAULT_PPE_RULES),
    "ppe_violations_only": False,
    "object_classes": [],
    "count_classes": list(DEFAULT_COUNT_CLASSES),
    "traffic_rules": ["wrong_way", "overtake"],
    "traffic_direction": "down",
    "traffic_anpr": True,
    "parking_rules": ["no_parking", "wrong_parking"],
    "parking_dwell_sec": 10,
    "parking_anpr": True,
    "intrusion_targets": ["person"],
    "in_out_classes": ["person", "car", "motorcycle", "bus", "truck", "bicycle", "auto_rickshaw", "e_rickshaw", "scooty"],
    "in_out_record": True,
    "fr_threshold": 0.45,
}


def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        cfg.setdefault("confidence_threshold", 0.75)
        cfg.setdefault("world_confidence", 0.25)
        for cam in cfg.get("cameras", []):
            cam.setdefault("enabled", True)
            cam.setdefault("rois", [])
            cam.setdefault("ai_modules", ["anpr"])
            if "fire_weapon" in cam["ai_modules"]:
                cam["ai_modules"] = [m for m in cam["ai_modules"] if m != "fire_weapon"]
                for m in ("fire", "weapon"):
                    if m not in cam["ai_modules"]:
                        cam["ai_modules"].append(m)
            cam.setdefault("ai_options", dict(DEFAULT_AI_OPTIONS))
            old_poly = cam.pop("roi_polygon", None)
            if old_poly and len(old_poly) >= 3 and not cam["rois"]:
                cam["rois"].append({
                    "id": f"roi-{uuid.uuid4().hex[:5]}",
                    "name": "Zone 1",
                    "points": old_poly,
                })
        return cfg

    default_cfg = {
        "confidence_threshold": 0.75,
        "world_confidence": 0.25,
        "cameras": [
            {
                "id": "cam-1",
                "name": "Track / Gate Camera",
                "rtsp_url": "rtsp://10.10.10.50:8554/0b2a40cc-9406-4ccb-96db-0a1d6dca23d9",
                "enabled": True,
                "ai_modules": ["anpr"],
                "ai_options": dict(DEFAULT_AI_OPTIONS),
                "rois": [],
            }
        ],
    }
    save_config(default_cfg)
    return default_cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


class CameraPayload(BaseModel):
    name: str
    rtsp_url: str
    enabled: bool = True
    ai_modules: list[str] = ["anpr"]
    ai_options: Optional[dict] = None


class ROIZonePayload(BaseModel):
    name: str = "Zone"
    role: str = "normal"  # "normal" | "in" | "out"
    points: list[list[float]]


class SettingsPayload(BaseModel):
    confidence_threshold: float
    world_confidence: Optional[float] = None
