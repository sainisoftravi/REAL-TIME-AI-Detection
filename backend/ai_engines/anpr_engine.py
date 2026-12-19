import re
import cv2
from fast_alpr import ALPR

from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_plate_and_vehicle


def _box_iou(a: tuple, b: tuple) -> float:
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


class ANPREngine(BaseAIEngine):
    """Car/Bus + Auto-Rickshaw/E-Rickshaw + 2-line Bike/Scooty License Plate Recognition."""

    ai_type = "anpr"

    def __init__(self):
        super().__init__()
        print("[ANPR] Loading YOLOv9 + OCR models on GPU...")
        self.alpr = ALPR(
            detector_model="yolo-v9-t-640-license-plate-end2end",
            detector_conf_thresh=0.05,
            ocr_model="cct-s-v2-global-model",
            detector_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
            ocr_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )

    @staticmethod
    def _parse(preds, ox: int, oy: int, scale: float, conf_thresh: float) -> list[DetectionItem]:
        items = []
        for res in preds:
            box = res.detection.bounding_box
            x1 = int(box.x1 / scale) + ox
            y1 = int(box.y1 / scale) + oy
            x2 = int(box.x2 / scale) + ox
            y2 = int(box.y2 / scale) + oy

            raw_txt = res.ocr.text if (res.ocr and res.ocr.text) else ""
            plate_text = re.sub(r"[^A-Z0-9]", "", raw_txt.upper())
            if res.ocr and res.ocr.confidence is not None:
                c = res.ocr.confidence
                conf = (sum(c) / len(c)) if isinstance(c, list) and c else float(c or 0.0)
            else:
                conf = 0.0

            is_valid = bool(plate_text and len(plate_text) >= 4 and conf >= conf_thresh)
            items.append(
                DetectionItem(
                    ai_type="anpr",
                    bbox=(x1, y1, x2, y2),
                    label=plate_text if is_valid else "",
                    confidence=conf,
                    alert_level="info",
                    color=(0, 255, 0) if is_valid else (0, 220, 255),
                    should_record=is_valid,
                )
            )
        return items

    @staticmethod
    def _merge_items(primary: list[DetectionItem], secondary: list[DetectionItem]) -> list[DetectionItem]:
        merged = list(primary)
        for cand in secondary:
            matched_idx = None
            for idx, existing in enumerate(merged):
                if _box_iou(cand.bbox, existing.bbox) >= 0.35:
                    matched_idx = idx
                    break
            if matched_idx is None:
                merged.append(cand)
            else:
                ex = merged[matched_idx]
                if (cand.should_record and not ex.should_record) or (
                    cand.should_record == ex.should_record and cand.confidence > ex.confidence
                ):
                    merged[matched_idx] = cand
        return merged

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        if roi_crop is None or roi_crop.size == 0:
            return []
        rh, rw = roi_crop.shape[:2]
        ox, oy = offset
        with self.lock:
            items = self._parse(self.alpr.predict(roi_crop), ox, oy, 1.0, conf_thresh)
            if rw < 800 and rh < 600:
                up_roi = cv2.resize(roi_crop, (rw * 2, rh * 2), interpolation=cv2.INTER_CUBIC)
                up_items = self._parse(self.alpr.predict(up_roi), ox, oy, 2.0, conf_thresh)
                items = self._merge_items(items, up_items)
        return items

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if frame is None or frame.size == 0:
            return []
        h, w = frame.shape[:2]
        with self.lock:
            items = self._parse(self.alpr.predict(frame), 0, 0, 1.0, conf_thresh)
            if w > 160 and h > 160:
                # Always run a 2x zoomed lower-road pass so small auto-rickshaw, bike & scooty
                # plates are caught even when larger car plates are also present in the frame.
                y_off = h // 4
                zoom_crop = frame[y_off:h, 0:w]
                zh, zw = zoom_crop.shape[:2]
                up_crop = cv2.resize(zoom_crop, (zw * 2, zh * 2), interpolation=cv2.INTER_CUBIC)
                zoom_items = self._parse(self.alpr.predict(up_crop), 0, y_off, 2.0, conf_thresh)
                items = self._merge_items(items, zoom_items)
        return items

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_plate_and_vehicle(clean_frame, item.bbox, item.label, item.confidence)
