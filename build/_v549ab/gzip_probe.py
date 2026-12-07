# -*- coding: utf-8 -*-
"""验证：gzip 后的 payload 是否绕过 WAF 的内容签名（b64(gzip(x)) 解码后是二进制）。"""
import base64
import gzip
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"
RAW = (ROOT / "build/devlab/a2/driver2.cpp").read_bytes()
s, q = _devlab._session_and_query()

for label, payload in (
    ("plain  driver2.cpp", RAW),
    ("gzip   driver2.cpp", gzip.compress(RAW, 9)),
):
    try:
        _devlab.call("/put", "POST",
                     {"path": REM + "/probe_%s.bin" % label.split()[0], "b64": base64.b64encode(payload).decode()},
                     session=s, query=q)
        print("OK    %-20s %6d B" % (label, len(payload)))
    except Exception as e:
        print("BLOCK %-20s %6d B  %s" % (label, len(payload), str(e)[:80]))
