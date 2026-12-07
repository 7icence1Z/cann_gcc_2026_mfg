"""HTTP init server for WebRTC signaling."""

from __future__ import annotations

from aiohttp import web


class FERInitHTTPServer:
    def __init__(self, host: str, port: int, webrtc_server):
        self.host = host
        self.port = port
        self.webrtc_server = webrtc_server
        self._runner = None
        self._site = None

    async def start(self):
        app = web.Application()
        app.router.add_post("/webrtc/offer", self.handle_offer)
        app.router.add_options("/webrtc/offer", self.handle_offer)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self.host, self.port)
        await self._site.start()
        print(f"[INFO] HTTP init server listening on http://{self.host}:{self.port}")

    async def stop(self):
        if self._runner:
            await self._runner.cleanup()
            self._runner = None
            self._site = None

    async def handle_offer(self, request: web.Request):
        if request.method == "OPTIONS":
            return web.Response(status=204, headers=self._cors_headers())
        if not self.webrtc_server:
            return web.json_response({"error": "webrtc service disabled"}, status=503, headers=self._cors_headers())
        try:
            params = await request.json()
            answer = await self.webrtc_server.handle_offer(params)
            return web.json_response(answer, headers=self._cors_headers())
        except RuntimeError as exc:
            return web.json_response({"error": str(exc)}, status=503, headers=self._cors_headers())
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400, headers=self._cors_headers())

    @staticmethod
    def _cors_headers():
        return {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        }
