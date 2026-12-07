# -*- coding: utf-8 -*-
"""Build v1617-eeoracle：把早退门从「全部收满才停」改成「任一条收满就停」。
这是一个【判决器】：输出只可能少命中，不可能多。
  · 8/8 Pass  -> 判题上没有任何查询收满过 K  -> h < k 被证实
  · 任一格 WA -> 那一格有查询收满过 K        -> h >= k，早退是活的
唯一变量：两处 break 条件。内核其它部分、host、tiling_key 逐字节不动。"""
import hashlib
import shutil
import sys
from pathlib import Path

R = Path(r"D:\cann_gcc_2026_mfg")
SRC = R / "ops" / "radius" / "v940-c2vec"
DST = R / "ops" / "radius" / "v1617-eeoracle"

if DST.exists():
    sys.exit("包已存在，拒绝覆盖：" + str(DST))
shutil.copytree(SRC, DST)

K = DST / "op_kernel" / "radius.cpp"
t = K.read_text(encoding="utf-8")

EDITS = [
    # (tag, old, new)
    (
        "cells-arm L1678",
        "if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }",
        "// [v1617 ORACLE] 任一条收满即停（原：全部收满才停）——故意不安全，用于判决 h 与 k\n"
        "            if (RadiusCellExact<DD>(a,u,epoch,first,nq,used) < nq) { break; }",
    ),
    (
        "grid-arm L424",
        "if (nfull >= nq) { break; }",
        "// [v1617 ORACLE] 任一条收满即停（原：nfull >= nq）——故意不安全\n"
        "            if (nfull >= 1) { break; }",
    ),
]

for tag, old, new in EDITS:
    n = t.count(old)
    assert n == 1, "%s：锚点出现 %d 次，拒绝改动" % (tag, n)
    t = t.replace(old, new)
    print("[OK] %-18s 已替换（锚点唯一）" % tag)

K.write_text(t, encoding="utf-8", newline="\n")

print("\n===== 产物核对 =====")
for tag, p in (
    ("op_kernel/radius.cpp", K),
    ("op_host/radius.cpp", DST / "op_host" / "radius.cpp"),
    ("op_kernel/radius_tiling.h", DST / "op_kernel" / "radius_tiling.h"),
    ("op_kernel/tiling_key_radius.h", DST / "op_kernel" / "tiling_key_radius.h"),
):
    b = p.read_bytes()
    print("%-30s %7d B  CRLF=%d  md5 %s" % (tag, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest().upper()))

nb = K.read_bytes()
assert nb.count(b"\r\n") == 0, "CRLF 不干净"
assert b"ASCENDC_TPL_KERNEL_TYPE_SEL" not in (DST / "op_kernel" / "tiling_key_radius.h").read_bytes(), \
    "tiling_key 被污染（本包不该动它）"
print("\nSELF-CHECK OK （tiling_key 未被改动，CRLF=0）")
