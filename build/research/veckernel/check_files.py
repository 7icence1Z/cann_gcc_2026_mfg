# -*- coding: utf-8 -*-
"""体检 build/research/veckernel/ 下本 agent 写的文件：UTF-8 + LF + 无控制字符。
并核对 ops/radius/v326-vecgate 的 kernel 仍是 v325 的逐字节拷贝（我全程没改它）。
"""
import io, os, hashlib

WD = os.path.dirname(os.path.abspath(__file__))
FILES = ["vec_shim2.h", "repro_wholereducemax.cpp", "AB.md", "repro_out.txt", "_shim_diff.txt"]

print("== 文本体检（UTF-8 + LF + 无控制字符）==")
ok = True
for f in FILES:
    p = os.path.join(WD, f)
    raw = open(p, "rb").read()
    crlf = raw.count(b"\r\n")
    cr = raw.count(b"\r")
    try:
        txt = raw.decode("utf-8")
        dec = "utf-8 OK"
    except UnicodeDecodeError as e:
        dec = "UTF-8 FAIL: %s" % e
        ok = False
    ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    bom = raw.startswith(b"\xef\xbb\xbf")
    flag = (crlf == 0 and cr == 0 and not ctrl and not bom and dec == "utf-8 OK")
    ok = ok and flag
    print("  %-24s %7d B  CRLF=%d bare-CR=%d ctrl=%d BOM=%s  %s  %s"
          % (f, len(raw), crlf, cr, len(ctrl), bom, dec, "PASS" if flag else "FAIL"))

print("\n== v326 kernel 仍是 v325 的逐字节拷贝？（我全程没碰它）==")
a = os.path.join(WD, "..", "..", "..", "ops", "radius", "v325-multiplex", "op_kernel", "radius.cpp")
b = os.path.join(WD, "..", "..", "..", "ops", "radius", "v326-vecgate", "op_kernel", "radius.cpp")
a, b = os.path.normpath(a), os.path.normpath(b)
ma = hashlib.md5(open(a, "rb").read()).hexdigest()
mb = hashlib.md5(open(b, "rb").read()).hexdigest()
print("  v325 kernel md5 = %s" % ma)
print("  v326 kernel md5 = %s" % mb)
print("  => %s" % ("IDENTICAL（未改动）" if ma == mb else "DIFFERS（有改动！）"))

print("\n总体: %s" % ("PASS" if ok else "FAIL"))
