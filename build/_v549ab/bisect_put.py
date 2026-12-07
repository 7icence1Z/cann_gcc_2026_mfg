# -*- coding: utf-8 -*-
"""二分 driver2.cpp 的 418：哪一段内容被 WAF 拦？"""
import base64
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"
RAW = (ROOT / "build/devlab/a2/driver2.cpp").read_bytes()
s, q = _devlab._session_and_query()


def ok(raw):
    try:
        _devlab.call("/put", "POST", {"path": REM + "/probe.bin", "b64": base64.b64encode(raw).decode()},
                     session=s, query=q)
        return True
    except Exception:
        return False


print("whole %6d B -> %s" % (len(RAW), "OK" if ok(RAW) else "BLOCK"))
lo, hi = 0, len(RAW)
if not ok(RAW):
    # 找到一个最小的被拦前缀窗口
    step = 512
    blocked = None
    for start in range(0, len(RAW), step):
        seg = RAW[start:start + step]
        if not ok(seg):
            print("blocked window @%d..%d (%d B)" % (start, start + len(seg), len(seg)))
            blocked = (start, start + len(seg))
            break
    if blocked:
        a, b = blocked
        while b - a > 32:
            mid = (a + b) // 2
            if not ok(RAW[a:mid]):
                b = mid
            elif not ok(RAW[mid:b]):
                a = mid
            else:
                print("neither half blocked alone: %d..%d" % (a, b))
                break
        seg = RAW[a:b]
        print("narrowed %d..%d (%d B)" % (a, b, len(seg)))
        print("---- repr ----")
        print(repr(seg.decode("utf-8", "replace")))
        print("---- context ----")
        print(RAW[max(0, a - 200):min(len(RAW), b + 200)].decode("utf-8", "replace"))
