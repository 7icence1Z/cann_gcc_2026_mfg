# -*- coding: utf-8 -*-
"""_selfcheck.py —— 交付物边界自检：CRLF / 裸 CR / 控制字符 / U+FFFD / 字节 / 行 / md5。"""
import hashlib
import os
import sys

TARGETS = [
    os.path.join("build", "launchcost", "REPORT.md"),
    os.path.join("build", "launchcost", "_armsize.py"),
]


def check(rel):
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), rel)
    if not os.path.isfile(p):
        return "MISSING %s" % rel
    b = open(p, "rb").read()
    t = b.decode("utf-8")
    crlf = b.count(b"\r\n")
    cr = b.count(b"\r") - crlf
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"]
    fffd = t.count("\ufffd")
    lines = t.count("\n") + (1 if t and not t.endswith("\n") else 0)
    return ("%-34s bytes=%6d lines=%4d md5=%s CRLF=%d CR=%d ctrl=%d U+FFFD=%d"
            % (rel, len(b), lines, hashlib.md5(b).hexdigest().upper(),
               crlf, cr, len(ctrl), fffd))


def main():
    bad = 0
    out = []
    for r in TARGETS:
        s = check(r)
        out.append(s)
        if s.startswith("MISSING"):
            bad += 1
            continue
        # 解析自检字段
        kv = dict(x.split("=") for x in s.split() if "=" in x and x.split("=")[0] in
                  ("CRLF", "CR", "ctrl", "U+FFFD"))
        if any(int(v) != 0 for v in kv.values()):
            bad += 1
    out.append("RESULT: %s" % ("OK" if bad == 0 else "FAIL (%d)" % bad))
    txt = "\n".join(out) + "\n"
    sys.stdout.write(txt)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "_selfcheck.txt"), "wb") as f:
        f.write(txt.encode("utf-8"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
