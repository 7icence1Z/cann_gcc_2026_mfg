# -*- coding: utf-8 -*-
import io, hashlib, os, re

PKG = r"2_roxy\overnight_1124_querycells\v717-querycells"
BASE = r"ops\radius\v648-finegate"

for f in ["op_host/radius.cpp", "op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h"]:
    a = os.path.join(PKG, f)
    b = os.path.join(BASE, f)
    ta = io.open(a, encoding="utf-8", newline="").read()
    tb = io.open(b, encoding="utf-8", newline="").read()
    print("%-32s pkg %6d B  base %6d B  %s" % (
        f, len(ta.encode("utf-8")), len(tb.encode("utf-8")),
        "逐字节相同" if ta == tb else "不同"))
    for ln in ta.split("\n"):
        s = ln.strip()
        if s.startswith("#include"):
            print("      inc:", s)
print()
gu = io.open(os.path.join(PKG, "op_host/radius.cpp"), encoding="utf-8", newline="").read()
for m in re.finditer(r".*GetWorkspaceSizes.*|.*SetBlockDim.*|.*ASCENDC_TPL.*", gu):
    print("host:", m.group(0).strip()[:110])
kn = io.open(os.path.join(PKG, "op_kernel/radius.cpp"), encoding="utf-8", newline="").read()
print()
for m in re.finditer(r".*(TOTAL_UB|UB_MAX|192\s*\*\s*1024|188\s*\*\s*1024|UBB\s*=|ubEnd\s*=).*", kn):
    print("ub:", m.group(0).strip()[:110])
print()
print("CRLF kernel:", kn.count("\r\n"), " lines:", kn.count("\n"))
print("md5 kernel:", hashlib.md5(io.open(os.path.join(PKG, "op_kernel/radius.cpp"), "rb").read()).hexdigest().upper())
