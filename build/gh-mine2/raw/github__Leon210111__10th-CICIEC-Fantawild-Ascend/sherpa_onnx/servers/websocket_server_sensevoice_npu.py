#!/usr/bin/env python3
"""Task 3 WebSocket：VAD(CPU) + SenseVoice OM(NPU)，与 harness/vad_npu_infer 同链路。

不向 PC 推送流式 Sherpa-online 二进制协议，而是：
  · 前端按块发送 float32 PCM（单声道，16 kHz，小端）。
  · 服务端用 Silero 做端点分割，每说完一段就送一条 JSON。

与 Task4 的 `websocket_server.py`（Zipformer ONNX / CPU）独立；默认监听 **6007**，避免与 6006 冲突。

依赖：conda 环境与 `vad_npu_infer.py` 一致（numpy、soundfile、kaldi_native_fbank、onnxruntime、ais_bench）。
额外：`pip install websockets`

用法见 harness/README.md「Task 3 WebSocket」。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _setup_import_paths(repo: Path) -> None:
    # harness/vad_npu_infer.py & ais_bench (InferSession)
    harness = repo / "harness"
    bench_tool = repo / "demo/ais_bench/tools/ais-bench_workload/tool"
    for p in (harness, bench_tool):
        p = str(p.resolve())
        if p not in sys.path:
            sys.path.insert(0, p)


def _merge_ld_library_path() -> None:
    """与 Sherpa ONNX 一致，挂上 Ascend / ORT（OM 推理需要 libascend_hal 等）。"""
    build = _repo_root() / "demo/sherpa-onnx-lib/build"
    parts = []
    ort = build / "_deps/onnxruntime-src/lib"
    lib = build / "lib"
    ascend = Path("/usr/local/Ascend/ascend-toolkit/latest/lib64")
    for q in (lib, ort, ascend):
        if q.exists():
            parts.append(str(q))
    prev = os.environ.get("LD_LIBRARY_PATH", "")
    if prev:
        parts.append(prev)
    os.environ["LD_LIBRARY_PATH"] = ":".join(parts)


async def _handle_client(
    ws,
    vad_threshold: float,
    min_silence_s: float,
    om_path: Path,
    vad_path: Path,
    tokens_path: Path,
) -> None:
    import numpy as np
    from vad_npu_infer import VadNpuInfer, SAMPLE_RATE, VAD_CHUNK

    infer = VadNpuInfer(str(om_path), str(vad_path), str(tokens_path))
    vad_threshold_loc = vad_threshold
    silence_limit = int(min_silence_s * SAMPLE_RATE / VAD_CHUNK)

    pending = np.array([], dtype=np.float32)
    speech_buf: list[float] = []
    in_speech = False
    silence_frames = 0

    async def finalize_segment() -> None:
        nonlocal speech_buf, in_speech, silence_frames
        if not speech_buf:
            return
        seg = np.array(speech_buf, dtype=np.float32)
        text, elapsed, dur, tier = infer.infer_segment(seg)
        rtf = elapsed / dur if dur > 0 else 0.0
        out = {
            "type": "asr_segment",
            "text": text,
            "tier": tier,
            "duration_sec": round(dur, 4),
            "elapsed_sec": round(elapsed, 4),
            "rtf": round(rtf, 4),
            "sample_rate": SAMPLE_RATE,
        }
        await ws.send(json.dumps(out, ensure_ascii=False))
        speech_buf = []
        in_speech = False
        silence_frames = 0

    await ws.send(
        json.dumps(
            {
                "type": "ready",
                "message": "发送 float32 PCM 块（mono 16kHz）；也可用 JSON {\"type\":\"flush\"} 强制结束当前语音段",
                "sample_rate": SAMPLE_RATE,
            },
            ensure_ascii=False,
        )
    )

    try:
        while True:
            message = await ws.recv()
            if isinstance(message, str):
                try:
                    payload = json.loads(message)
                except json.JSONDecodeError:
                    continue
                cmd = payload.get("type") or ""
                if cmd in ("flush", "end_segment", "commit"):
                    await finalize_segment()
                continue

            if not isinstance(message, (bytes, bytearray)):
                continue
            if len(message) % 4 != 0:
                await ws.send(
                    json.dumps(
                        {"type": "error", "message": "binary length must be multiple of 4 (float32)"},
                        ensure_ascii=False,
                    )
                )
                continue

            pcm = np.frombuffer(message, dtype=np.float32)
            pending = np.concatenate([pending, pcm])

            while pending.size >= VAD_CHUNK:
                chunk = pending[:VAD_CHUNK].astype(np.float32)
                pending = pending[VAD_CHUNK:]
                prob = infer.vad_chunk(chunk)

                if prob > vad_threshold_loc:
                    in_speech = True
                    silence_frames = 0
                    speech_buf.extend(chunk.tolist())
                elif in_speech:
                    speech_buf.extend(chunk.tolist())
                    silence_frames += 1
                    if silence_frames >= silence_limit:
                        await finalize_segment()
    finally:
        if speech_buf:
            try:
                await finalize_segment()
            except Exception:
                pass


async def _main_async(args: argparse.Namespace) -> None:
    try:
        import websockets
    except ImportError:
        print("请先安装: pip install websockets", file=sys.stderr)
        sys.exit(1)

    repo = _repo_root()
    _setup_import_paths(repo)
    om = Path(args.om).resolve()
    vad = Path(args.vad).resolve()
    tokens = Path(args.tokens).resolve()
    for label, p in (("--om", om), ("--vad", vad), ("--tokens", tokens)):
        if not p.is_file():
            print(f"[ERROR] {label} file not found: {p}", file=sys.stderr)
            sys.exit(1)

    async def _conn(ws):
        try:
            await _handle_client(
                ws,
                vad_threshold=args.threshold,
                min_silence_s=args.min_silence,
                om_path=om,
                vad_path=vad,
                tokens_path=tokens,
            )
        except Exception as exc:
            try:
                await ws.send(json.dumps({"type": "error", "message": str(exc)}, ensure_ascii=False))
            except Exception:
                pass

    async with websockets.serve(_conn, args.host, args.port, max_size=None):
        print(
            f"[INFO] SenseVoice+VAD WS (Task3): ws://{args.host}:{args.port}\n"
            f"[INFO] om={om}\n[INFO] vad={vad}",
            flush=True,
        )
        await asyncio.Future()


def main() -> None:
    repo = _repo_root()
    _merge_ld_library_path()
    parser = argparse.ArgumentParser(description="Task3 WebSocket: VAD + SenseVoice NPU (vad_npu_infer pipeline)")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    parser.add_argument(
        "--port",
        type=int,
        default=6007,
        help="监听端口（默认 6007，与 Task4/6006 错开）",
    )
    parser.add_argument(
        "--om",
        type=Path,
        default=repo / "ascend-npu-sensevoicce/models/sensevoice_dymdims_4tier.om",
        help="sensevoice_dymdims_4tier.om",
    )
    parser.add_argument(
        "--vad",
        type=Path,
        required=False,
        help="silero_vad.onnx（必带；无默认路径）",
    )
    parser.add_argument(
        "--tokens",
        type=Path,
        default=repo
        / "ascend-npu-sensevoicce/sherpa-onnx-scripts-sense-voice/ascend-npu/tokens.txt",
        help="tokens.txt",
    )
    parser.add_argument("--threshold", type=float, default=0.5, help="VAD 阈值")
    parser.add_argument("--min-silence", type=float, default=0.5, help="切段静音秒数")

    pa = parser.parse_args()
    if pa.vad is None:
        print("[ERROR] 必须指定 --vad /path/to/silero_vad.onnx", file=sys.stderr)
        sys.exit(1)

    asyncio.run(_main_async(pa))


if __name__ == "__main__":
    main()
