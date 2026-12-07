"""WebRTC client test: sends H.264 video to server, receives JSON pose results, writes visualized MP4."""
import sys, asyncio, json, os
sys.path.insert(0, '.')
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")

import aiohttp
import av
import cv2
import numpy as np
import websockets
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import VideoStreamTrack

VIDEO  = '/home/HwHiAiUser/nvme/ai_development/RTMpose/assets/h264/test1_640x640.h264'
OUT    = 'outputs/test_webrtc_client.mp4'
HTTP   = 'http://127.0.0.1:8081/webrtc/offer'
WS_URL = 'ws://127.0.0.1:8766'


class FileVideoTrack(VideoStreamTrack):
    def __init__(self, path):
        super().__init__()
        self._iter = av.open(path).decode(video=0)

    async def recv(self):
        pts, time_base = await self.next_timestamp()
        frame = next(self._iter)
        frame.pts = pts
        frame.time_base = time_base
        return frame


def _draw(bgr, persons):
    from src.visualization import draw_skeleton
    if not persons:
        return bgr
    kpts   = np.array([p['keypoints'] for p in persons], dtype=np.float32)
    scores = np.array([p['scores']    for p in persons], dtype=np.float32)
    return draw_skeleton(bgr, kpts, scores, kpt_thr=0.3)


async def run():
    frames_bgr = []
    cap = cv2.VideoCapture(VIDEO)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    while True:
        ret, bgr = cap.read()
        if not ret:
            break
        frames_bgr.append(bgr)
    cap.release()
    h, w = frames_bgr[0].shape[:2]
    h, w = h - h%2, w - w%2

    results: list[list] = []

    async with websockets.connect(WS_URL) as ws:
        await ws.send(json.dumps({'command': 'start'}))
        await asyncio.sleep(0.3)

        pc = RTCPeerConnection()
        pc.addTrack(FileVideoTrack(VIDEO))
        offer = await pc.createOffer()
        await pc.setLocalDescription(offer)

        async with aiohttp.ClientSession() as s:
            r = await s.post(HTTP, json={'sdp': offer.sdp, 'type': offer.type})
            ans = await r.json()
        await pc.setRemoteDescription(RTCSessionDescription(sdp=ans['sdp'], type=ans['type']))
        print('[INFO] WebRTC offer sent, collecting results...')

        deadline = asyncio.get_event_loop().time() + len(frames_bgr) * 0.15 + 20
        while asyncio.get_event_loop().time() < deadline:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
                data = json.loads(msg)
                if data.get('type') == 'bodyresult':
                    results.append(data.get('persons', []))
                    if len(results) % 50 == 0:
                        print(f'[INFO] {len(results)} results...')
                    if len(results) >= len(frames_bgr) - 1:
                        break
            except asyncio.TimeoutError:
                if results:
                    break

        await ws.send(json.dumps({'command': 'stop'}))
        await pc.close()

    print(f'[INFO] received {len(results)} results for {len(frames_bgr)} frames')
    os.makedirs('outputs', exist_ok=True)
    writer = cv2.VideoWriter(OUT, cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))
    for i, bgr in enumerate(frames_bgr):
        bgr = bgr[:h, :w]
        # pipeline 1-frame lag: results[i] belongs to frame[i+1]
        persons = results[i-1] if 0 < i <= len(results) else []
        vis = _draw(bgr.copy(), persons)
        writer.write(vis)
    writer.release()
    print(f'[INFO] wrote {OUT}')


asyncio.run(run())
