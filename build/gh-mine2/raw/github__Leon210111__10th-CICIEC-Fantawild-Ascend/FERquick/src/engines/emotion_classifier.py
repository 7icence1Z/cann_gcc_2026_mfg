"""Emotion classifier engine."""

from __future__ import annotations

from typing import Any

import numpy as np

import src.config as cfg
from src.engines.base import BaseACLEngine


class EmotionClassifierEngine(BaseACLEngine):
    """Emotion classifier that consumes DVPP-cropped NV12 face tensors."""

    def __init__(self, model_path: str, labels: list[str] | None = None, use_aipp: bool = True):
        super().__init__(model_path)
        self.labels = labels or cfg.EMOTION_LABELS
        self.use_aipp = use_aipp
        self.input_w = cfg.EMOTION_INPUT_W
        self.input_h = cfg.EMOTION_INPUT_H

    def classify_nv12(self, face_nv12: np.ndarray) -> dict[str, Any]:
        if not self.use_aipp:
            raise RuntimeError(
                "The loaded emotion model is configured without AIPP, but the "
                "runtime is passing DVPP NV12 crops. Use an AIPP-enabled RGB ENet OM."
            )
        outputs = self.infer([face_nv12])
        logits = np.array(outputs[0]).reshape(-1)
        probs = self._softmax(logits)
        index = int(np.argmax(probs))
        return {
            "label_index": index,
            "label": self.labels[index] if index < len(self.labels) else f"class_{index}",
            "score": float(probs[index]),
            "scores": [float(x) for x in probs],
            "logits": [float(x) for x in logits],
        }

    @staticmethod
    def _softmax(logits: np.ndarray) -> np.ndarray:
        logits = logits - np.max(logits)
        exp = np.exp(logits)
        return exp / np.sum(exp)
