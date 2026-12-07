"""WebRTC ingress server for FERquick."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

import numpy as np

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer
    AIORTC_AVAILABLE = True
except ImportError:
    AIORTC_AVAILABLE = False

from src.runtime import FERPipelineRuntime


class FERWebRTCServer:
    def __init__(
        self,
        runtime: FERPipelineRuntime,
        stun_urls: Optional[list[str]] = None,
        # 新增：支持完整 ICE server 配置（含 username/credential）
        ice_servers: Optional[list[dict[str, Any]]] = None,
        frame_skip: int = 1,
        port: int = 3333,
    ):
        self.runtime = runtime
        self.stun_urls = stun_urls or []
        self.ice_servers = ice_servers or []
        self.frame_skip = frame_skip
        self.port = port
        self.pcs: set[Any] = set()
        self._track_tasks: set[asyncio.Task] = set()
        self._pc_lock: asyncio.Lock | None = None

    def _ensure_async_state(self):
        if self._pc_lock is None:
            self._pc_lock = asyncio.Lock()

    @staticmethod
    def _extract_video_codecs(sdp: str) -> list[str]:
        codecs = []
        pts = []
        current = None
        for raw in sdp.splitlines():
            line = raw.strip()
            if line.startswith("m="):
                parts = line.split()
                current = parts[0][2:] if parts else None
                if current == "video":
                    pts = parts[3:]
                continue
            if current != "video":
                continue
            match = re.match(r"a=rtpmap:(\d+)\s+([A-Za-z0-9_\-]+)/", line)
            if match and match.group(1) in pts and match.group(2) not in codecs:
                codecs.append(match.group(2))
        return codecs

    # 新增：构造 aiortc 的 RTCIceServer 列表
    def _build_ice_servers(self) -> list[RTCIceServer]:
        servers: list[RTCIceServer] = []

        # 兼容旧参数：stun_urls（仅 urls）
        for url in self.stun_urls:
            servers.append(RTCIceServer(urls=url))

        # 新参数：ice_servers（可含 username/credential）
        for item in self.ice_servers:
            if not isinstance(item, dict):
                continue
            urls = item.get("urls")
            if not urls:
                continue
            username = item.get("username")
            credential = item.get("credential")
            servers.append(
                RTCIceServer(
                    urls=urls,
                    username=username,
                    credential=credential,
                )
            )

        return servers

    async def handle_offer(self, params: dict[str, Any]) -> dict[str, str]:
        if not AIORTC_AVAILABLE:
            raise RuntimeError("aiortc not installed")

        offer_sdp = params.get("sdp") if isinstance(params.get("sdp"), str) else None
        offer_type = params.get("type", "offer")
        if not offer_sdp and isinstance(params.get("offer"), dict):
            offer_sdp = params["offer"].get("sdp")
            offer_type = params["offer"].get("type", "offer")
        if not offer_sdp:
            raise ValueError("Missing sdp in request body")

        self._ensure_async_state()
        print(
            "[INFO] WebRTC offer received:"
            f" declared_codec={params.get('codec', 'n/a')}"
            f" offered_video_codecs={self._extract_video_codecs(offer_sdp) or ['unknown']}"
        )

        ice_servers = self._build_ice_servers()
        print(f"[INFO] ICE servers configured: {len(ice_servers)}")
        for idx, s in enumerate(ice_servers):
            print(f"[INFO] ICE[{idx}] urls={s.urls}")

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

        # 新增：更细的 ICE 状态日志
        @pc.on("iceconnectionstatechange")
        async def on_iceconnectionstatechange():
            print(f"[INFO] ICE connection state: {pc.iceConnectionState}")

        @pc.on("icegatheringstatechange")
        async def on_icegatheringstatechange():
            print(f"[INFO] ICE gathering state: {pc.iceGatheringState}")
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

        return {"type": pc.localDescription.type, "sdp": pc.localDescription.sdp}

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
            self.pcs.discard(pc)
        if close_peer and pc.connectionState != "closed":
            await pc.close()

    @staticmethod
    def _plane_to_ndarray(plane) -> np.ndarray:
        array = np.frombuffer(plane, dtype=np.uint8)
        return array.reshape(plane.height, plane.line_size)[:, :plane.width].copy()

    async def _consume_track(self, track):
        last_shape: tuple[int, int] | None = None
        frame_index = 0
        while self.runtime.state.is_running:
            try:
                frame = await track.recv()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[INFO] WebRTC track ended: {exc}")
                break

            try:
                yuv_frame = frame.reformat(format="yuv420p")
                current_shape = (yuv_frame.height, yuv_frame.width)
                if current_shape != last_shape:
                    print(f"[INFO] WebRTC input frame size: {current_shape[1]}x{current_shape[0]}")
                    print(f"[INFO] WebRTC decoded frame format: {yuv_frame.format.name}")
                    last_shape = current_shape
                y_plane = self._plane_to_ndarray(yuv_frame.planes[0])
                u_plane = self._plane_to_ndarray(yuv_frame.planes[1])
                v_plane = self._plane_to_ndarray(yuv_frame.planes[2])
                if frame_index % self.frame_skip == 0:
                    await self.runtime.process_yuv420p_frame(y_plane, u_plane, v_plane, current_shape, source="webrtc")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[WARNING] WebRTC frame processing error: {exc}")
                await self.runtime.publish_error(str(exc))
            finally:
                frame_index += 1


print("webrtc_server.py v3 loaded")