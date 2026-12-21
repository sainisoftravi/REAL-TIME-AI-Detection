import os
import torch
from ultralytics import YOLO, YOLOWorld

from backend.config import MODELS_DIR, DEFAULT_COUNT_CLASSES
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_subject_and_context

COCO_COUNT_CLASSES = {"person", "car", "motorcycle", "bus", "truck", "bicycle"}

# Comprehensive visual + brand prompts so YOLO-World accurately separates:
# - Cars/SUVs (Mahindra, Maruti Suzuki, Volkswagen, Chevrolet, Tesla, Ferrari, etc.)
# - Heavy Cargo Trucks / Lorries (not SUVs!)
# - Auto-Rickshaws (Bajaj, Piaggio, etc.) & E-Rickshaws (Mahindra Treo, battery rickshaws)
# - Scooties (Honda Activa, Vespa, etc.) & Bikes (Kawasaki Ninja, Bajaj Pulsar, Honda, etc.)
WORLD_VEHICLE_PROMPTS = {
    "auto_rickshaw": (
        [
            "auto rickshaw",
            "bajaj re auto rickshaw",
            "piaggio ape auto rickshaw",
            "yellow black tuk tuk",
            "green yellow auto rickshaw",
            "cng auto rickshaw",
            "three wheeler rickshaw",
        ],
        "AUTO",
    ),
    "e_rickshaw": (
        ["electric rickshaw", "e-rickshaw", "battery rickshaw", "toto rickshaw", "open three wheeler rickshaw", "mahindra treo auto"],
        "E-RICKSHAW",
    ),
    "scooty": (
        ["scooty", "honda activa scooter", "vespa scooter", "motor scooter", "moped"],
        "SCOOTY",
    ),
    "car": (
        [
            "car",
            "suv",
            "mahindra scorpio suv",
            "sedan car",
            "hatchback car",
            "maruti suzuki car",
            "volkswagen car",
            "chevrolet car",
            "tesla car",
            "ferrari sports car",
            "jeep",
            "minivan",
        ],
        "CAR",
    ),
    "motorcycle": (
        ["motorcycle", "kawasaki ninja sportbike", "bajaj pulsar motorbike", "honda motorcycle", "royal enfield motorcycle"],
        "BIKE",
    ),
    "truck": (
        ["heavy cargo truck", "freight lorry", "semi truck", "container truck", "dump truck", "box truck"],
        "TRUCK",
    ),
    "bus": (
        ["passenger bus", "city bus", "school bus", "coach bus"],
        "BUS",
    ),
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


def _containment(inner: tuple, outer: tuple) -> float:
    """Fraction of `inner` box area that lies inside `outer` box."""
    ix1 = max(inner[0], outer[0])
    iy1 = max(inner[1], outer[1])
    ix2 = min(inner[2], outer[2])
    iy2 = min(inner[3], outer[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    inner_area = max(1, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return inter / float(inner_area)


class CountingEngine(BaseAIEngine):
    """Real-time People & Vehicle Counting (Person, Car/SUV, Bike, Scooty, Auto-Rickshaw, E-Rickshaw, Bus, Truck, Bicycle)."""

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
        self._cam_frame_idx: dict[str, int] = {}
        self._cam_last_world: dict[str, list[tuple[str, float, tuple[int, int, int, int]]]] = {}

    def _get_world(self, prompts: list[str]):
        if self.world_model is None:
            wname = os.environ.get("WORLD_MODEL_NAME", "yolov8m-worldv2.pt")
            wpath = os.path.join(MODELS_DIR, wname)
            ref = wpath if os.path.exists(wpath) else wname
            print(f"[COUNT] Loading YOLO-World ({ref}) with full global & Indian vehicle taxonomy...")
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
        world_thresh = min(float(options.get("world_confidence", 0.25)), 0.16)

        coco_allowed = allowed & COCO_COUNT_CLASSES
        need_world = any(k in allowed for k in ("auto_rickshaw", "e_rickshaw", "scooty", "truck", "bus"))

        coco_raw: list[tuple[str, float, tuple[int, int, int, int]]] = []
        if coco_allowed:
            with self.lock:
                results = self.model.predict(
                    img,
                    conf=eff_thresh,
                    iou=0.50,
                    agnostic_nms=True,
                    imgsz=imgsz,
                    device=self.device,
                    verbose=False,
                )
            for r in results:
                names = r.names
                for box in r.boxes:
                    conf = float(box.conf[0])
                    if conf < eff_thresh:
                        continue
                    cls_name = str(names.get(int(box.cls[0]), "")).lower()
                    if cls_name not in coco_allowed:
                        continue
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    coco_raw.append((cls_name, conf, (x1 + ox, y1 + oy, x2 + ox, y2 + oy)))

        world_raw: list[tuple[str, float, tuple[int, int, int, int]]] = []
        cam_key = str(options.get("_cam_id") or "default")
        c_idx = self._cam_frame_idx.get(cam_key, 0) + 1
        self._cam_frame_idx[cam_key] = c_idx
        prev_world = self._cam_last_world.get(cam_key, [])
        run_world_now = need_world and (c_idx % 2 == 1 or not prev_world)
        if run_world_now:
            world_keys = [k for k in WORLD_VEHICLE_PROMPTS if k in allowed]
            if "car" not in world_keys and ("truck" in allowed or "bus" in allowed):
                world_keys.append("car")

            prompts = []
            prompt_to_tag = {}
            for key in world_keys:
                plist, tag = WORLD_VEHICLE_PROMPTS[key]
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
                        agnostic_nms=False,
                        imgsz=min(imgsz, 640),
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
                        world_raw.append((tag, conf, (x1 + ox, y1 + oy, x2 + ox, y2 + oy)))
            except Exception as exc:
                print(f"[COUNT] YOLO-World vehicle pass skipped: {exc}")

        # Resolve overlapping YOLO-World hits with domain priority:
        # 1. AUTO / E-RICKSHAW beats CAR/TRUCK/BUS/BIKE unless CAR/TRUCK is >2.2x stronger
        # 2. SCOOTY beats BIKE unless BIKE is >1.8x stronger
        # 3. CAR beats TRUCK unless TRUCK is >1.35x stronger (prevents Scorpio/SUVs from becoming TRUCK)
        def _world_rank_key(item):
            tag, conf, _ = item
            if tag in ("AUTO", "E-RICKSHAW"):
                return conf * 2.2
            if tag == "SCOOTY":
                return conf * 1.8
            if tag == "CAR":
                return conf * 1.35
            return conf

        if run_world_now:
            world_raw.sort(key=_world_rank_key, reverse=True)
            world_kept: list[tuple[str, float, tuple[int, int, int, int]]] = []
            for tag, wconf, wbox in world_raw:
                if any(_iou(wbox, kbox) >= 0.45 for _, _, kbox in world_kept):
                    continue
                world_kept.append((tag, wconf, wbox))
            self._cam_last_world[cam_key] = world_kept
        else:
            world_kept = prev_world if need_world else []

        coco_kept: list[tuple[str, float, tuple[int, int, int, int]]] = []
        for ccls, cconf, cbox in coco_raw:
            replaced = False
            for tag, wconf, wbox in world_kept:
                iou_val = _iou(wbox, cbox)
                inside = _containment(cbox, wbox)
                if tag in ("AUTO", "E-RICKSHAW"):
                    if ccls in ("truck", "bus", "motorcycle", "bicycle") and (iou_val >= 0.35 or inside >= 0.65):
                        replaced = True
                        break
                    if ccls == "car" and (iou_val >= 0.45 or inside >= 0.70) and cconf < 0.85:
                        replaced = True
                        break
                elif tag == "SCOOTY":
                    if ccls in ("motorcycle", "bicycle") and (iou_val >= 0.40 or inside >= 0.70):
                        replaced = True
                        break
                elif tag in ("CAR", "BIKE") and (
                    ("car" in allowed and tag == "CAR") or ("motorcycle" in allowed and tag == "BIKE")
                ):
                    if ccls in ("truck", "bus") and (iou_val >= 0.40 or inside >= 0.65):
                        replaced = True
                        break
            if not replaced:
                coco_kept.append((ccls, cconf, cbox))

        coco_vehicle_boxes = [cbox for ccls, _, cbox in coco_kept if ccls != "person"]
        world_final: list[tuple[str, float, tuple[int, int, int, int]]] = []
        tag_to_allowed_key = {
            "AUTO": "auto_rickshaw",
            "E-RICKSHAW": "e_rickshaw",
            "SCOOTY": "scooty",
            "CAR": "car",
            "BIKE": "motorcycle",
            "TRUCK": "truck",
            "BUS": "bus",
        }
        for tag, wconf, wbox in world_kept:
            akey = tag_to_allowed_key.get(tag)
            if akey and akey not in allowed:
                continue
            if any(_iou(wbox, cb) >= 0.45 for cb in coco_vehicle_boxes):
                continue
            world_final.append((tag, wconf, wbox))

        items = []
        counters: dict[str, int] = {}

        for cls_name, conf, full_box in coco_kept:
            display_cls = "BIKE" if cls_name == "motorcycle" else cls_name.upper()
            counters[display_cls] = counters.get(display_cls, 0) + 1
            is_person = cls_name == "person"
            color = (80, 220, 255) if is_person else (0, 230, 140)
            items.append(
                DetectionItem(
                    ai_type="count",
                    bbox=full_box,
                    label=f"{display_cls} #{counters[display_cls]}",
                    confidence=conf,
                    alert_level="info",
                    color=color,
                    should_record=False,
                )
            )

        for tag, conf, full_box in world_final:
            counters[tag] = counters.get(tag, 0) + 1
            color = (0, 230, 140) if tag in ("CAR", "BIKE", "TRUCK", "BUS") else (0, 215, 255)
            items.append(
                DetectionItem(
                    ai_type="count",
                    bbox=full_box,
                    label=f"{tag} #{counters[tag]}",
                    confidence=conf,
                    alert_level="info",
                    color=color,
                    should_record=False,
                )
            )

        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options, imgsz=640)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options, imgsz=640)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_subject_and_context(clean_frame, item.bbox, f"COUNT: {item.label}", item.confidence, item.color)
