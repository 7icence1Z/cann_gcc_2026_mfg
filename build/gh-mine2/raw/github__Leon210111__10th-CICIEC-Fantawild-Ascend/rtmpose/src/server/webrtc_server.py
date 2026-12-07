"""WebRTC video ingress server."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

import numpy as np

try:
    from aiortc import (
        RTCPeerConnection,
        RTCSessionDescription,
        RTCConfiguration,
        RTCIceServer,
    )

    AIORTC_AVAILABLE = True
except ImportError:
    AIORTC_AVAILABLE = False

from src.runtime import PosePipelineRuntime

# 若日志里没有这一行，说明进程用的不是这份源码（或未重启）。
WEBRTC_INGRESS_REV = "rtmpose-webrtc-plane-rows-20260428"


def _ffmpeg_video_plane_to_ndarray(plane) -> np.ndarray:
    """Map one FFmpeg video plane to 2-D uint8; never trust plane.height alone."""
    line_size = int(plane.line_size)
    crop_w = int(plane.width)
    if line_size <= 0 or crop_w <= 0:
        raise ValueError(f"invalid plane stride/width: line_size={line_size}, width={crop_w}")

    # Prefer buffer views that match the actual mapping size.
    try:
        array = np.frombuffer(memoryview(plane), dtype=np.uint8)
    except Exception:
        tobytes = getattr(plane, "tobytes", None)
        if callable(tobytes):
            array = np.frombuffer(tobytes(), dtype=np.uint8)
        else:
            array = np.frombuffer(bytes(plane), dtype=np.uint8)

    rows = array.size // line_size
    if rows * line_size != array.size:
        raise ValueError(
            f"invalid plane buffer: size={array.size}, line_size={line_size}"
        )
    decl_h = int(plane.height)
    if rows != decl_h:
        print(
            f"[WARNING] NV12 plane meta mismatch: declared_height={decl_h}, "
            f"buffer_rows={rows}, line_size={line_size}, width={crop_w}",
            flush=True,
        )
    out = array.reshape(rows, line_size)
    if crop_w > out.shape[1]:
        raise ValueError(
            f"plane width {crop_w} exceeds line_size {out.shape[1]}"
        )
    return out[:, :crop_w].copy()


# Backwards-compatible name
_nv12_plane_to_ndarray = _ffmpeg_video_plane_to_ndarray


class RTMPoseWebRTCServer:
    def __init__(self, runtime: PosePipelineRuntime, stun_urls: Optional[list[str]] = None):
        self.runtime = runtime
        self.stun_urls = stun_urls or []
        self.pcs: set[Any] = set()
        self._track_tasks: set[asyncio.Task] = set()
        self._pc_lock: Optional[asyncio.Lock] = None
        print(f"[INFO] {WEBRTC_INGRESS_REV} webrtc_server={__file__}", flush=True)

    def _ensure_async_state(self):
        if self._pc_lock is None:
            self._pc_lock = asyncio.Lock()

    @staticmethod
    def _extract_video_codecs(sdp: str) -> list[str]:
        codecs: list[str] = []
        video_payload_types: list[str] = []
        current_media: Optional[str] = None

        for raw_line in sdp.splitlines():
            line = raw_line.strip()
            if line.startswith("m="):
                parts = line.split()
                current_media = parts[0][2:] if parts else None
                if current_media == "video":
                    video_payload_types = parts[3:]
                continue

            if current_media != "video":
                continue

            match = re.match(r"a=rtpmap:(\d+)\s+([A-Za-z0-9_\-]+)/", line)
            if not match:
                continue

            payload_type, codec_name = match.groups()
            if payload_type in video_payload_types and codec_name not in codecs:
                codecs.append(codec_name)

        return codecs

    @property
    def available(self) -> bool:
        return AIORTC_AVAILABLE

    async def handle_offer(self, params: dict[str, Any]) -> dict[str, str]:
        if not AIORTC_AVAILABLE:
            raise RuntimeError("aiortc not installed")

        offer_sdp: Optional[str]
        offer_type: Optional[str]

        if isinstance(params.get("sdp"), str):
            offer_sdp = params["sdp"]
            offer_type = params.get("type", "offer")
        elif isinstance(params.get("offer"), dict):
            offer_sdp = params["offer"].get("sdp")
            offer_type = params["offer"].get("type", "offer")
        else:
            raise ValueError("Missing sdp in request body")

        if not offer_sdp:
            raise ValueError("Missing sdp in request body")

        self._ensure_async_state()
        declared_codec = params.get("codec")
        negotiated_candidates = self._extract_video_codecs(offer_sdp)
        print(
            "[INFO] WebRTC offer received:"
            f" declared_codec={declared_codec or 'n/a'}"
            f" offered_video_codecs={negotiated_candidates or ['unknown']}"
        )

        ice_servers = [RTCIceServer(urls=url) for url in self.stun_urls]
        pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=ice_servers))
        offer = RTCSessionDescription(sdp=offer_sdp, type=offer_type)
        ice_done = asyncio.Event()

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            print(f"[INFO] WebRTC connection state: {pc.connectionState}")
            if pc.connectionState == "failed":
                await self._discard_pc(pc, close_peer=True)
            elif pc.connectionState == "closed":
                await self._discard_pc(pc, close_peer=False)

        @pc.on("icegatheringstatechange")
        async def on_icegatheringstatechange():
            if pc.iceGatheringState == "complete":
                ice_done.set()

        @pc.on("track")
        def on_track(track):
            print(f"[INFO] WebRTC track received: {track.kind}")
            if track.kind != "video":
                return

            task = asyncio.create_task(self._consume_track(track))
            self._track_tasks.add(task)
            task.add_done_callback(self._track_tasks.discard)

        async with self._pc_lock:
            self.pcs.add(pc)

        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        if pc.iceGatheringState != "complete":
            try:
                await asyncio.wait_for(ice_done.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                print("[WARNING] ICE gathering timeout, returning partial SDP")

        return {
            "type": pc.localDescription.type,
            "sdp": pc.localDescription.sdp,
        }

    async def stop(self):
        self._ensure_async_state()
        tasks = list(self._track_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._track_tasks.clear()

        async with self._pc_lock:
            pcs = list(self.pcs)
            self.pcs.clear()
        for pc in pcs:
            await pc.close()

    async def _discard_pc(self, pc, close_peer: bool = False):
        self._ensure_async_state()
        async with self._pc_lock:
            if pc in self.pcs:
                self.pcs.remove(pc)
        if close_peer and pc.connectionState != "closed":
            await pc.close()

    async def _consume_track(self, track):
        last_shape: Optional[tuple[int, int]] = None
        last_format: Optional[str] = None
        while self.runtime.state.is_running:
            try:
                frame = await track.recv()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[INFO] WebRTC track ended: {exc}")
                break

            try:
                nv12_frame = frame.reformat(format="nv12")
                current_shape = (nv12_frame.height, nv12_frame.width)
                current_format = nv12_frame.format.name
                if current_shape != last_shape:
                    print(
                        f"[INFO] WebRTC input frame size: "
                        f"{current_shape[1]}x{current_shape[0]}"
                    )
                    last_shape = current_shape
                if current_format != last_format:
                    print(f"[INFO] WebRTC decoded frame format: {current_format}")
                    last_format = current_format

                y_plane = _ffmpeg_video_plane_to_ndarray(nv12_frame.planes[0])
                uv_plane = _ffmpeg_video_plane_to_ndarray(nv12_frame.planes[1])
                plane_shape = (int(y_plane.shape[0]), int(y_plane.shape[1]))
                meta_shape = (int(current_shape[0]), int(current_shape[1]))
                if plane_shape != meta_shape:
                    print(
                        f"[WARNING] WebRTC NV12 meta vs luminance plane: "
                        f"meta={meta_shape[1]}x{meta_shape[0]}, "
                        f"y_plane={plane_shape[1]}x{plane_shape[0]}",
                        flush=True,
                    )

                await self.runtime.process_nv12_frame(
                    y_plane,
                    uv_plane,
                    plane_shape,
                    source="webrtc",
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[WARNING] WebRTC frame processing error: {exc}")
                await self.runtime.publish_error(str(exc))
