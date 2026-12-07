# -*- coding: utf-8 -*-
"""诊断 /put：418 是 WAF 拦路径、拦内容，还是重复建会话？"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

REM = "/workspace/dsh/wr/ab/up"


def try_put(session, query, remote, raw, label):
    try:
        r = _devlab.call("/put", "POST", {"path": remote, "b64": __import__("base64").b64encode(raw).decode()},
                         session=session, query=query)
        print("OK   %-28s -> %s  %s" % (label, remote, str(r)[:120]))
        return True
    except Exception as e:
        print("FAIL %-28s -> %s  %s" % (label, remote, str(e)[:160]))
        return False


s, q = _devlab._session_and_query()
print("session ready; query head=%s" % q[:40])
try_put(s, q, REM + "/t1.txt", b"hello\n", "small text (reuse)")
try_put(s, q, "/workspace/dsh/wr/up/t2.txt", b"hello\n", "small text other dir")
try_put(s, q, REM + "/t3.cpp", (ROOT / "build/devlab/a2/driver2.cpp").read_bytes(), "driver2.cpp whole")
try_put(s, q, REM + "/t4.bin", (ROOT / "build/_v549ab/fxA/ptrx.bin").read_bytes(), "ptrx.bin binary")
