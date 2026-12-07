import asyncio
import logging
from aiohttp import web

from aiortc import RTCPeerConnection, RTCSessionDescription

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("webrtc-test")

pcs = set()

# 通用 CORS 头
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}

async def offer(request):
    if request.method == "OPTIONS":
        return web.Response(status=200, headers=CORS_HEADERS)

    params = await request.json()
    offer_sdp = params.get("sdp")
    offer_type = params.get("type", "offer")

    if not offer_sdp:
        return web.json_response({"error": "missing sdp"}, status=400, headers=CORS_HEADERS)

    pc = RTCPeerConnection()
    pcs.add(pc)

    @pc.on("track")
    def on_track(track):
        logger.info(f"📹 收到 track: {track.kind}")

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        logger.info(f"🔌 connectionState: {pc.connectionState}")
        if pc.connectionState in ["failed", "closed"]:
            pcs.discard(pc)

    offer = RTCSessionDescription(sdp=offer_sdp, type=offer_type)
    await pc.setRemoteDescription(offer)

    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    return web.json_response(
        {
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        },
        headers=CORS_HEADERS
    )

async def shutdown(app):
    coros = [pc.close() for pc in pcs]
    await asyncio.gather(*coros)
    pcs.clear()

app = web.Application()
app.router.add_post("/offer", offer)
app.router.add_options("/offer", offer)
app.on_shutdown.append(shutdown)

if __name__ == "__main__":
    logger.info("🚀 WebRTC 板子测试服务器启动")
    logger.info("   前端请 POST 到: http://localhost:3456/offer (通过 SSH 隧道)")
    web.run_app(app, host="0.0.0.0", port=3333)