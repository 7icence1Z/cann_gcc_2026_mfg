# -*- coding: utf-8 -*-
"""[v1032-cellgroup] 交付面自检（只读）：跑完后按 P-C 包的六条硬判据里"格式面"打表。"""
import hashlib
import os
import re
import sys

PKG = r"ops\radius\v1032-cellgroup"
PAR = r"ops\radius\v940-c2vec"


def files(root):
    out = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            out.append(os.path.join(dp, f))
    return sorted(out)


def main():
    print("== 包内文件清单 ==")
    src = []
    for p in files(PKG):
        rel = os.path.relpath(p, PKG).replace("\\", "/")
        print("%-32s %8d B" % (rel, os.path.getsize(p)))
        if rel.endswith((".cpp", ".h")):
            src.append(rel)
    print("源码文件数 =", len(src), src)

    bad = []
    for rel in src:
        p = os.path.join(PKG, rel)
        b = open(p, "rb").read()
        crlf = b.count(b"\r\n")
        lonecr = b.count(b"\r") - crlf
        txt = b.decode("utf-8")
        ctrl = [(i, hex(ord(c))) for i, c in enumerate(txt) if ord(c) < 0x20 and c not in "\n\t"]
        nonascii_note = ""
        if crlf or lonecr:
            bad.append("%s CRLF=%d 裸CR=%d" % (rel, crlf, lonecr))
        if ctrl:
            bad.append("%s 控制字符 %r" % (rel, ctrl[:5]))
        print("%-32s CRLF=%d 裸CR=%d 控制符=%d  UTF8解码=%s  md5=%s"
              % (rel, crlf, lonecr, len(ctrl), "OK",
                 hashlib.md5(b).hexdigest().upper()))
        if rel.endswith(".cpp"):
            print("     (float)( 出现 %d 次；逐一人工核参数符号性见 NOTES §4.2"
                  % len(re.findall(r"\(float\)\(", txt)))

    tot = sum(os.path.getsize(os.path.join(PKG, f)) for f in src)
    print("\n源码总字节 = %d (上限 400896 = 391.5KB)" % tot)
    print("内核 radius.cpp = %d B，md5 = %s"
          % (os.path.getsize(os.path.join(PKG, "op_kernel", "radius.cpp")),
             hashlib.md5(open(os.path.join(PKG, "op_kernel", "radius.cpp"), "rb").read()).hexdigest().upper()))
    print("宿主 radius.cpp = %d B（与父包逐字节相同 = %s）"
          % (os.path.getsize(os.path.join(PKG, "op_host", "radius.cpp")),
             open(os.path.join(PKG, "op_host", "radius.cpp"), "rb").read()
             == open(os.path.join(PAR, "op_host", "radius.cpp"), "rb").read()))
    for rel in src:
        same = (open(os.path.join(PKG, rel), "rb").read()
                == open(os.path.join(PAR, rel), "rb").read())
        print("  %-32s vs v940: %s" % (rel, "逐字节相同" if same else "已改"))
    if bad:
        print("\n!!! 不干净:")
        for x in bad:
            print("   ", x)
        return 1
    print("\nRESULT: HYGIENE OK")
    return 0


sys.exit(main())
