from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from PIL import Image

from desktop.engine.feature_extractor import extract_features


ActivityLabel = Literal["productive", "media", "gaming"]


@dataclass(frozen=True)
class ActivityClassification:
    label: ActivityLabel
    confidence: float


class ActivityClassifier:
    """Adapter for a future model; no unsupported classification is guessed."""

    def __init__(
        self,
        predictor: Callable[[dict[str, float | int]], ActivityClassification] | None = None,
    ):
        self.predictor = predictor

    def classify(self, image: Image.Image) -> ActivityClassification:
        if self.predictor is None:
            raise RuntimeError("No activity model is configured.")
        result = self.predictor(extract_features(image))
        if result.label not in ("productive", "media", "gaming"):
            raise ValueError("Classifier returned an unsupported activity label.")
        if not 0 <= result.confidence <= 1:
            raise ValueError("Classifier confidence must be between 0 and 1.")
        return result
