"""WebSocket server that receives raw H.264 Annex-B NAL units and returns JSON pose results."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Optional

import numpy as np
import websockets

from src.runtime import PosePipelineRuntime
from src.server.webrtc_server import _ffmpeg_video_plane_to_ndarray


class RTMPoseWSH264Server:
    def __init__(self, runtime: PosePipelineRuntime, host: str = "0.0.0.0", port: int = 8767):
        self.runtime = runtime
        self.host = host
        self.port = port
        self._server = None

    async def start(self):
        self._server = await websockets.serve(self._handler, self.host, self.port)
        print(f"[INFO] WS-H264 server listening on ws://{self.host}:{self.port}")

    async def stop(self):
        if self._server:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), timeout=3.0)
            except asyncio.TimeoutError:
                pass
            self._server = None

    async def _handler(self, websocket, path=None):
        import av
        addr = getattr(websocket, "remote_address", "unknown")
        print(f"[INFO] WS-H264 client connected: {addr}")
        codec: Optional[av.CodecContext] = None
        try:
            async for message in websocket:
                if isinstance(message, str):
                    await self._handle_command(websocket, message)
                    continue
                # Binary: raw H.264 Annex-B data
                if not self.runtime.state.is_processing:
                    continue
                if codec is None:
                    codec = av.CodecContext.create('h264', 'r')
                try:
                    packets = codec.parse(message)
                    for pkt in packets:
                        if pkt.size == 0:
                            continue
                        frames = codec.decode(pkt)
                        for frame in frames:
                            nv12 = frame.reformat(format='nv12')
                            if len(nv12.planes) < 2:
                                continue
                            y  = _ffmpeg_video_plane_to_ndarray(nv12.planes[0])
                            uv = _ffmpeg_video_plane_to_ndarray(nv12.planes[1])
                            result = await self.runtime.process_nv12_frame(
                                y, uv, (y.shape[0], y.shape[1]), source='ws_h264'
                            )
                            if result is not None:
                                payload = dict(result)
                                payload.setdefault("timestamp", datetime.now().isoformat())
                                await websocket.send(json.dumps(payload, ensure_ascii=False))
                except Exception as exc:
                    import traceback
                    print(f"[WARNING] WS-H264 decode error: {exc}")
                    traceback.print_exc()
        except websockets.exceptions.ConnectionClosed:
            print(f"[INFO] WS-H264 client disconnected: {addr}")
        finally:
            if codec is not None:
                try:
                    codec.flush_buffers()
                except Exception:
                    pass

    async def _handle_command(self, websocket, raw: str):
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            await websocket.send(json.dumps({"type": "error", "message": "Invalid JSON"}))
            return
        cmd = str(payload.get("command", "")).lower()
        if cmd == "start":
            await self.runtime.start_processing(source="ws_h264")
        elif cmd == "stop":
            await self.runtime.stop_processing(source="ws_h264")
        elif cmd == "ping":
            await websocket.send(json.dumps({"type": "pong"}))
        else:
            await websocket.send(json.dumps({"type": "error", "message": f"Unknown command: {cmd}"}))
