import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_COUNT_CLASSES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

COCO_COUNT_CLASSES = {"person", "car", "motorcycle", "bus", "truck", "bicycle"}

INDIAN_VEHICLE_PROMPTS = {
    "auto_rickshaw": (["auto rickshaw", "tuk tuk"], "AUTO"),
    "e_rickshaw": (["electric rickshaw", "battery rickshaw"], "E-RICKSHAW"),
    "scooty": (["motor scooter", "moped"], "SCOOTY"),
}


def _iou(a: tuple, b: tuple) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(area_a + area_b - inter)


class CountingEngine(BaseAIEngine):
    """Real-time People & Vehicle Counting (Person, Car, Bike, Bus, Truck, Bicycle, Auto-Rickshaw, E-Rickshaw, Scooty)."""

    ai_type = "count"

    def __init__(self):
        super().__init__()
        env_model = os.environ.get("OBJECT_MODEL_PATH", "yolo11s.pt")
        local_model = os.path.join(MODELS_DIR, env_model)
        model_ref = local_model if os.path.exists(local_model) else env_model

        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"[COUNT] Loading model {model_ref} on {self.device}...")
        self.model = YOLO(model_ref)
        self.world_model = None
        self._world_prompts: tuple[str, ...] = ()

    def _get_world(self, prompts: list[str]):
        if self.world_model is None:
            wname = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            wpath = os.path.join(MODELS_DIR, wname)
            ref = wpath if os.path.exists(wpath) else wname
            print(f"[COUNT] Loading YOLO-World ({ref}) for Auto-Rickshaw / E-Rickshaw / Scooty...")
            self.world_model = YOLOWorld(ref)
        pt = tuple(prompts)
        if pt != self._world_prompts:
            self.world_model.set_classes(list(pt))
            self._world_prompts = pt
        return self.world_model

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict, imgsz: int = 640) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        allowed = {c.strip().lower() for c in (options.get("count_classes") or DEFAULT_COUNT_CLASSES) if c.strip()}
        eff_thresh = min(conf_thresh, 0.40)
        world_thresh = float(options.get("world_confidence", 0.25))

        coco_allowed = allowed & COCO_COUNT_CLASSES
        extra_allowed = [k for k in INDIAN_VEHICLE_PROMPTS if k in allowed]

        items = []
        counters: dict[str, int] = {}
        coco_vehicle_boxes: list[tuple[int, int, int, int]] = []

        if coco_allowed:
            with self.lock:
                results = self.model.predict(img, conf=eff_thresh, imgsz=imgsz, device=self.device, verbose=False)

            for r in results:
                names = r.names
                for box in r.boxes:
                    conf = float(box.conf[0])
                    if conf < eff_thresh:
                        continue
                    cls_name = str(names.get(int(box.cls[0]), "")).lower()
                    if cls_name not in coco_allowed:
                        continue

                    counters[cls_name] = counters.get(cls_name, 0) + 1
                    idx_num = counters[cls_name]
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    full_box = (x1 + ox, y1 + oy, x2 + ox, y2 + oy)
                    if cls_name != "person":
                        coco_vehicle_boxes.append(full_box)

                    is_person = cls_name == "person"
                    color = (80, 220, 255) if is_person else (0, 230, 140)
                    display_cls = "BIKE" if cls_name == "motorcycle" else cls_name.upper()

                    items.append(
                        DetectionItem(
                            ai_type="count",
                            bbox=full_box,
                            label=f"{display_cls} #{idx_num}",
                            confidence=conf,
                            alert_level="info",
                            color=color,
                            should_record=False,
                        )
                    )

        if extra_allowed:
            prompts = []
            prompt_to_tag = {}
            for key in extra_allowed:
                plist, tag = INDIAN_VEHICLE_PROMPTS[key]
                for p in plist:
                    prompts.append(p)
                    prompt_to_tag[p] = tag

            try:
                with self.lock:
                    wmodel = self._get_world(prompts)
                    wres = wmodel.predict(
                        img,
                        conf=world_thresh,
                        iou=0.45,
                        agnostic_nms=True,
                        imgsz=imgsz,
                        device=self.device,
                        verbose=False,
                    )
                for r in wres:
                    names = r.names
                    for box in r.boxes:
                        conf = float(box.conf[0])
                        if conf < world_thresh:
                            continue
                        raw_p = str(names.get(int(box.cls[0]), "")).lower()
                        tag = prompt_to_tag.get(raw_p, raw_p.upper())
                        x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                        full_box = (x1 + ox, y1 + oy, x2 + ox, y2 + oy)
                        # Avoid double-counting if COCO already boxed the exact same vehicle
                        if any(_iou(full_box, cb) >= 0.50 for cb in coco_vehicle_boxes):
                            continue
                        counters[tag] = counters.get(tag, 0) + 1
                        items.append(
                            DetectionItem(
                                ai_type="count",
                                bbox=full_box,
                                label=f"{tag} #{counters[tag]}",
                                confidence=conf,
                                alert_level="info",
                                color=(0, 215, 255),
                                should_record=False,
                            )
                        )
            except Exception as exc:
                print(f"[COUNT] YOLO-World extra vehicle pass skipped: {exc}")

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        imgsz = 960 if (roi_crop is not None and max(roi_crop.shape[:2]) > 720) else 640
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=imgsz)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=960)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"COUNT: {item.label}", item.confidence, item.color)
