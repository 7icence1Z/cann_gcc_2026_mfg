# -*- coding: utf-8 -*-
"""列出文件里所有被 WAF 拦的窗口（256 B 网格 + 逐窗二分到 32 B）。"""
import base64
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"
RAW = pathlib.Path(sys.argv[1]).read_bytes().replace(b"\r\n", b"\n")
STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 256
s, q = _devlab._session_and_query()
hits = []


def blocked(raw):
    try:
        _devlab.call("/put", "POST", {"path": REM + "/probe.bin", "b64": base64.b64encode(raw).decode()},
                     session=s, query=q)
        return False
    except Exception:
        return True


for start in range(0, len(RAW), STEP):
    seg = RAW[start:start + STEP]
    if not blocked(seg):
        continue
    a, b = start, start + len(seg)
    while b - a > 32:
        mid = (a + b) // 2
        if blocked(RAW[a:mid]):
            b = mid
        elif blocked(RAW[mid:b]):
            a = mid
        else:
            break
    hits.append((a, b))
    print("BLOCK %d..%d  %r" % (a, b, RAW[a:b].decode("utf-8", "replace")))
print("---- 共 %d 个窗口，文件 %d B ----" % (len(hits), len(RAW)))
