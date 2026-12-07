#!/usr/bin/env python3
"""板端 HTTP：接收录音结束后的 multipart 上传，跑 VAD + SenseVoice OM（与 vad_npu_infer 同源）。

用于与「前端流式 Sherpa WebSocket」(Task4, 端口通常 6006) 并行存在：  
前端在两种模式间切换时：
  · **流式**：直连 `ws://<板子>:6006`（沿用 `servers/websocket_server.py` 的二进制 Sherpa-online 协议）  
  · **整段 NPU**：`POST /api/asr/npu/upload`（本进程），表单字段：`audio` 或 `file`（wav/webm 等 soundfile 能读的格式）。

默认监听 **8099**（与 rtmpose/FERquick 的 8081、Task4 的 6006 错开）。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

from aiohttp import web


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _setup_import_paths(repo: Path) -> None:
    harness = repo / "harness"
    bench_tool = repo / "demo/ais_bench/tools/ais-bench_workload/tool"
    for p in (harness, bench_tool):
        s = str(p.resolve())
        if s not in sys.path:
            sys.path.insert(0, s)


def _merge_ld_library_path() -> None:
    build = _repo_root() / "demo/sherpa-onnx-lib/build"
    parts: list[str] = []
    for q in (
        build / "lib",
        build / "_deps/onnxruntime-src/lib",
        Path("/usr/local/Ascend/ascend-toolkit/latest/lib64"),
    ):
        if q.exists():
            parts.append(str(q))
    prev = os.environ.get("LD_LIBRARY_PATH", "")
    if prev:
        parts.append(prev)
    os.environ["LD_LIBRARY_PATH"] = ":".join(parts)


def _cors_headers() -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }


def create_app(
    om_path: Path,
    vad_path: Path,
    tokens_path: Path,
    vad_threshold: float,
    min_silence: float,
) -> web.Application:
    _setup_import_paths(_repo_root())
    from vad_npu_infer import VadNpuInfer

    infer = VadNpuInfer(str(om_path), str(vad_path), str(tokens_path))

    async def health(_: web.Request) -> web.Response:
        return web.json_response(
            {"status": "ok", "service": "asr_http_upload_npu"},
            headers=_cors_headers(),
        )

    async def capabilities(_: web.Request) -> web.Response:
        """供前端发现双模式：流式 WS 与本 HTTP 上传。"""
        payload = {
            "modes": [
                {
                    "id": "streaming_sherpa_ws",
                    "description": "Sherpa online-websocket (Zipformer CPU ONNX)",
                    "protocol": "websocket",
                    "default_port": 6006,
                    "path_hint": "/",
                    "launcher": "python servers/websocket_server.py",
                },
                {
                    "id": "npu_multipart_upload",
                    "description": "VAD + SenseVoice dymdims OM (upload after record)",
                    "protocol": "http",
                    "endpoint": "POST /api/asr/npu/upload",
                    "field": "audio 或 file",
                },
            ]
        }
        return web.json_response(payload, headers=_cors_headers())

    async def upload_options(_: web.Request) -> web.Response:
        return web.Response(status=204, headers=_cors_headers())

    async def upload_post(request: web.Request) -> web.Response:
        try:
            reader = await request.multipart()
            audio_bytes: bytes | None = None
            filename = "upload.wav"

            while True:
                part = await reader.next()
                if part is None:
                    break
                name = getattr(part, "name", "") or ""
                if name not in ("audio", "file", "blob"):
                    continue
                if part.filename:
                    filename = part.filename
                audio_bytes = await part.read()
                break

            if not audio_bytes:
                return web.json_response(
                    {"ok": False, "error": "missing multipart field 'audio' or 'file'"},
                    status=400,
                    headers=_cors_headers(),
                )

            suffix = Path(filename).suffix.lower() or ".wav"
            if suffix not in (".wav", ".webm", ".ogg", ".flac", ".mp3", ".m4a"):
                suffix = ".wav"

            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            try:
                results = infer.process_file(
                    tmp_path, vad_threshold=vad_threshold, min_silence=min_silence
                )
                segments = [
                    {
                        "text": r["text"],
                        "tier": r["tier"],
                        "duration_sec": round(r["duration"], 4),
                        "elapsed_sec": round(r["elapsed"], 4),
                        "rtf": round(r["rtf"], 4),
                    }
                    for r in results
                ]
                out = {
                    "ok": True,
                    "mode": "npu_multipart_upload",
                    "segments": segments,
                    "text": " ".join(s["text"] for s in segments).strip(),
                }
                return web.json_response(out, headers=_cors_headers())
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        except Exception as exc:
            return web.json_response(
                {
                    "ok": False,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
                status=500,
                headers=_cors_headers(),
            )

    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_get("/api/asr/capabilities", capabilities)
    app.router.add_post("/api/asr/npu/upload", upload_post)
    app.router.add_options("/api/asr/npu/upload", upload_options)
    return app


def main() -> None:
    _merge_ld_library_path()
    repo = _repo_root()
    parser = argparse.ArgumentParser(description="HTTP multipart ASR (VAD + SenseVoice NPU)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument(
        "--port",
        type=int,
        default=8099,
        help="HTTP 监听端口（默认 8099，避免与 6006/8081 冲突）",
    )
    parser.add_argument(
        "--om",
        type=Path,
        default=repo / "ascend-npu-sensevoicce/models/sensevoice_dymdims_4tier.om",
    )
    parser.add_argument("--vad", type=Path, required=True, help="silero_vad.onnx")
    parser.add_argument(
        "--tokens",
        type=Path,
        default=repo
        / "ascend-npu-sensevoicce/sherpa-onnx-scripts-sense-voice/ascend-npu/tokens.txt",
    )
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--min-silence", type=float, default=0.5)
    args = parser.parse_args()

    for label, p in (
        ("--om", args.om.resolve()),
        ("--vad", args.vad.resolve()),
        ("--tokens", args.tokens.resolve()),
    ):
        if not p.is_file():
            print(f"[ERROR] {label} not found: {p}", file=sys.stderr)
            sys.exit(1)

    app = create_app(
        args.om.resolve(),
        args.vad.resolve(),
        args.tokens.resolve(),
        args.threshold,
        args.min_silence,
    )
    print(
        f"[INFO] ASR HTTP upload (NPU): http://{args.host}:{args.port}\n"
        f"[INFO] POST /api/asr/npu/upload  (multipart: audio|file)\n"
        f"[INFO] GET  /api/asr/capabilities  /health",
        flush=True,
    )
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
