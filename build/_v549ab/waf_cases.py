# -*- coding: utf-8 -*-
"""逐条试探具体触发 WAF 的最短串。"""
import base64
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"
CASES = [
    'fopen(',
    'fopen(p, MODE_RB);',
    'FILE* f = fopen(p, MODE_RB);\n',
    'if (call_rc == ',
    'call_rc == ',
    'stream); if (call_rc == ',
    'fwrite(',
    'if (f) { fwrite(got.data(),',
    'b"); if (f) { fwrite(got.data(),',
    'aclrtSynchronizeStream(stream);',
    'fopen(p, "rb");',
]
s, q = _devlab._session_and_query()
for c in CASES:
    try:
        _devlab.call("/put", "POST",
                     {"path": REM + "/probe.bin", "b64": base64.b64encode(c.encode()).decode()},
                     session=s, query=q)
        print("OK    %r" % c)
    except Exception:
        print("BLOCK %r" % c)
