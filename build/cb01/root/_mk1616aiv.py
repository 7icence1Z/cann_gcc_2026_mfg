# -*- coding: utf-8 -*-
import hashlib, shutil
from pathlib import Path
R = Path(r"D:\cann_gcc_2026_mfg")
SRC = R/"ops"/"radius"/"v940-c2vec"
DST = R/"ops"/"radius"/"v1616-aivonly"
P929 = R/"ops"/"radius"/"v970-tplkt"/"op_kernel"/"tiling_key_radius.h"
if DST.exists(): raise SystemExit("exists")
shutil.copytree(SRC, DST)
tk = DST/"op_kernel"/"tiling_key_radius.h"
t = tk.read_text(encoding="utf-8")
anchor = "        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),\n"
assert t.count(anchor) == 1, ("anchor", t.count(anchor))
add = "        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n"
assert add not in t
nt = t.replace(anchor, anchor + add)
tk.write_text(nt, encoding="utf-8", newline="\n")
# 逐字核对：与真机先例 v970 的写法必须一致
a = [l.strip() for l in nt.split("\n") if "KERNEL_TYPE_SEL" in l]
b = [l.strip() for l in P929.read_text(encoding="utf-8").split("\n") if "KERNEL_TYPE_SEL" in l]
print("新建行 :", a); print("先例行 :", b); assert a == b, "不一致"
for tag, p in (("op_kernel/radius.cpp", DST/"op_kernel"/"radius.cpp"),
               ("op_host/radius.cpp", DST/"op_host"/"radius.cpp"),
               ("op_kernel/radius_tiling.h", DST/"op_kernel"/"radius_tiling.h"),
               ("op_kernel/tiling_key_radius.h", tk)):
    bs = p.read_bytes()
    print("%-30s %7d B  CRLF=%d  md5 %s" % (tag, len(bs), bs.count(b"\r\n"), hashlib.md5(bs).hexdigest().upper()))
print("SELF-CHECK OK")
