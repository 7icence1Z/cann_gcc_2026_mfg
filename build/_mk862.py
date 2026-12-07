# -*- coding: utf-8 -*-
"""v862-qtile-qt1：把 v861 的 tile 臂强制关掉（qt<2 ⇒ 串行回退），二分 RE 归属。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v861-qtile")
DST = pathlib.Path("ops/radius/v862-qtile-qt1")
if DST.exists():
    raise SystemExit("EXISTS - abort")
shutil.copytree(SRC, DST)

p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")
OLD = "    if (qt < 1 || alf > RadiusCellUB::tileLane) { return RadiusCellExactSerial<DD>(a,u,epoch,first,nq,used); }"
assert t.count(OLD) == 1, t.count(OLD)
NEW = ("    // ===== [v862 · 本包唯一变量] 把 tile 臂整体关掉（qt<2 即走串行回退），用于二分 v861 的 RE 归属 =====\n"
       "    //   其余代码与 v861 逐字节相同 ⇒ 若本包仍 RE，则 RE 在「新落盘助手 + ys 坐标缓存」这两段，不在 tile 臂。\n"
       "    if (qt < 2 || alf > RadiusCellUB::tileLane) { return RadiusCellExactSerial<DD>(a,u,epoch,first,nq,used); }")
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
