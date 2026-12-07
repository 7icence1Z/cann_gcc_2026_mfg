# -*- coding: utf-8 -*-
"""把 Codex 交在 2_roxy/ 的两包提升成正式变体包，并核对血统：md5、字节、CRLF、其余三文件是否与 v648 逐字节相同。"""
import hashlib
import io
import os
import shutil

BASE = r"ops\radius\v648-finegate"
EXPECT = {
    "v700-countonly": ("BCAC79517B0E16AFBAB21E7912EEFD59", 145417),
    "v701-qpair": ("7628385428DA13BBEC9CC634C33EE76C", 146834),
}
FILES = [r"op_kernel\radius.cpp", r"op_kernel\radius_tiling.h", r"op_kernel\tiling_key_radius.h",
         r"op_host\radius.cpp"]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest().upper()


for name, (want_md5, want_len) in EXPECT.items():
    src = os.path.join("2_roxy", name)
    dst = os.path.join("ops", "radius", name)
    if os.path.exists(dst):
        print("已存在，跳过复制:", dst)
    else:
        shutil.copytree(src, dst)
    p = os.path.join(dst, r"op_kernel\radius.cpp")
    raw = open(p, "rb").read()
    got = hashlib.md5(raw).hexdigest().upper()
    print("%-16s md5=%s %s  字节=%d %s  CRLF=%d" % (
        name, got, "OK" if got == want_md5 else "!! 与 NOTES 不符",
        len(raw), "OK" if len(raw) == want_len else "!! 与 NOTES 不符",
        raw.count(b"\r\n")))
    for f in FILES[1:]:
        a = md5(os.path.join(BASE, f))
        b = md5(os.path.join(dst, f))
        print("   %-30s %s" % (f, "同基线" if a == b else "!! 与基线不同"))
    notes = os.path.join(dst, "NOTES.md")
    print("   NOTES.md", "有" if os.path.exists(notes) else "!! 缺")
