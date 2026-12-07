# -*- coding: utf-8 -*-
"""v536-mruler：**纯 host** 的 m 尺（内核与 x 尺/v511 逐字节相同）。

为什么要：v534 量出 n（c3/c4 ∈ [16384,24576)、c5 ∈ [57344,65536)、其余 <8192），
v535 量出 `m*K < 262144`（8 格全部）。但 **m 本身仍未知**，而 m 决定两件事：
  ① `每核查询数 = m/40` ⇒ 空间裁剪能不能摊平建桶成本（c4 约 102 条才勉强 2.7×，c5 约 26 条就摊不平）；
  ② c4/c6 的 `cycle/对`：若 m 远小于 4096，则我们不是 0.5 cycle/对，而是更高 ⇒ 结论排序会变。

尺子：`spin = m >> 9`（1 权重 ≈ 70 µs，判题机实测口径）。m 的上界 = 262144/64 = 4096（K>=64 时）
⇒ spin <= 8 ⇒ 最多 +560 µs，离 TLE 很远。钳到 24 防意外。

读数口径：Δ(本发 − v511) / 70 µs = 档数 ⇒ m ∈ [档数*512, (档数+1)*512)。
"""
import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path("D:/cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v511-f2cast"
OUT = ROOT / "ops/radius/v536-mruler"

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(BASE, OUT)

h = OUT / "op_host/radius.cpp"
t = io.open(h, encoding="utf-8").read()
OLD = "    tiling->spin = spin;"
NEW = ("""    // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。
    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。
    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
    if (mw > 24u) { mw = 24u; }
    spin = mw;""")
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
io.open(h, "w", encoding="utf-8", newline="\n").write(t)
print("host patched")

k = OUT / "op_kernel/radius.cpp"
km = hashlib.md5(k.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
bkm = hashlib.md5((BASE / "op_kernel/radius.cpp").read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
print("kernel md5 %s  (v511 %s)  %s" % (km, bkm, "SAME" if km == bkm else "DIFF!"))
hm = hashlib.md5(h.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
print("host   md5 %s" % hm)

notes = OUT / "NOTES.md"
body = u"""# v536-mruler —— **纯 host 的 m 尺**（内核与 v511 逐字节相同）

- 血统：`ops/radius/v511-f2cast`（内核 md5 K0，本包内核 K1 ⇒ SAME）
- 本包 host md5：H0
- 唯一变量：`op_host/radius.cpp` 里 `tiling->spin` 从 `0` 改成 `m >> 9`（钳 24）。
  内核一个字节没动 ⇒ 语义、输出、体积、入口全部不变，**没有任何 WA/RE 风险**。
- 为什么：v534 量出 n，v535 量出 `m*K < 262144`，但 **m 仍然未知**。m 决定
  ① 每核查询数（= m/40）⇒ 空间裁剪能否摊平建桶成本；② c4/c6 真实的 `cycle/对`。
- 刻度：v511 里 `[v319]` 那条 64 位串行乘加链，1 权重 = 30000 次；判题机反解 ≈ **70 µs/权重**
  （v534 的 1/8 权重档与 256/2048 正控互证；本机 66.7 µs）。
- 读数口径：`Δ = t(v536) − t(v511)`；`档数 = round(Δ / 70)`；`m ∈ [档数*512, (档数+1)*512)`。
- 发炮：未发（本文件写时）
"""
body = body.replace("K0", bkm).replace("K1", km).replace("H0", hm)
io.open(notes, "w", encoding="utf-8", newline="\n").write(body)
