import threading
from backend.ai_engines.base import BaseAIEngine


class AIRegistry:
    """Lazy-loads and shares AI engine instances across all CameraWorkers."""

    def __init__(self):
        self._lock = threading.Lock()
        self._engines: dict[str, BaseAIEngine] = {}
        self._errors: dict[str, str] = {}

    def is_loaded(self, ai_type: str) -> bool:
        return ai_type in self._engines

    def get_error(self, ai_type: str) -> str | None:
        return self._errors.get(ai_type)

    def get(self, ai_type: str) -> BaseAIEngine:
        with self._lock:
            if ai_type not in self._engines:
                try:
                    if ai_type == "anpr":
                        from backend.ai_engines.anpr_engine import ANPREngine
                        self._engines[ai_type] = ANPREngine()
                    elif ai_type == "ppe":
                        from backend.ai_engines.ppe_engine import PPEEngine
                        self._engines[ai_type] = PPEEngine()
                    elif ai_type == "object":
                        from backend.ai_engines.object_engine import ObjectDetectionEngine
                        self._engines[ai_type] = ObjectDetectionEngine()
                    elif ai_type == "fr":
                        from backend.ai_engines.fr_engine import FaceRecognitionEngine
                        self._engines[ai_type] = FaceRecognitionEngine()
                    elif ai_type == "count":
                        from backend.ai_engines.counting_engine import CountingEngine
                        self._engines[ai_type] = CountingEngine()
                    elif ai_type == "fire":
                        from backend.ai_engines.fire_engine import FireEngine
                        self._engines[ai_type] = FireEngine()
                    elif ai_type == "weapon":
                        from backend.ai_engines.weapon_engine import WeaponEngine
                        self._engines[ai_type] = WeaponEngine()
                    elif ai_type == "emotion":
                        from backend.ai_engines.emotion_engine import EmotionEngine
                        self._engines[ai_type] = EmotionEngine()
                    elif ai_type == "behavior":
                        from backend.ai_engines.behavior_engine import BehaviorFightEngine
                        self._engines[ai_type] = BehaviorFightEngine()
                    elif ai_type == "traffic":
                        from backend.ai_engines.traffic_engine import TrafficEngine
                        self._engines[ai_type] = TrafficEngine(registry=self)
                    elif ai_type == "parking":
                        from backend.ai_engines.parking_engine import ParkingEngine
                        self._engines[ai_type] = ParkingEngine(registry=self)
                    elif ai_type == "intrusion":
                        from backend.ai_engines.intrusion_engine import IntrusionEngine
                        self._engines[ai_type] = IntrusionEngine()
                    elif ai_type == "in_out":
                        from backend.ai_engines.in_out_engine import InOutCountingEngine
                        self._engines[ai_type] = InOutCountingEngine()
                    else:
                        raise ValueError(f"Unknown AI module: {ai_type}")
                    self._errors.pop(ai_type, None)
                except Exception as exc:
                    self._errors[ai_type] = str(exc)
                    raise
            return self._engines[ai_type]

    def preload(self, ai_types: list[str]):
        for t in ai_types:
            try:
                self.get(t)
            except Exception as exc:
                print(f"[WARN] Failed to preload AI module '{t}': {exc}")
