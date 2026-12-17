import re
import cv2
from fast_alpr import ALPR

from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_plate_and_vehicle


class ANPREngine(BaseAIEngine):
    """Car/Bus + 2-line Bike/Scooty License Plate Recognition."""

    ai_type = "anpr"

    def __init__(self):
        super().__init__()
        print("[ANPR] Loading YOLOv9 + OCR models on GPU...")
        self.alpr = ALPR(
            detector_model="yolo-v9-t-640-license-plate-end2end",
            detector_conf_thresh=0.06,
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

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        if roi_crop is None or roi_crop.size == 0:
            return []
        rh, rw = roi_crop.shape[:2]
        ox, oy = offset
        with self.lock:
            items = self._parse(self.alpr.predict(roi_crop), ox, oy, 1.0, conf_thresh)
            if not items and rw < 700 and rh < 500:
                up_roi = cv2.resize(roi_crop, (rw * 2, rh * 2), interpolation=cv2.INTER_CUBIC)
                items = self._parse(self.alpr.predict(up_roi), ox, oy, 2.0, conf_thresh)
        return items

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if frame is None or frame.size == 0:
            return []
        h, w = frame.shape[:2]
        with self.lock:
            items = self._parse(self.alpr.predict(frame), 0, 0, 1.0, conf_thresh)
            if not items and w > 160 and h > 160:
                x_off, y_off = w // 5, h // 4
                zoom_crop = frame[y_off : h - (h // 12), x_off : w - x_off]
                zh, zw = zoom_crop.shape[:2]
                up_crop = cv2.resize(zoom_crop, (int(zw * 1.5), int(zh * 1.5)), interpolation=cv2.INTER_CUBIC)
                items = self._parse(self.alpr.predict(up_crop), x_off, y_off, 1.5, conf_thresh)
        return items

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_plate_and_vehicle(clean_frame, item.bbox, item.label, item.confidence)
