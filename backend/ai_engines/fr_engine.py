import os
import json
import uuid
import threading
import cv2
import numpy as np
from insightface.app import FaceAnalysis

from backend.config import FACE_DIR, MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_face_and_context

GALLERY_PATH = os.path.join(FACE_DIR, "gallery.json")


class FaceRecognitionEngine(BaseAIEngine):
    """Real-time Face Detection & ArcFace Gallery Matching."""

    ai_type = "fr"

    def __init__(self):
        super().__init__()
        self.gallery_lock = threading.Lock()
        self.gallery = []
        print("[FR] Loading InsightFace buffalo_l on GPU...")
        self.app = FaceAnalysis(
            name=os.environ.get("FR_MODEL_NAME", "buffalo_l"),
            root=MODELS_DIR,
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=0, det_size=(1280, 1280), det_thresh=0.38)
        self._load_gallery()

    def _load_gallery(self):
        if os.path.exists(GALLERY_PATH):
            with open(GALLERY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            for entry in data:
                entry["vec"] = np.array(entry["embedding"], dtype=np.float32)
            self.gallery = data
        else:
            self.gallery = []

    def _save_gallery(self):
        serializable = [
            {"id": g["id"], "name": g["name"], "image": g["image"], "embedding": g["embedding"]}
            for g in self.gallery
        ]
        with open(GALLERY_PATH, "w", encoding="utf-8") as f:
            json.dump(serializable, f, indent=2)

    def list_faces(self):
        with self.gallery_lock:
            return [{"id": g["id"], "name": g["name"], "image_url": f"/face_gallery/{g['image']}"} for g in self.gallery]

    def enroll_face(
        self,
        name: str,
        image_bytes: bytes,
        require_single_face: bool = False,
        min_face_px: int = 40,
        min_det_score: float = 0.45,
        dedup_sim: float = 0.0,
    ) -> dict:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Invalid image file")

        with self.lock:
            faces = self.app.get(img)
        if not faces:
            raise ValueError("No face detected in the uploaded image")
        if require_single_face and len(faces) > 1:
            raise ValueError(f"Multiple faces ({len(faces)}) found; skipped group photo")

        face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        fw = float(face.bbox[2] - face.bbox[0])
        fh = float(face.bbox[3] - face.bbox[1])
        det_score = float(getattr(face, "det_score", 1.0))
        if fw < min_face_px or fh < min_face_px or det_score < min_det_score:
            raise ValueError("Face too small or unclear")

        emb = face.normed_embedding.astype(np.float32)

        if dedup_sim > 0.0:
            clean_name = name.strip().lower()
            with self.gallery_lock:
                for g in self.gallery:
                    if g["name"].strip().lower() == clean_name and float(np.dot(emb, g["vec"])) >= dedup_sim:
                        raise ValueError("Duplicate angle already enrolled")

        face_id = f"face-{uuid.uuid4().hex[:8]}"
        filename = f"{face_id}.jpg"
        cv2.imwrite(os.path.join(FACE_DIR, filename), img)

        entry = {
            "id": face_id,
            "name": name.strip(),
            "image": filename,
            "embedding": emb.tolist(),
            "vec": emb,
        }
        with self.gallery_lock:
            self.gallery.append(entry)
            self._save_gallery()
        return {"id": face_id, "name": entry["name"], "image_url": f"/face_gallery/{filename}"}

    def delete_face(self, face_id: str) -> bool:
        with self.gallery_lock:
            kept = []
            removed = False
            for g in self.gallery:
                if g["id"] == face_id:
                    removed = True
                    img_path = os.path.join(FACE_DIR, g["image"])
                    if os.path.exists(img_path):
                        os.remove(img_path)
                else:
                    kept.append(g)
            self.gallery = kept
            self._save_gallery()
            return removed

    def _match(self, emb: np.ndarray, threshold: float):
        with self.gallery_lock:
            if not self.gallery:
                return "UNKNOWN", 0.0, False
            best_name = "UNKNOWN"
            best_sim = -1.0
            for g in self.gallery:
                sim = float(np.dot(emb, g["vec"]))
                if sim > best_sim:
                    best_sim = sim
                    best_name = g["name"]
            if best_sim >= threshold:
                return best_name, best_sim, True
            return "UNKNOWN", max(0.0, best_sim), False

    def _run(self, img, ox: int, oy: int, conf_thresh: float, options: dict) -> list[DetectionItem]:
        if img is None or img.size == 0:
            return []
        fr_thresh = float(options.get("fr_threshold", 0.45))
        with self.lock:
            faces = self.app.get(img)

        det_floor = min(conf_thresh, 0.48)
        items = []
        for f in faces:
            det_score = float(getattr(f, "det_score", 0.9))
            if det_score < det_floor:
                continue
            x1, y1, x2, y2 = [int(v) for v in f.bbox]
            if (x2 - x1) < 16 or (y2 - y1) < 16:
                continue
            name, sim, matched = self._match(f.normed_embedding.astype(np.float32), fr_thresh)
            color = (255, 130, 80) if matched else (180, 180, 255)
            items.append(
                DetectionItem(
                    ai_type="fr",
                    bbox=(x1 + ox, y1 + oy, x2 + ox, y2 + oy),
                    label=name,
                    confidence=sim if matched else det_score,
                    alert_level="known" if matched else "unknown",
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
        return extract_face_and_context(clean_frame, item.bbox, f"FR: {item.label}", item.confidence, item.color)
