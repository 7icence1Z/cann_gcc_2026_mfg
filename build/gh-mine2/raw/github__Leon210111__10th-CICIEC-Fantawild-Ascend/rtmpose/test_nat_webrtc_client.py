"""Standalone WebRTC NAT traversal test client. Run on PC."""
import asyncio
import argparse
import aiohttp
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer
from aiortc.mediastreams import AudioStreamTrack

STUN = "stun:stun.l.google.com:19302"


async def run(url: str):
    pc = RTCPeerConnection(configuration=RTCConfiguration(
        iceServers=[RTCIceServer(urls=STUN)]
    ))
    pc.addTrack(AudioStreamTrack())

    connected = asyncio.Event()

    @pc.on("connectionstatechange")
    async def on_state():
        print(f"[pc] connection state: {pc.connectionState}")
        if pc.connectionState == "connected":
            connected.set()

    offer = await pc.createOffer()
    await pc.setLocalDescription(offer)

    async with aiohttp.ClientSession() as session:
        resp = await session.post(url, json={"sdp": offer.sdp, "type": offer.type})
        resp.raise_for_status()
        answer_data = await resp.json()

    await pc.setRemoteDescription(
        RTCSessionDescription(sdp=answer_data["sdp"], type=answer_data["type"])
    )

    print("[pc] waiting for ICE connection (30s timeout)...")
    try:
        await asyncio.wait_for(connected.wait(), timeout=30.0)
        print("[pc] SUCCESS: WebRTC connection established through NAT")
    except asyncio.TimeoutError:
        print(f"[pc] FAILED: timeout — final state: {pc.connectionState}")
    finally:
        await pc.close()


parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:8766/offer",
                    help="Signaling URL, e.g. http://<PUBLIC_IP>:3456/offer")
args = parser.parse_args()
asyncio.run(run(args.url))
