from abc import ABC, abstractmethod
from dataclasses import dataclass
import threading


@dataclass
class DetectionItem:
    ai_type: str
    bbox: tuple[int, int, int, int]
    label: str
    confidence: float
    alert_level: str = "info"          # "info" | "violation" | "known" | "unknown"
    color: tuple[int, int, int] = (0, 255, 0)
    should_record: bool = True


class BaseAIEngine(ABC):
    """Base interface for all AI inference engines."""

    ai_type: str = "base"

    def __init__(self):
        self.lock = threading.Lock()

    @abstractmethod
    def infer_roi(self, roi_crop, offset: tuple[int, int], conf_thresh: float, options: dict) -> list[DetectionItem]:
        pass

    @abstractmethod
    def infer_full(self, frame, conf_thresh: float, options: dict) -> list[DetectionItem]:
        pass

    @abstractmethod
    def extract_captures(self, clean_frame, item: DetectionItem):
        """Returns (detail_crop, context_crop)."""
        pass
