import os
import cv2
import numpy as np
from insightface.app import FaceAnalysis
from hsemotion_onnx.facial_emotions import HSEmotionRecognizer

from backend.config import MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_face_and_context

EMOTION_COLORS = {
    "ANGRY": (0, 60, 255),
    "FEAR": (0, 140, 255),
    "DISGUST": (180, 60, 255),
    "SAD": (255, 160, 60),
    "HAPPY": (0, 220, 120),
    "SURPRISE": (0, 220, 255),
    "CONTEMPT": (140, 180, 255),
    "NEUTRAL": (200, 200, 200),
}


class EmotionEngine(BaseAIEngine):
    """Real-time Facial Emotion Recognition (Happy, Sad, Angry, Neutral, Surprise, Fear)."""

    ai_type = "emotion"

    def __init__(self):
        super().__init__()
        print("[EMOTION] Loading InsightFace + HSEmotion ONNX...")
        self.face_app = FaceAnalysis(
            name=os.environ.get("FR_MODEL_NAME", "buffalo_l"),
            root=MODELS_DIR,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.face_app.prepare(ctx_id=0, det_size=(1280, 1280), det_thresh=0.38)
        self.recognizer = HSEmotionRecognizer(model_name="enet_b0_8_best_vgaf")

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []

        h, w = img.shape[:2]
        with self.lock:
            faces = self.face_app.get(img)

        items = []
        det_floor = min(conf_thresh, 0.48)

        for f in faces:
            det_score = float(getattr(f, "det_score", 0.9))
            if det_score < det_floor:
                continue
            x1, y1, x2, y2 = [int(v) for v in f.bbox]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if (x2 - x1) < 18 or (y2 - y1) < 18:
                continue

            face_bgr = img[y1:y2, x1:x2]
            face_rgb = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2RGB)
            with self.lock:
                emotion, scores = self.recognizer.predict_emotions(face_rgb, logits=False)

            label = str(emotion).upper()
            emo_conf = float(np.max(scores)) if scores is not None and len(scores) else det_score
            if emo_conf < min(conf_thresh, 0.45):
                continue

            color = EMOTION_COLORS.get(label, (200, 200, 200))
            alert = "violation" if label == "ANGRY" else "info"

            items.append(
                DetectionItem(
                    ai_type="emotion",
                    bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                    label=label,
                    confidence=emo_conf,
                    alert_level=alert,
                    color=color,
                    should_record=True,
                )
            )
        return items

    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(roi_crop, offset[0], offset[1], conf_thresh, options)

    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        return self._run(frame, 0, 0, conf_thresh, options)

    def extract_captures(self, clean_frame, item: DetectionItem):
        return extract_face_and_context(clean_frame, item.bbox, f"MOOD: {item.label}", item.confidence, item.color)
