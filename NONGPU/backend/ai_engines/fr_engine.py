import os
import json
import time
import uuid
import threading
import cv2
import numpy as np
from insightface.app import FaceAnalysis

from backend.config import FACE_DIR, MODELS_DIR
from backend.ai_engines.base import BaseAIEngine, DetectionItem
from backend.core.roi_utils import extract_face_and_context
from backend.core.reverse_face_lookup import identify_face_bytes
from backend.core.web_face_fetcher import fetch_candidate_face_urls, download_image_bytes

GALLERY_PATH = os.path.join(FACE_DIR, "gallery.json")


class FaceRecognitionEngine(BaseAIEngine):
    """Real-time Face Detection & ArcFace Gallery Matching."""

    ai_type = "fr"

    def __init__(self):
        super().__init__()
        self.gallery_lock = threading.Lock()
        self.gallery = []
        self._unknown_lock = threading.Lock()
        self._unknown_cache: list[tuple[np.ndarray, float]] = []
        self._seeded_names: set[str] = set()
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
        anchor_sim_min: float = 0.0,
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

        if dedup_sim > 0.0 or anchor_sim_min > 0.0:
            clean_name = name.strip().lower()
            with self.gallery_lock:
                same_person_sims = [
                    float(np.dot(emb, g["vec"]))
                    for g in self.gallery
                    if g["name"].strip().lower() == clean_name
                ]
            if same_person_sims:
                if dedup_sim > 0.0 and max(same_person_sims) >= dedup_sim:
                    raise ValueError("Duplicate angle already enrolled")
                if anchor_sim_min > 0.0 and max(same_person_sims) < anchor_sim_min:
                    raise ValueError("Face does not match primary portrait of this person")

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

    def rename_face(self, face_id: str, new_name: str) -> bool:
        clean = new_name.strip()
        if not clean:
            return False
        with self.gallery_lock:
            for g in self.gallery:
                if g["id"] == face_id:
                    g["name"] = clean
                    self._save_gallery()
                    return True
            return False

    def delete_person(self, person_name: str) -> int:
        target = person_name.strip().lower()
        if not target:
            return 0
        with self.gallery_lock:
            kept = []
            removed = 0
            for g in self.gallery:
                if g["name"].strip().lower() == target:
                    removed += 1
                    img_path = os.path.join(FACE_DIR, g["image"])
                    if os.path.exists(img_path):
                        os.remove(img_path)
                else:
                    kept.append(g)
            self.gallery = kept
            self._save_gallery()
            return removed

    @staticmethod
    def _is_side_profile(face) -> bool:
        """Detects 3/4 or side-profile yaw from InsightFace 5-point landmarks (eyes + nose)."""
        kps = getattr(face, "kps", None)
        if kps is None or len(kps) < 3:
            return False
        le_x, re_x, nose_x = float(kps[0][0]), float(kps[1][0]), float(kps[2][0])
        eye_dist = abs(re_x - le_x)
        if eye_dist < 4.0:
            return True
        mid_x = 0.5 * (le_x + re_x)
        yaw_asym = abs(nose_x - mid_x) / eye_dist
        return yaw_asym >= 0.34

    def _match(self, emb: np.ndarray, threshold: float, is_side_profile: bool = False):
        with self.gallery_lock:
            if not self.gallery:
                return "UNKNOWN", 0.0, False
            per_person_best: dict[str, float] = {}
            for g in self.gallery:
                sim = float(np.dot(emb, g["vec"]))
                pname = g["name"]
                if sim > per_person_best.get(pname, -1.0):
                    per_person_best[pname] = sim
            ranked = sorted(per_person_best.items(), key=lambda x: x[1], reverse=True)
            best_name, best_sim = ranked[0]
            second_sim = ranked[1][1] if len(ranked) > 1 else 0.0

            if best_sim >= threshold:
                return best_name, best_sim, True
            if is_side_profile:
                side_thresh = max(0.34, threshold - 0.08)
                margin_ok = (len(ranked) == 1) or ((best_sim - second_sim) >= 0.07)
                if best_sim >= side_thresh and margin_ok:
                    return best_name, best_sim, True
            return "UNKNOWN", max(0.0, best_sim), False

    def auto_seed_names(self, names: list[str], samples_per_person: int = 3):
        """Background-fetches & enrolls public figures (e.g. from YouTube titles) once per name."""
        to_fetch = []
        with self._unknown_lock:
            for n in names:
                low = n.strip().lower()
                if low and low not in self._seeded_names:
                    self._seeded_names.add(low)
                    to_fetch.append(n.strip())
        if not to_fetch:
            return

        def _worker():
            for person_name in to_fetch:
                with self.gallery_lock:
                    already = sum(1 for g in self.gallery if g["name"].strip().lower() == person_name.lower())
                if already >= samples_per_person:
                    continue
                urls = fetch_candidate_face_urls(person_name, max_urls=14)
                added = 0
                for u in urls:
                    if already + added >= samples_per_person:
                        break
                    img_b = download_image_bytes(u)
                    if not img_b:
                        continue
                    try:
                        self.enroll_face(person_name, img_b, require_single_face=True, min_face_px=56, min_det_score=0.60, dedup_sim=0.92)
                        added += 1
                    except ValueError:
                        continue
                if added:
                    print(f"[FR-AUTO] Auto-seeded {added} face(s) for '{person_name}' from YouTube/Web.", flush=True)

        threading.Thread(target=_worker, daemon=True).start()

    def _schedule_unknown_identify(self, img: np.ndarray, bbox: tuple[int, int, int, int], emb: np.ndarray):
        """Deduplicates unknown face embeddings and runs reverse image search in a background thread."""
        now = time.time()
        with self._unknown_lock:
            self._unknown_cache = [(v, ts, ok_flag) for v, ts, ok_flag in self._unknown_cache if (now - ts) < (300.0 if ok_flag else 20.0)]
            if len(self._unknown_cache) > 80:
                self._unknown_cache = self._unknown_cache[-40:]
            for idx, (prev_emb, ts, ok_flag) in enumerate(self._unknown_cache):
                if float(np.dot(emb, prev_emb)) >= 0.55:
                    return
            cache_idx = len(self._unknown_cache)
            self._unknown_cache.append((emb, now, False))

        ih, iw = img.shape[:2]
        x1, y1, x2, y2 = bbox
        fw, fh = max(1, x2 - x1), max(1, y2 - y1)
        # Tight padding avoids accidentally including a neighboring person's face
        pad_x, pad_y = int(fw * 0.15), int(fh * 0.20)
        cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
        cx2, cy2 = min(iw, x2 + pad_x), min(ih, y2 + pad_y)
        crop = img[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            return
        ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        if not ok:
            return
        crop_bytes = buf.tobytes()

        def _lookup():
            try:
                person_name = identify_face_bytes(crop_bytes)
                if not person_name:
                    return
                with self._unknown_lock:
                    if cache_idx < len(self._unknown_cache):
                        self._unknown_cache[cache_idx] = (emb, time.time(), True)
                print(f"[FR-AUTO] Reverse search identified unknown face as: {person_name}", flush=True)
                try:
                    self.enroll_face(person_name, crop_bytes, require_single_face=False, min_face_px=36, min_det_score=0.45, dedup_sim=0.92)
                except ValueError:
                    pass
                self.auto_seed_names([person_name], samples_per_person=3)
            except Exception as exc:
                print(f"[FR-AUTO] Reverse lookup error: {exc}")

        threading.Thread(target=_lookup, daemon=True).start()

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
            emb = f.normed_embedding.astype(np.float32)
            is_side = self._is_side_profile(f)
            name, sim, matched = self._match(emb, fr_thresh, is_side_profile=is_side)
            if not matched and options.get("fr_auto_identify", True):
                if det_score >= 0.60 and (x2 - x1) >= 48 and (y2 - y1) >= 48:
                    self._schedule_unknown_identify(img, (x1, y1, x2, y2), emb)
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
