"""Shared geometry and result context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LetterboxParams:
    source_width: int
    source_height: int
    target_width: int
    target_height: int
    resized_width: int
    resized_height: int
    pad_left: int
    pad_right: int
    pad_top: int
    pad_bottom: int
    scale_x: float
    scale_y: float

    @classmethod
    def from_frame_shape(
        cls,
        frame_shape: tuple[int, ...],
        target_width: int,
        target_height: int,
        alignment: int = 1,
    ) -> "LetterboxParams":
        source_height, source_width = frame_shape[:2]
        scale = min(target_width / source_width, target_height / source_height)
        resized_width = int(round(source_width * scale))
        resized_height = int(round(source_height * scale))

        if alignment > 1:
            resized_width = max(alignment, resized_width - resized_width % alignment)
            resized_height = max(alignment, resized_height - resized_height % alignment)

        total_pad_x = target_width - resized_width
        total_pad_y = target_height - resized_height
        pad_left = total_pad_x // 2
        pad_top = total_pad_y // 2
        if alignment > 1:
            pad_left -= pad_left % alignment
            pad_top -= pad_top % alignment
        pad_right = total_pad_x - pad_left
        pad_bottom = total_pad_y - pad_top

        return cls(
            source_width=source_width,
            source_height=source_height,
            target_width=target_width,
            target_height=target_height,
            resized_width=resized_width,
            resized_height=resized_height,
            pad_left=pad_left,
            pad_right=pad_right,
            pad_top=pad_top,
            pad_bottom=pad_bottom,
            scale_x=resized_width / source_width,
            scale_y=resized_height / source_height,
        )

    def map_x_to_source(self, x: float) -> float:
        return (x - self.pad_left) / self.scale_x

    def map_y_to_source(self, y: float) -> float:
        return (y - self.pad_top) / self.scale_y

    def to_payload(self) -> dict[str, Any]:
        return {
            "source_width": self.source_width,
            "source_height": self.source_height,
            "target_width": self.target_width,
            "target_height": self.target_height,
            "resized_width": self.resized_width,
            "resized_height": self.resized_height,
            "scale_x": round(self.scale_x, 8),
            "scale_y": round(self.scale_y, 8),
            "pad_left": self.pad_left,
            "pad_right": self.pad_right,
            "pad_top": self.pad_top,
            "pad_bottom": self.pad_bottom,
        }


@dataclass
class RuntimeState:
    is_running: bool = False
    is_processing: bool = False
    frame_count: int = 0
    start_time: float | None = None
