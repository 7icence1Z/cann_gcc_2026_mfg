"""Local camera/video FER server."""

from __future__ import annotations

import asyncio
import cv2


class FERLocalServer:
    def __init__(self, runtime, source=0, show_window: bool = False, max_frames: int | None = None, frame_skip: int = 1):
        self.runtime = runtime
        self.source = source
        self.show_window = show_window
        self.max_frames = max_frames
        self.frame_skip = frame_skip

    def run(self):
        asyncio.run(self._run_async())

    async def _run_async(self):
        print("=" * 60)
        print("FERquick Local Inference Server")
        print("=" * 60)
        print(f"[INFO] Source: {self.source}")
        print(f"[INFO] Show window: {self.show_window}")
        if self.max_frames:
            print(f"[INFO] Max frames: {self.max_frames}")
        if self.frame_skip > 1:
            print(f"[INFO] Frame skip: {self.frame_skip}")
        print("[INFO] Press Ctrl+C (or 'q' in window) to stop\n")

        self.runtime.initialize()
        await self.runtime.start_processing(source="local")

        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open source: {self.source}")

        frame_index = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok or frame is None:
                    print("[INFO] End of stream")
                    break

                result = await self.runtime.process_bgr_frame(frame, source="local") if frame_index % self.frame_skip == 0 else None
                if self.show_window:
                    display = frame.copy()
                    if result:
                        for face in result.get("faces", []):
                            x1, y1, x2, y2 = [int(v) for v in face["bbox"]]
                            cv2.rectangle(display, (x1, y1), (x2, y2), (0, 255, 0), 2)
                            text = f'{face["emotion"]["label"]}:{face["emotion"]["score"]:.2f}'
                            cv2.putText(display, text, (x1, max(0, y1 - 8)),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
                    cv2.imshow("FERquick Local", display)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break

                frame_index += 1
                if self.max_frames and frame_index >= self.max_frames:
                    break
        finally:
            cap.release()
            if self.show_window:
                cv2.destroyAllWindows()
            await self.runtime.stop_processing(source="local")
            await self.runtime.shutdown()
