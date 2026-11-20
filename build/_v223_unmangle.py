# -*- coding: utf-8 -*-
"""把 Tee-Object 写出的 UTF-16(GBK 误解码) 日志还原成原始 UTF-8 文本。

原理：PowerShell 把子进程的 UTF-8 字节按控制台码页(cp936)解码成字符串，
再以 UTF-16 落盘。反向 encode('cp936') 即得原始字节流，再按 UTF-8 解码。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

JOBS = [("build/_v223_gate.log", "build/logs/_v223_gate.txt"),
        ("build/_v223_cell_diff.log", "build/logs/_v223_cell_diff.txt")]

for src, dst in JOBS:
    p = os.path.join(ROOT, src)
    if not os.path.exists(p):
        print("缺失:", src)
        continue
    raw = open(p, "rb").read()
    if raw.startswith(b"\xff\xfe"):
        raw = raw[2:]
    txt = raw.decode("utf-16-le", "replace")
    try:
        back = txt.encode("cp936", "replace")
        rec = back.decode("utf-8", "replace")
    except Exception as e:                                   # pragma: no cover
        print("还原失败", src, e)
        continue
    bad = rec.count("\ufffd")
    with io.open(os.path.join(ROOT, dst), "w", encoding="utf-8", newline="\n") as f:
        f.write(rec)
    print("%s -> %s  %d 字符, U+FFFD=%d" % (src, dst, len(rec), bad))
