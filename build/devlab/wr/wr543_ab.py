# -*- coding: utf-8 -*-
"""_pkg543 -> _pkg543A: add the A/B arm (diag bit10 = 1024 => turn the v543 seg vector path OFF).

判题包 `ops/radius/v543-segvec` 里 `RadiusScanQuery` 的 `vecSeg` 形参默认 `true`，全文件**不出现** `a.diag`
（判题包里没有这个字段）；只有这个 devlab 孪生在**调用点**把它接上 diag bit10 ⇒ 同一个二进制里
`diag=0` 走向量支、`diag=1024` 退回标量三区，背靠背配对计时 + 逐字节对拍。

为什么用 bit10 = 1024：`wr511_mk.py` 只实现 bit0(1)/bit1(2)；bit2(4) 已被 v541 的 segub 臂占用；
bit3..bit6 是带宽臂（4/1/16/8）；bit7/bit8 是自旋臂（8/16）；bit9(512) 实测 442 µs（毒）；
本脚本独占 bit10 ⇒ 与任何既有臂都不撞。
"""
import hashlib
import io
import os
import shutil

SRC = "build/devlab/wr/_pkg543"
DST = "build/devlab/wr/_pkg543A"
OLD = "                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);\n"
NEW = ("                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead,\n"
       "                                  ((a.diag & 1024u) == 0u));   // [AB] diag bit10 = seg 向量支\n")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST + "/op_kernel/radius.cpp"
t = io.open(p, encoding="utf-8", newline="").read()
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("KERNEL_MD5_A=" + hashlib.md5(t.encode("utf-8")).hexdigest())
print("lines =", t.count("\n"))
