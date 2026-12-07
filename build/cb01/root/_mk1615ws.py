# -*- coding: utf-8 -*-
import hashlib, shutil
from pathlib import Path
ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC  = ROOT / "ops" / "radius" / "v940-c2vec"
DST  = ROOT / "ops" / "radius" / "v1615-ws4k"
if DST.exists(): raise SystemExit("exists")
shutil.copytree(SRC, DST)
hp = DST / "op_host" / "radius.cpp"
ht = hp.read_text(encoding="utf-8", newline="")
A = "    currentWorkspace[0] = 0;"
B = ("    // [v1615-ws4k \u00b7 \u672c\u5305\u552f\u4e00\u53d8\u91cf] workspace 0 -> 4096\u3002\u7eaf\u63a2\u9488\uff1a\u5185\u6838\u4e00\u5b57\u4e0d\u6539\u3002\n"
     "    //   \u76ee\u7684\uff1a\u95ee\u300c\u975e\u96f6 workspace \u7684\u60e9\u7f5a\u5230\u5e95\u662f\u5f00\u5173\u8fd8\u662f\u6309\u5927\u5c0f\u300d\u3002\u5047\u5982\u22480 \u21d2\n"
     "    //   \u300c\u6309\u7a7a\u95f4\u91cd\u6392\u70b9 + \u4e0b\u6807\u8868\u300d\u6574\u65cf\u89e3\u9501\uff08`build/cb01/root/V1615_DESIGN.md`\uff09\u3002\n"
     "    currentWorkspace[0] = 4096;")
assert ht.count(A) == 1, ht.count(A)
hp.write_text(ht.replace(A, B), encoding="utf-8", newline="\n")
for tag, p in (("op_host/radius.cpp", hp), ("op_kernel/radius.cpp", DST/"op_kernel"/"radius.cpp")):
    b = p.read_bytes()
    print("%-22s %7d B  CRLF=%d  md5 %s" % (tag, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest().upper()))
assert hp.read_text(encoding="utf-8").count("= 4096;") == 1
print("SELF-CHECK OK")
