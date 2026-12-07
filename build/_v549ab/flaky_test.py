# -*- coding: utf-8 -*-
"""同一个无害 payload 连发 N 次，统计 418 率 —— 判断是「内容签名」还是「随机/限流」。"""
import base64
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
RAW = b"hello world, nothing suspicious here\n"
s, q = _devlab._session_and_query()
bad = 0
for i in range(N):
    try:
        _devlab.call("/put", "POST", {"path": REM + "/probe.bin", "b64": base64.b64encode(RAW).decode()},
                     session=s, query=q)
        sys.stdout.write(".")
    except Exception:
        bad += 1
        sys.stdout.write("X")
    sys.stdout.flush()
    time.sleep(0.15)
print("\n%d/%d blocked (%.0f%%)" % (bad, N, 100.0 * bad / N))
