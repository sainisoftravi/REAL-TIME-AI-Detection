import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context


# Expands user-friendly custom names into strong CLIP/YOLO-World visual prompts,
# then maps detections back to the user's clean label.
WORLD_SYNONYMS = {
    "dustbin": ["trash can", "garbage bin", "plastic waste bin", "dustbin"],
    "scooter": ["motor scooter", "moped", "scooter"],
    "scooty": ["scooty", "honda activa scooter", "vespa scooter", "motor scooter", "moped"],
    "auto rickshaw": [
        "auto rickshaw", "bajaj re auto rickshaw", "piaggio ape auto rickshaw",
        "yellow black tuk tuk", "green yellow auto rickshaw", "cng auto rickshaw", "three wheeler rickshaw"
    ],
    "e-rickshaw": ["electric rickshaw", "e-rickshaw", "battery rickshaw", "toto rickshaw", "open three wheeler rickshaw", "mahindra treo auto"],
    "car": [
        "car", "suv", "mahindra scorpio suv", "sedan car", "hatchback car",
        "maruti suzuki car", "volkswagen car", "chevrolet car", "tesla car",
        "ferrari sports car", "jeep", "minivan"
    ],
    "motorcycle": [
        "motorcycle", "kawasaki ninja sportbike", "bajaj pulsar motorbike",
        "honda motorcycle", "royal enfield motorcycle"
    ],
    "truck": ["heavy cargo truck", "freight lorry", "semi truck", "container truck", "dump truck", "box truck"],
    "bus": ["passenger bus", "city bus", "school bus", "coach bus"],
    "bag": ["backpack", "handbag", "tote bag", "bag"],
    "luggage": ["suitcase", "luggage bag"],
    "fridge": ["refrigerator", "fridge"],
    "crate": ["plastic crate", "milk crate", "storage crate"],
    "camera": ["cctv camera", "security camera", "camera"],
    "stand": ["display stand", "metal stand", "rack"],
}


class ObjectDetectionEngine(BaseAIEngine):
    """Real-time Object Detection supporting all COCO classes + custom open-vocabulary classes."""

    ai_type = "object"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[OBJECT] Loading base model {model_ref} on {self.device}...")
        self.coco_model = YOLO(model_ref)
        self.coco_names = {str(v).lower() for v in self.coco_model.names.values()}

        self.world_model = None
        self._world_classes: tuple[str, ...] = ()

    @staticmethod
    def _expand_world_prompts(requested: list[str]) -> tuple[list[str], dict[str, str]]:
        prompts = []
        reverse_map = {}
        for req in requested:
            syns = WORLD_SYNONYMS.get(req, [req])
            for s in syns:
                if s not in reverse_map:
                    prompts.append(s)
                    reverse_map[s] = req
        return prompts, reverse_map

    def _get_world_model(self, classes: list[str]):
        if self.world_model is None:
            world_name = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            world_path = os.path.join(MODELS_DIR, world_name)
            ref = world_path if os.path.exists(world_path) else world_name
            print(f"[OBJECT] Loading YOLO-World ({ref}) for custom classes: {classes}")
            self.world_model = YOLOWorld(ref)
        cls_tuple = tuple(classes)
        if cls_tuple != self._world_classes:
            self.world_model.set_classes(list(cls_tuple))
            self._world_classes = cls_tuple
        return self.world_model

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        raw_classes = options.get("object_classes") or []
        requested = [c.strip().lower() for c in raw_classes if c.strip()]
        use_world = bool(requested and any(c not in self.coco_names for c in requested))

        eff_thresh = float(options.get("world_confidence", conf_thresh)) if use_world else conf_thresh
        reverse_map = {}

        with self.lock:
            if use_world:
                try:
                    prompts, reverse_map = self._expand_world_prompts(requested)
                    model = self._get_world_model(prompts)
                    results = model.predict(img, conf=eff_thresh, iou=0.45, agnostic_nms=True, imgsz=imgsz, device=self.device, verbose=False)
                except Exception as exc:
                    print(f"[OBJECT] YOLO-World error ({exc}); using COCO model.")
                    use_world = False
                    results = self.coco_model.predict(img, conf=eff_thresh, iou=0.50, agnostic_nms=True, imgsz=imgsz, device=self.device, verbose=False)
            else:
                results = self.coco_model.predict(img, conf=eff_thresh, iou=0.50, agnostic_nms=True, imgsz=imgsz, device=self.device, verbose=False)

        allowed = set(requested)
        items = []

        for r in results:
            names = r.names
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf < eff_thresh:
                    continue
                cls_id = int(box.cls[0])
                raw_name = str(names.get(cls_id, cls_id))
                cls_name = reverse_map.get(raw_name.lower(), raw_name) if use_world else raw_name
                if allowed and not use_world and cls_name.lower() not in allowed:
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
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"OBJ: {item.label}", item.confidence, item.color)
