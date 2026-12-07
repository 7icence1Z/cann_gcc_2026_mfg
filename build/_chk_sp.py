# -*- coding: utf-8 -*-
import io, hashlib, os

LF = bytes([10])
for name in ["v717-spfix", "v718-spbuild"]:
    d = os.path.join("ops", "radius", name)
    if not os.path.isdir(d):
        print(name, "缺目录")
        continue
    print("===", name, "files =", sorted(os.listdir(d)))
    k = os.path.join(d, "op_kernel", "radius.cpp")
    b = io.open(k, "rb").read()
    print("  kernel md5 %s  bytes %d  CRLF %d  lines %d" % (
        hashlib.md5(b).hexdigest().upper(), len(b), b.count(b"\r\n"), b.count(LF)))
    print("  NOTES.md:", os.path.exists(os.path.join(d, "NOTES.md")))
    for f in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
        x = io.open(os.path.join("ops/radius/v648-finegate", f), "rb").read()
        y = io.open(os.path.join(d, f), "rb").read()
        print("  ", f, "same" if x == y else "DIFF")
