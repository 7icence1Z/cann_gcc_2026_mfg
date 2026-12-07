#!/usr/bin/env python3
"""Task 4：CPU WebSocket 流式 ASR 服务入口。

等价于 harness/run_server_cpu.sh：启动 sherpa自带二进制
`sherpa-onnx-online-websocket-server`（Zipformer transducer INT8 ONNX + CPU）。

说明见 harness/README.md「Task 4：CPU WebSocket 流式 ASR 服务」。

服务端向客户端推送的 JSON 形如：
  {"text": "...", "is_final": true|false}

使用前请先在板子上完成 harness 编译（至少已生成 sherpa-onnx-lib/build 目录）。
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_ld_paths(build_dir: Path) -> list[str]:
    ascend = Path("/usr/local/Ascend/ascend-toolkit/latest/lib64")
    ort = build_dir / "_deps/onnxruntime-src/lib"
    lib = build_dir / "lib"
    return [str(lib), str(ort), str(ascend)]


def _merge_ld_library_path(extra_dirs: list[str]) -> str:
    prev = os.environ.get("LD_LIBRARY_PATH", "")
    parts = extra_dirs + ([prev] if prev else [])
    return ":".join(parts)


def main() -> None:
    root = _repo_root()
    default_build = root / "demo/sherpa-onnx-lib/build"
    default_models = root / "sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23"

    parser = argparse.ArgumentParser(
        description="Start sherpa-onnx-online-websocket-server (Task 4 CPU baseline).",
    )
    parser.add_argument(
        "--sherpa-build",
        type=Path,
        default=default_build,
        help="Path to sherpa-onnx-lib build directory (contains bin/ and lib/).",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=default_models,
        help="Directory with tokens.txt + encoder/decoder/joiner .onnx",
    )
    parser.add_argument("--port", type=int, default=6006, help="WebSocket listen port.")
    parser.add_argument(
        "--num-work-threads",
        type=int,
        default=2,
        help="NN/decoding worker threads (matches run_server_cpu.sh default).",
    )
    parser.add_argument(
        "--provider",
        default="cpu",
        help="ONNXRuntime execution provider (Task 4 uses cpu).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Optional log file path (default: server logs to stdout only).",
    )
    args = parser.parse_args()

    build: Path = args.sherpa_build.resolve()
    bin_path = build / "bin/sherpa-onnx-online-websocket-server"
    if not bin_path.is_file():
        print(
            f"[ERROR] Binary not found: {bin_path}\n"
            "Build sherpa-onnx-lib first, e.g.  cd harness && bash build.sh build",
            file=sys.stderr,
        )
        sys.exit(1)

    mdir: Path = args.model_dir.resolve()
    tokens = mdir / "tokens.txt"
    enc = mdir / "encoder-epoch-99-avg-1.int8.onnx"
    dec = mdir / "decoder-epoch-99-avg-1.int8.onnx"
    join = mdir / "joiner-epoch-99-avg-1.int8.onnx"
    for p in (tokens, enc, dec, join):
        if not p.is_file():
            print(f"[ERROR] Missing model file: {p}", file=sys.stderr)
            sys.exit(1)

    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = _merge_ld_library_path(_default_ld_paths(build))

    cmd: list[str] = [
        str(bin_path),
        f"--port={args.port}",
        f"--num-work-threads={args.num_work_threads}",
        f"--tokens={tokens}",
        f"--encoder={enc}",
        f"--decoder={dec}",
        f"--joiner={join}",
        f"--provider={args.provider}",
    ]
    if args.log_file is not None:
        cmd.append(f"--log-file={args.log_file.resolve()}")

    print("[INFO] Task 4 — sherpa-onnx-online-websocket-server")
    print(f"[INFO] listen 0.0.0.0:{args.port}  provider={args.provider}")
    print(f"[INFO] cmd: {' '.join(cmd)}", flush=True)

    proc = subprocess.Popen(cmd, env=env, cwd=str(build))

    def _stop(*_a: object) -> None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    ret = proc.wait()
    sys.exit(ret if ret is not None else 1)


if __name__ == "__main__":
    main()
