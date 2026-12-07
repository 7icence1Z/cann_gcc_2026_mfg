# -*- coding: utf-8 -*-
import hashlib, shutil, sys
from pathlib import Path
ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC  = ROOT / "ops" / "radius" / "v940-c2vec"
NQ   = 96
DST  = ROOT / "ops" / "radius" / "v1614-cellnq96"
if DST.exists(): raise SystemExit("exists")
shutil.copytree(SRC, DST)
kp = DST / "op_kernel" / "radius.cpp"
kt = kp.read_text(encoding="utf-8", newline="")
A = """            for (int first=0; first<size; first+=512) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);
            }"""
B = """            // [v1614 \u00b7 \u672c\u5305\u552f\u4e00\u53d8\u91cf] \u67e5\u8be2\u7ec4\u5bbd 512 \u2192 96\u3002
            //   \u8bed\u4e49\u5fc5\u5bf9\uff08\u7ed3\u6784\u8bba\u8bc1\uff09\uff1a`RadiusCellGroup` \u7684 lo/hi \u662f**\u672c\u7ec4\u67e5\u8be2**\u7684\u5305\u56f4\u76d2\uff0c
            //   \u5019\u9009\u96c6 = \u300c\u5230\u76d2\u8ddd\u79bb \u2264 r2 \u7684\u70b9\u300d\uff1b\u67e5\u8be2\u5728\u76d2\u5185 \u21d2 \u547d\u4e2d\u70b9\u5fc5\u5728\u76d2\u7684 r-\u90bb\u57df\u5185
            //   \u21d2 \u5019\u9009\u96c4\u6052\u4e3a\u547d\u4e2d\u7684\u8d85\u96c6\u3002\u76d2\u6536\u7d27\u53ea\u6536\u7d27\u8d85\u96c6 \u21d2 \u4efb\u610f nq \u7ed3\u679c\u9010\u5b57\u8282\u76f8\u540c\u3002
            //   \u4e3a\u4ec0\u4e48\u503c\u5f97\uff1aGroup \u7684 O(n) \u626b\u6bcf\u8c03\u4e00\u6b21\u4ed8\u4e00\u6b21 \u21d2 \u6bcf\u67e5\u8be2 \u221d 1/nq\uff1b
            //     \u5019\u9009\u6c60 used \u968f\u76d2\u9762\u79ef \u221d nq\uff0c\u4e0b\u754c = \u5355\u70b9\u90bb\u57df\uff08c5 \u5b9e\u6d4b\u5c0f\u5cf0 552\uff09\u3002
            //   \u4e3a\u4ec0\u4e48\u662f 96 \u800c\u4e0d\u662f 192\uff1aL1701 `nc=(n>32768)?40:80` \u21d2 c5 `size\u22485376/40=134`\u3001
            //     c4 `size\u224822272/80=278`\u3002\u4e0a\u4e00\u7248 v1613 \u53d6 192 \u5bf9 c5 \u662f no-op\uff08\u672a\u53d1\uff09\u300296 \u4ece\u4e24\u683c\u90fd\u771f\u6298\u3002
            //   \u26a0\ufe0f `RadiusCellRows`\uff08O(m) \u90a3\u6b65\uff09\u5728 L1759 \u662f**\u6bcf cell \u4e00\u6b21**\uff0c\u672c\u6539\u52a8**\u4e0d\u78b0\u5b83**\u3002
            for (int first=0; first<size; first+=96) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,
                                         size-first<96 ? size-first : 96);
            }"""
assert kt.count(A) == 1, kt.count(A)
kp.write_text(kt.replace(A, B), encoding="utf-8", newline="\n")
for tag, p in (("op_kernel/radius.cpp", kp), ("op_host/radius.cpp", DST/"op_host"/"radius.cpp")):
    b = p.read_bytes()
    print("%-22s %7d B  CRLF=%d  md5 %s" % (tag, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest().upper()))
t = kp.read_text(encoding="utf-8")
assert t.count("first+=96") == 1 and "first+=512" not in t
print("SELF-CHECK OK")
