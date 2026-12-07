"""Control WebSocket server for the browser pipeline."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Optional

import websockets

from src.runtime import PosePipelineRuntime


class RTMPoseWebSocketServer:
    def __init__(self, runtime: PosePipelineRuntime, host: str = "0.0.0.0", port: int = 8765):
        self.runtime = runtime
        self.host = host
        self.port = port
        self._server = None

    async def start(self):
        self._server = await websockets.serve(self.handler, self.host, self.port)
        print(f"[INFO] Control WebSocket listening on ws://{self.host}:{self.port}")

    async def stop(self):
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def handler(self, websocket, path=None):
        address = getattr(websocket, "remote_address", "unknown")
        print(f"[INFO] Control WebSocket client connected: {address}")

        send_lock = asyncio.Lock()
        listener = self.runtime.register_listener()
        sender_task = asyncio.create_task(self._forward_messages(websocket, send_lock, listener))

        await self._send(
            websocket,
            send_lock,
            {
                "type": "ready",
                "message": 'Server ready. Send {"command":"start"} after WebRTC publish.',
            },
        )

        try:
            async for message in websocket:
                if isinstance(message, bytes):
                    await self._send(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "message": "Binary frames are not accepted on the control WebSocket",
                        },
                    )
                    continue
                await self._handle_command(websocket, send_lock, message)
        except websockets.exceptions.ConnectionClosed:
            print(f"[INFO] Control WebSocket client disconnected: {address}")
        finally:
            sender_task.cancel()
            await asyncio.gather(sender_task, return_exceptions=True)
            self.runtime.unregister_listener(listener)

    async def _handle_command(self, websocket, send_lock: asyncio.Lock, raw: str):
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            await self._send(websocket, send_lock, {"type": "error", "message": "Invalid JSON"})
            return

        command = str(payload.get("command", "")).lower()
        if command == "start":
            await self.runtime.start_processing(source="websocket")
            return
        if command == "stop":
            await self.runtime.stop_processing(source="websocket")
            return
        if command == "ping":
            await self._send(websocket, send_lock, {"type": "pong"})
            return

        await self._send(
            websocket,
            send_lock,
            {"type": "error", "message": f"Unknown command: {command}"},
        )

    async def _forward_messages(self, websocket, send_lock: asyncio.Lock, listener: asyncio.Queue):
        while True:
            message = await listener.get()
            await self._send(websocket, send_lock, message)

    async def _send(self, websocket, send_lock: asyncio.Lock, data: dict):
        payload = dict(data)
        payload.setdefault("timestamp", datetime.now().isoformat())
        async with send_lock:
            await websocket.send(json.dumps(payload, ensure_ascii=False))
