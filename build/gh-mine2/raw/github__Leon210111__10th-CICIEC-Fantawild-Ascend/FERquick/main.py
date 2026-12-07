"""FERquick entrypoint.

Usage examples:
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
    parser = argparse.ArgumentParser(description="FERquick backend entrypoint")

    parser.add_argument("--mode", choices=["local"], default=None,
                        help="Run local camera/video inference mode")
    parser.add_argument("--enable-ws", action="store_true",
                        help="Enable control WebSocket server")
    parser.add_argument("--enable-webrtc", action="store_true",
                        help="Enable WebRTC video ingress")
    parser.add_argument("--enable-init-http", action="store_true",
                        help="Enable HTTP init server")

    parser.add_argument("--ws-host", default=cfg.WS_HOST,
                        help=f"WebSocket bind host (default: {cfg.WS_HOST})")
    parser.add_argument("--ws-port", type=int, default=cfg.WS_PORT,
                        help=f"WebSocket bind port (default: {cfg.WS_PORT})")
    parser.add_argument("--http-host", default=cfg.HTTP_HOST,
                        help=f"HTTP bind host (default: {cfg.HTTP_HOST})")
    parser.add_argument("--http-port", type=int, default=cfg.HTTP_PORT,
                        help=f"HTTP bind port (default: {cfg.HTTP_PORT})")

    parser.add_argument("--source", default=0,
                        help="Local mode source: camera index or video path")
    parser.add_argument("--show", action="store_true",
                        help="Show OpenCV preview in local mode")
    parser.add_argument("--frame-skip", type=int, default=1,
                        help="Process every Nth frame (default: 1 = every frame)")

    parser.add_argument("--face-model", default=cfg.FACE_MODEL_PATH,
                        help="Face detector OM path")
    parser.add_argument("--emotion-model", default=cfg.EMOTION_MODEL_PATH,
                        help="Emotion classifier OM path")
    parser.add_argument("--face-conf", type=float, default=cfg.FACE_CONF_THRESH,
                        help=f"Face confidence threshold (default: {cfg.FACE_CONF_THRESH})")
    parser.add_argument("--face-nms", type=float, default=cfg.FACE_NMS_THRESH,
                        help=f"Face NMS threshold (default: {cfg.FACE_NMS_THRESH})")
    parser.add_argument("--output-dir", default=cfg.OUTPUT_DIR,
                        help="Output directory for JSON logs")
    parser.add_argument("--max-faces", type=int, default=cfg.MAX_FACES_PER_FRAME,
                        help=f"Max faces to classify per frame (default: {cfg.MAX_FACES_PER_FRAME})")
    parser.add_argument("--stun-url", action="append", default=[],
                        help="Optional STUN URL for WebRTC")

    return parser.parse_args()


def install_live_loop_exception_handler():
    loop = asyncio.get_running_loop()
    default_handler = loop.get_exception_handler()

    def handler(current_loop, context):
        exc = context.get("exception")
        handle = context.get("handle")
        callback_repr = repr(handle) if handle else ""
        message = str(exc) if exc else context.get("message", "")
        if "__retry" in callback_repr and ("sendto" in message or "call_exception_handler" in message):
            print(f"[INFO] Ignored WebRTC shutdown noise: {message}")
            return
        if default_handler:
            default_handler(current_loop, context)
        else:
            current_loop.default_exception_handler(context)

    loop.set_exception_handler(handler)


def build_runtime(args):
    from src.runtime import FERPipelineRuntime

    return FERPipelineRuntime(
        face_model_path=args.face_model,
        emotion_model_path=args.emotion_model,
        face_conf_thresh=args.face_conf,
        face_nms_thresh=args.face_nms,
        max_faces_per_frame=args.max_faces,
        output_dir=args.output_dir,
    )


async def run_live_services(args):
    from src.server import FERInitHTTPServer, FERWebRTCServer, FERWebSocketServer

    install_live_loop_exception_handler()
    runtime = build_runtime(args)
    runtime.initialize()

    ws_server = FERWebSocketServer(runtime, host=args.ws_host, port=args.ws_port) if args.enable_ws else None
    webrtc_server = FERWebRTCServer(
    runtime,
    stun_urls=["stun:stun.l.google.com:19302"],  # 先只用 STUN
    frame_skip=args.frame_skip,
    ) if args.enable_webrtc else None
    http_server = (
        FERInitHTTPServer(host=args.http_host, port=args.http_port, webrtc_server=webrtc_server)
        if args.enable_init_http else None
    )

    print("=" * 60)
    print("FERquick Decoupled Browser Services")
    print("=" * 60)
    print(f"[INFO] WebSocket enabled: {bool(ws_server)}")
    print(f"[INFO] WebRTC enabled:   {bool(webrtc_server)}")
    print(f"[INFO] HTTP init:        {bool(http_server)}")
    print("[INFO] Press Ctrl+C to stop\n")

    try:
        if ws_server:
            await ws_server.start()
        if http_server:
            await http_server.start()
        await asyncio.Future()
    finally:
        if http_server:
            await http_server.stop()
        if webrtc_server:
            await webrtc_server.stop()
        if ws_server:
            await ws_server.stop()
        await runtime.shutdown()


def run_local(args):
    from src.server import FERLocalServer

    source = args.source
    try:
        source = int(source)
    except (TypeError, ValueError):
        pass

    runtime = build_runtime(args)
    server = FERLocalServer(
        runtime=runtime,
        source=source,
        show_window=args.show,
        max_frames=args.max_frames,
        frame_skip=args.frame_skip,
    )
    server.run()


def main():
    args = parse_args()
    try:
        if args.enable_ws or args.enable_webrtc or args.enable_init_http:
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
