# -*- coding: utf-8 -*-
"""Hygiene + byte-identity self-test for the v2443-c3ops (unchanged control) package.

Checks (all read-only):
  1. CRLF == 0, bare CR == 0, BOM == False, U+FFFD == 0, control chars == 0
     for every text file this session wrote.
  2. The four submit files are byte-identical to the parent package
     ops/radius/v2335-us4-fma, and the total stays < 390000 B.
  3. workspace[0] is still the literal 0 in op_host.
"""
import hashlib
import os

ROOT = r"D:\cann_gcc_2026_mfg"
PKG = os.path.join(ROOT, "ops", "radius", "v2443-c3ops")
PAR = os.path.join(ROOT, "ops", "radius", "v2335-us4-fma")
FILES = [r"op_host\radius.cpp", r"op_kernel\radius.cpp",
         r"op_kernel\radius_tiling.h", r"op_kernel\tiling_key_radius.h"]
TEXTS = [os.path.join(PKG, "NOTES.md"),
         os.path.join(ROOT, "build", "c3cap", "C3_CAP_1204.md"),
         os.path.join(ROOT, "build", "c3cap", "ub.py"),
         os.path.join(ROOT, "build", "c3cap", "selftest.py")]

MD5_PARENT = {
    r"op_host\radius.cpp": "3A9117F4CBEC71B55C9DC38203ABCD38",
    r"op_kernel\radius_tiling.h": "1036A15004028CF2B3069319C56A7618",
    r"op_kernel\tiling_key_radius.h": "AFADA4AE46BF3485043760DD0BD40BDE",
}


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest().upper()


def main():
    ok = True
    print("== 1. hygiene ==")
    for p in TEXTS:
        raw = open(p, "rb").read()
        txt = raw.decode("utf-8")
        crlf = raw.count(b"\r\n")
        bare = raw.count(b"\r") - crlf
        bom = raw.startswith(b"\xef\xbb\xbf")
        fffd = txt.count("\ufffd")
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
        good = (crlf == 0 and bare == 0 and not bom and fffd == 0 and not ctrl)
        ok &= good
        print("  %-52s %s  bytes=%-7d crlf=%d cr=%d bom=%s fffd=%d ctrl=%d"
              % (os.path.relpath(p, ROOT), "OK  " if good else "FAIL",
                 len(raw), crlf, bare, bom, fffd, len(ctrl)))

    print("== 2. four files vs parent (v2335-us4-fma) ==")
    total = 0
    for rel in FILES:
        a, b = os.path.join(PKG, rel), os.path.join(PAR, rel)
        ma, mb = md5(a), md5(b)
        sa, sb = os.path.getsize(a), os.path.getsize(b)
        total += sa
        same = (ma == mb and sa == sb)
        ok &= same
        exp = MD5_PARENT.get(rel)
        tag = "SAME" if same else "DIFF"
        if exp is not None:
            tag += " | pinned=%s" % ("MATCH" if ma == exp else "MISMATCH")
            ok &= (ma == exp)
        print("  %-40s %7d B  %s  %s" % (rel, sa, tag, ma))
    print("  TOTAL = %d B  (< 390000 : %s ; slack = %d)"
          % (total, total < 390000, 390000 - total))
    ok &= total < 390000

    print("== 3. workspace / host tiling ==")
    host = open(os.path.join(PKG, r"op_host\radius.cpp"), encoding="utf-8").read()
    for pat in ("currentWorkspace[0] = 0", "GetWorkspaceSizes(1)[0] = 0",
                "workspaceSize[0] = 0"):
        if pat in host:
            ok &= (pat == "currentWorkspace[0] = 0")
            print("  found: %r  -> workspace = 0" % pat)
    print("\nRESULT: %s" % ("ALL OK" if ok else "FAILED"))


if __name__ == "__main__":
    main()
