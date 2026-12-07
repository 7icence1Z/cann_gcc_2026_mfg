"""Test RTMPoseWSH264Server: reads H.264 file, sends packets over WebSocket, prints JSON results."""
import sys, asyncio, json
sys.path.insert(0, '.')
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")

import av
import websockets
from src.runtime.pose_runtime import PosePipelineRuntime
from src.server.ws_h264_server import RTMPoseWSH264Server
import src.config as cfg

VIDEO = '/home/HwHiAiUser/nvme/ai_development/RTMpose/assets/h264/test_baseline.h264'
PORT = cfg.WS_H264_PORT


async def run_server(runtime):
    server = RTMPoseWSH264Server(runtime, host='127.0.0.1', port=PORT)
    await server.start()
    return server


async def run_client():
    results = []
    async with websockets.connect(f'ws://127.0.0.1:{PORT}') as ws:
        await ws.send(json.dumps({"command": "start"}))

        container = av.open(VIDEO)
        for pkt in container.demux(video=0):
            if pkt.size == 0:
                break
            data = bytes(pkt)
            await ws.send(data)
            # drain any available results without blocking
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=0.05)
                result = json.loads(msg)
                if result.get("type") == "bodyresult":
                    results.append(result)
                    if len(results) == 1:
                        print(f'[OK] first result: {result["count"]} persons, frame_id={result["frame_id"]}')
            except asyncio.TimeoutError:
                pass
        container.close()

        await ws.send(json.dumps({"command": "stop"}))
        # collect remaining results
        try:
            while True:
                msg = await asyncio.wait_for(ws.recv(), timeout=0.2)
                result = json.loads(msg)
                if result.get("type") == "bodyresult":
                    results.append(result)
        except asyncio.TimeoutError:
            pass

    print(f'Total results received: {len(results)}')
    return results


async def main():
    runtime = PosePipelineRuntime(
        det_model=cfg.DET_MODEL_PATH_AIPP,
        pose_model=cfg.POSE_MODEL_PATH_AIPP,
        model_type='body',
        det_input_size=cfg.DET_INPUT_SIZE,
        pose_input_size=cfg.POSE_INPUT_SIZE,
        output_dir=cfg.OUTPUT_DIR,
        use_aipp=True,
    )
    runtime.initialize()
    server = await run_server(runtime)
    try:
        await run_client()
    finally:
        await server.stop()
        await runtime.shutdown()


asyncio.run(main())
