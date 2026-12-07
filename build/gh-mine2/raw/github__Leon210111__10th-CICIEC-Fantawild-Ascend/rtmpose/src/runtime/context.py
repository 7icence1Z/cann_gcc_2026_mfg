from __future__ import annotations
from dataclasses import dataclass


@dataclass
class RuntimeState:
    is_running: bool = False
    is_processing: bool = False
    frame_count: int = 0
    start_time: float | None = None
