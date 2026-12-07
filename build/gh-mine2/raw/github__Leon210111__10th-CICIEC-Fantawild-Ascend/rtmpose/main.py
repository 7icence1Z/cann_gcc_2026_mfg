"""RTMPose entrypoint.

Usage:
  python main.py --mode local --source 0 --show
  python main.py --enable-ws --enable-webrtc --enable-init-http
"""

from __future__ import annotations

import argparse
import asyncio
import sys

sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64")
sys.path.insert(0, "/usr/local/Ascend/thirdpart/aarch64/acllite")

import src.config as cfg


def parse_args():
    parser = argparse.ArgumentParser(description="RTMPose backend entrypoint")

    parser.add_argument("--mode", choices=["local"], default=None)
    parser.add_argument("--enable-ws", action="store_true")
    parser.add_argument("--enable-webrtc", action="store_true")
    parser.add_argument("--enable-init-http", action="store_true")
    parser.add_argument("--enable-ws-h264", action="store_true")
    parser.add_argument("--ws-host", default=cfg.WS_HOST)
    parser.add_argument("--ws-port", type=int, default=cfg.WS_PORT)
    parser.add_argument("--http-host", default=cfg.HTTP_HOST)
    parser.add_argument("--http-port", type=int, default=cfg.HTTP_PORT)

    parser.add_argument("--source", default=0)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--frame-skip", type=int, default=1)

    parser.add_argument("--det-model", default=cfg.DET_MODEL_PATH)
    parser.add_argument("--pose-model", default=cfg.POSE_MODEL_PATH)
    parser.add_argument("--model_type", default=cfg.MODEL_TYPE)
    parser.add_argument("--score-thr", type=float, default=cfg.SCORE_THR)
    parser.add_argument("--kpt-thr", type=float, default=cfg.KPT_THR)
    parser.add_argument("--output-dir", default=cfg.OUTPUT_DIR)
    parser.add_argument("--stun-url", action="append", default=[])
    parser.add_argument("--use-aipp", action="store_true",
                        help="Use AIPP models (NV12 input, no CPU color conversion)")

    return parser.parse_args()


def build_runtime(args):
    from src.runtime import PosePipelineRuntime
    use_aipp = getattr(args, 'use_aipp', False)
    det_model  = cfg.DET_MODEL_PATH_AIPP  if use_aipp else args.det_model
    pose_model = cfg.POSE_MODEL_PATH_AIPP if use_aipp else args.pose_model
    return PosePipelineRuntime(
        det_model=det_model,
        pose_model=pose_model,
        model_type=args.model_type,
        det_input_size=cfg.DET_INPUT_SIZE,
        pose_input_size=cfg.POSE_INPUT_SIZE,
        output_dir=args.output_dir,
        kpt_thr=args.kpt_thr,
        use_aipp=use_aipp,
    )


async def run_live_services(args):
    from src.server import RTMPoseWebSocketServer, RTMPoseWebRTCServer, RTMPoseInitHTTPServer, RTMPoseWSH264Server

    runtime = build_runtime(args)
    runtime.initialize()

    ws_server = RTMPoseWebSocketServer(runtime, host=args.ws_host, port=args.ws_port) if args.enable_ws else None
    webrtc_server = RTMPoseWebRTCServer(runtime, stun_urls=args.stun_url) if args.enable_webrtc else None
    http_server = RTMPoseInitHTTPServer(host=args.http_host, port=args.http_port, webrtc_server=webrtc_server) if args.enable_init_http else None
    ws_h264_server = RTMPoseWSH264Server(runtime, host=args.ws_host, port=cfg.WS_H264_PORT) if args.enable_ws_h264 else None
    print("=" * 60)
    print("RTMPose Live Services")
    print("=" * 60)
    print(f"[INFO] WebSocket:  {bool(ws_server)}")
    print(f"[INFO] WebRTC:     {bool(webrtc_server)}")
    print(f"[INFO] HTTP init:  {bool(http_server)}")
    print(f"[INFO] WS-H264:    {bool(ws_h264_server)}")
    print("[INFO] Press Ctrl+C to stop\n")

    try:
        if ws_server:
            await ws_server.start()
        if http_server:
            await http_server.start()
        if ws_h264_server:
            await ws_h264_server.start()
        await asyncio.Future()
    finally:
        if http_server:
            await http_server.stop()
        if webrtc_server:
            await webrtc_server.stop()
        if ws_server:
            await ws_server.stop()
        if ws_h264_server:
            await ws_h264_server.stop()
        await runtime.shutdown()


def run_local(args):
    from src.server import RTMPoseLocalServer
    try:
        source = int(args.source)
    except (TypeError, ValueError):
        source = args.source

    server = RTMPoseLocalServer(
        source=source,
        det_model_path=args.det_model,
        pose_model_path=args.pose_model,
        output_dir=args.output_dir,
        show_window=args.show,
    )
    server.run()


def main():
    args = parse_args()
    try:
        if args.enable_ws or args.enable_webrtc or args.enable_init_http or args.enable_ws_h264:
            asyncio.run(run_live_services(args))
        else:
            run_local(args)
    except KeyboardInterrupt:
        print("\n[INFO] Interrupted by user")
    except Exception as exc:
        print(f"[ERROR] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
