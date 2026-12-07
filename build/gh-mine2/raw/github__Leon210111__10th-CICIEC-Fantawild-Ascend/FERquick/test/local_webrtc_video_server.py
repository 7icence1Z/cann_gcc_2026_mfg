"""
本地 WebRTC 视频测试：同一进程提供 HTML + POST /offer，浏览器视频经 aiortc MediaRelay 回传。

依赖: pip install aiohttp aiortc
运行: python local_webrtc_video_server.py
本机调试: WEBRTC_SIGNAL_PORT 不设则 8090；板子常见 export WEBRTC_SIGNAL_PORT=3333
TCP 自检: python3 local_webrtc_video_test.py 127.0.0.1 3333
说明: aiortc 仅在 POST /offer、/webrtc/offer 时按需导入；HTTP 信令走 TCP，与 coturn 无关。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import traceback
from pathlib import Path

from aiohttp import web
from aiohttp.web_exceptions import HTTPException

HERE = Path(__file__).resolve().parent
# 绑定地址：默认 0.0.0.0（IPv4 全接口）。勿用 127.0.0.1，否则外网/局域网 TCP 进不来。
BIND_HOST = os.environ.get("WEBRTC_BIND_HOST", "0.0.0.0")
# 本机调试默认 8090；板子上与 aiohttp 监听端口一致，例如：
#   export WEBRTC_SIGNAL_PORT=3333 && python3 local_webrtc_video_server.py
try:
    PORT = int(os.environ.get("WEBRTC_SIGNAL_PORT", "8090"))
except ValueError:
    raise SystemExit("环境变量 WEBRTC_SIGNAL_PORT 必须是整数端口号") from None
try:
    WS_PORT = int(os.environ.get("WEBRTC_WS_PORT", "8766"))
except ValueError:
    raise SystemExit("环境变量 WEBRTC_WS_PORT 必须是整数端口号") from None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("webrtc-local")

pcs: set = set()
_relay_singleton = None
ws_clients: set[web.WebSocketResponse] = set()


def _get_relay():
    """延迟初始化 MediaRelay，避免进程一启动就加载 aiortc/原生库。"""
    global _relay_singleton
    if _relay_singleton is None:
        from aiortc.contrib.media import MediaRelay

        _relay_singleton = MediaRelay()
    return _relay_singleton


async def _wait_ice_gathering_complete(pc, timeout_s: float = 3.0) -> None:
    """
    等待 aiortc 生成本端候选，避免过早返回 answer 导致浏览器进入 checking 后失败。
    """
    if pc.iceGatheringState == "complete":
        return

    done = asyncio.Event()

    @pc.on("icegatheringstatechange")
    async def _on_ice_gathering_state_change():
        if pc.iceGatheringState == "complete":
            done.set()

    try:
        await asyncio.wait_for(done.wait(), timeout=timeout_s)
    except asyncio.TimeoutError:
        logger.warning("等待 ICE 收集完成超时（%.1fs），将返回当前 answer", timeout_s)


@web.middleware
async def unhandled_exc_middleware(request: web.Request, handler):
    try:
        return await handler(request)
    except HTTPException:
        raise
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("%s %s", request.method, request.path_qs)
        return web.Response(
            status=500,
            text=(traceback.format_exc()),
            content_type="text/plain",
            charset="utf-8",
        )


async def health(_request: web.Request) -> web.Response:
    # Cursor/部分内置 WebView 对 text/plain 正文可能不渲染，用极简 HTML 便于一眼确认
    html = (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"/>"
        '<title>health</title></head><body style="font:1rem system-ui;margin:1rem">ok</body></html>'
    )
    return web.Response(text=html, content_type="text/html", charset="utf-8")


async def root(_request: web.Request) -> web.StreamResponse:
    raise web.HTTPFound("/local_webrtc_video.html")


async def local_webrtc_video_page(_request: web.Request) -> web.StreamResponse:
    path = HERE / "local_webrtc_video.html"
    if not path.is_file():
        return web.Response(
            status=404,
            text="missing local_webrtc_video.html next to this .py\n",
            content_type="text/plain",
            charset="utf-8",
        )
    return web.FileResponse(path, headers={"Cache-Control": "no-store"})


async def offer(request: web.Request) -> web.Response:
    from aiortc import RTCPeerConnection, RTCSessionDescription

    cors = {"Access-Control-Allow-Origin": "*"}
    if request.method == "OPTIONS":
        return web.Response(
            status=204,
            headers={
                **cors,
                "Access-Control-Allow-Methods": "POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type",
            },
        )

    try:
        params = await request.json()
    except Exception as e:
        logger.exception("读取 JSON 失败")
        return web.json_response(
            {"error": "invalid json", "detail": str(e)},
            status=400,
            headers=cors,
        )

    sdp = params.get("sdp")
    typ = params.get("type", "offer")
    if not sdp:
        return web.json_response({"error": "missing sdp"}, status=400, headers=cors)

    pc = RTCPeerConnection()
    pcs.add(pc)

    relay = _get_relay()
    video_attached = asyncio.Event()

    @pc.on("track")
    def on_track(track):
        logger.info("收到浏览器轨道: %s", track.kind)
        if track.kind == "video":
            pc.addTrack(relay.subscribe(track))
            video_attached.set()

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        logger.info("connectionState: %s", pc.connectionState)
        if pc.connectionState == "failed":
            await pc.close()
            pcs.discard(pc)

    try:
        await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type=typ))
        try:
            await asyncio.wait_for(video_attached.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.error("setRemoteDescription 后未及时收到远端 track")
            await pc.close()
            pcs.discard(pc)
            return web.json_response(
                {"error": "no inbound track within 5s (check SDP / browser)"},
                status=504,
                headers=cors,
            )

        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        await _wait_ice_gathering_complete(pc)

        ld = pc.localDescription
        if ld is None:
            raise RuntimeError("localDescription is None")
        return web.json_response(
            {"sdp": ld.sdp, "type": ld.type},
            headers=cors,
        )
    except Exception as e:
        logger.exception("offer 处理失败")
        try:
            await pc.close()
        except Exception:
            pass
        pcs.discard(pc)
        return web.json_response(
            {"error": type(e).__name__, "detail": str(e)},
            status=500,
            headers=cors,
        )


async def on_shutdown(_app: web.Application) -> None:
    await asyncio.gather(*[c.close() for c in pcs], return_exceptions=True)
    pcs.clear()
    for ws in list(ws_clients):
        try:
            await ws.close()
        except Exception:
            pass
    ws_clients.clear()


async def on_startup(_app: web.Application) -> None:
    logger.info(
        "TCP 信令监听 %s:%s（HTTP=/health /offer /webrtc/offer）；请路由器做 TCP 端口映射到此端口",
        BIND_HOST,
        PORT,
    )
    logger.info("WS 控制监听 %s:%s（路径 / ，用于 start/stop 命令）", BIND_HOST, WS_PORT)


async def ws_handler(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    ws_clients.add(ws)
    peer = request.remote or "unknown"
    logger.info("WS 客户端已连接: %s", peer)
    await ws.send_json({"type": "hello", "message": "ws connected"})

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                except Exception:
                    await ws.send_json({"type": "error", "message": "invalid json"})
                    continue
                cmd = data.get("command")
                if cmd in {"start", "stop"}:
                    logger.info("收到 WS 命令: %s", cmd)
                    await ws.send_json({"type": "ack", "command": cmd})
                else:
                    await ws.send_json({"type": "error", "message": f"unknown command: {cmd}"})
            elif msg.type == web.WSMsgType.ERROR:
                logger.warning("WS 异常: %s", ws.exception())
    finally:
        ws_clients.discard(ws)
        logger.info("WS 客户端已断开: %s", peer)

    return ws


async def run_servers() -> None:
    http_app = web.Application(middlewares=[unhandled_exc_middleware])
    http_app.on_startup.append(on_startup)
    http_app.on_shutdown.append(on_shutdown)
    http_app.router.add_get("/health", health)
    http_app.router.add_get("/", root)
    http_app.router.add_get("/local_webrtc_video.html", local_webrtc_video_page)
    http_app.router.add_post("/offer", offer)
    http_app.router.add_options("/offer", offer)
    http_app.router.add_post("/webrtc/offer", offer)
    http_app.router.add_options("/webrtc/offer", offer)

    ws_app = web.Application()
    ws_app.router.add_get("/", ws_handler)

    http_runner = web.AppRunner(http_app, access_log=None)
    ws_runner = web.AppRunner(ws_app, access_log=None)
    await http_runner.setup()
    await ws_runner.setup()
    http_site = web.TCPSite(http_runner, host=BIND_HOST, port=PORT)
    ws_site = web.TCPSite(ws_runner, host=BIND_HOST, port=WS_PORT)

    try:
        await http_site.start()
        await ws_site.start()
    except OSError as e:
        logger.error("绑定失败（端口占用或无权限）: %s", e)
        await http_runner.cleanup()
        await ws_runner.cleanup()
        raise SystemExit(1) from e

    base = f"http://127.0.0.1:{PORT}"
    ws_url = f"ws://127.0.0.1:{WS_PORT}/"
    logger.info("已启动: %s/local_webrtc_video.html  （连通: %s/health）", base, base)
    logger.info("WS 入口: %s", ws_url)
    logger.info(
        "绑定 HTTP=%s:%s, WS=%s:%s；外网访问请使用板子在局域网/WAN 上的可达 IP + 端口",
        BIND_HOST,
        PORT,
        BIND_HOST,
        WS_PORT,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in ("SIGINT", "SIGTERM"):
        try:
            import signal

            loop.add_signal_handler(getattr(signal, sig), stop_event.set)
        except Exception:
            pass

    await stop_event.wait()
    await http_runner.cleanup()
    await ws_runner.cleanup()


def main() -> None:
    try:
        asyncio.run(run_servers())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")


if __name__ == "__main__":
    main()
