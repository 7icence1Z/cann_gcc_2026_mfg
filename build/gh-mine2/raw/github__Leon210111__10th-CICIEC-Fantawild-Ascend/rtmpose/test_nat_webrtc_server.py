"""Standalone WebRTC NAT traversal test server. Run on board, port 8766."""
import asyncio
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer

STUN = "stun:stun.l.google.com:19302"
pcs: set = set()


async def handle_offer(request):
    params = await request.json()
    offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])

    pc = RTCPeerConnection(configuration=RTCConfiguration(
        iceServers=[RTCIceServer(urls=STUN)]
    ))
    pcs.add(pc)

    ice_done = asyncio.Event()

    @pc.on("icegatheringstatechange")
    def on_ice():
        if pc.iceGatheringState == "complete":
            ice_done.set()

    @pc.on("connectionstatechange")
    async def on_state():
        print(f"[board] connection state: {pc.connectionState}", flush=True)
        if pc.connectionState in ("failed", "closed"):
            pcs.discard(pc)

    @pc.on("track")
    def on_track(track):
        print(f"[board] track received: {track.kind}", flush=True)

    await pc.setRemoteDescription(offer)
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    if pc.iceGatheringState != "complete":
        try:
            await asyncio.wait_for(ice_done.wait(), timeout=10.0)
        except asyncio.TimeoutError:
            print("[board] WARNING: ICE gathering timeout, returning partial SDP", flush=True)

    return web.json_response({"sdp": pc.localDescription.sdp, "type": pc.localDescription.type})


app = web.Application()
app.router.add_post("/offer", handle_offer)

if __name__ == "__main__":
    print("[board] Listening on 0.0.0.0:8766 ...", flush=True)
    web.run_app(app, host="0.0.0.0", port=8766)
