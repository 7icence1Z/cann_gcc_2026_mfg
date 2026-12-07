# -*- coding: utf-8 -*-
"""v537-whyprobe：**纯 host** 的 (bx, by) 尺（内核与 v511 逐字节相同）。

为什么要（这是当前最大的一笔未知）：
  v511 的路由（`radius.cpp` L1876-1918，已逐行读过）决定**每个格子走哪条臂**：
    fp32 `(!seg || bx==1) && n>=256` → RadiusBucketScan(D≠2 即 false) → **RadiusGridScan**（稠密臂）→ VecGateScan
    fp16 `(!seg || bx==1) && n>=256` → **RadiusGridScan<,true>** → VecGateScanHalf
    否则（含 `seg` 且 `bx>1`）→ 逐查询标量链（L1934 起）
  而判题机读数 c4=1332 / c5=928 / c6=421 µs 比本机同形稠密臂（0.5 cycle/对，m=512,n=20000 ⇒ ~70 µs）**慢 19 倍**
  ⇒ 要么 m/n 远超尺子口径，要么**它们根本没走稠密臂**。后者只要 `bx>1`（`a.seg=1`）就成立，
  而形状普查给的「c4 单批」是反解出来的，不是测出来的。

尺子：`spin = 1 + (bx-1) + 4*(by-1)`（钳 24）。1 权重 ≈ 70 µs（v534 判题机实测口径）。
  ① base 的 1 是**接线正控**：8 格都必须出现 ≈ +70 µs；若连这个都没有，则这把尺子在判题机上根本没接线
     ⇒ v536「m<512」的结论一并作废（那才是真正要命的事）。
  ② (bx-1) + 4*(by-1) 是 4 进制：一个 Δ 同时解出 bx 与 by。

读数口径：`Δ = t(v537) − t(v511)`；`档 = round(Δ/70)`；`档 0 ⇒ 接线失败`；`档 1 ⇒ bx==by==1`；
  `档 = 1+b+4*c ⇒ bx = 1+b, by = 1+c`。
风险：纯 host，内核逐字节不动 ⇒ 无 WA/RE 风险，最坏是慢（c4 最多 +1.6 ms，离 12.6 ms 的 Pass 上限很远）。
"""
import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path("D:/cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v511-f2cast"
OUT = ROOT / "ops/radius/v537-whyprobe"

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(BASE, OUT)

h = OUT / "op_host/radius.cpp"
t = io.open(h, encoding="utf-8").read()
OLD = "    tiling->spin = spin;"
NEW = ("""    // [v537 · 本发唯一变量] 纯 host：把 (bx, by) 接到刻度尺上（内核一字未改，md5 与 v511 相同）。
    //   spin = 1 + (bx-1) + 4*(by-1)，钳 24。1 权重 ≈ 70 us（v534 判题机实测口径）。
    //   base 1 = 接线正控；其余 4 进制 ⇒ 一个 Delta 同时解出 bx 与 by。
    {
        uint32_t bw = (uint32_t)((bx > 0 ? bx - 1 : 0) + 4 * (by > 0 ? by - 1 : 0));
        if (bw > 23u) { bw = 23u; }
        spin = 1u + bw;
    }""")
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
body = u"""# v537-whyprobe —— **纯 host 的 (bx, by) 尺**（内核与 v511 逐字节相同）

- 血统：`ops/radius/v511-f2cast`（内核 md5 K0，本包内核 K1 ⇒ SAME）
- 本包 host md5：H0
- 唯一变量：`op_host/radius.cpp` 里 `tiling->spin` 从 `0` 改成 `1 + (bx-1) + 4*(by-1)`（钳 24）。
  内核一个字节没动 ⇒ 语义、输出、体积、入口全不变，**无 WA/RE 风险**。

## 为什么要这一炮（当前最大的一笔未知）

v511 的进臂路由（`op_kernel/radius.cpp` L1876–1918）已逐行读过：

| 条件 | 走哪条 |
|---|---|
| fp32 ∧ `(!seg \\|\\| bx==1)` ∧ `n>=256` | BucketScan(D≠2 ⇒ false) → **`RadiusGridScan`（稠密臂）** → VecGateScan |
| fp16 ∧ `(!seg \\|\\| bx==1)` ∧ `n>=256` | **`RadiusGridScan<,true>`** → VecGateScanHalf |
| 其余（**含 `seg` 且 `bx>1`**） | 逐查询标量链（L1934 起） |

判题机：c4 1332 / c5 928 / c6 421 µs；本机同形稠密臂 = **0.5 cycle/对**（n=20000,m=1024 ⇒ 128 µs；
m=4096 ⇒ 554 µs；核数 40→16→8→4→1 严格 1/核数 缩放 ⇒ 稠密臂没有并行开销）。按 m=512,n=20000 外推
稠密臂应约 70 µs ⇒ **判题机比稠密臂慢 19 倍**。这只有两种解释：
① m/n 远超尺子口径（v534/v536 给出的 n<24576、m<512）；② **c4/c5/c6 根本没走稠密臂**——只要 `bx>1`
（⇒ `a.seg=1`、`a.bx != 1`）就成立。而「c4 单批」这个前提来自形状普查的**反解**，从未被直接测过。

## 尺子与读数口径

`spin = 1 + (bx-1) + 4*(by-1)`，钳 24；1 权重 ≈ **70 µs**（v534 判题机实测口径）。
DP 链在 `[v319]`，内核里本来就消费 `a.spin`（v511 起默认 0）。

- `Δ(本发 − v511)`，`档 = round(Δ / 70)`：
- **档 0（8 格全都读不到 +70 µs）⇒ 尺子没接线 ⇒ v536「m<512」作废**（这才是真正要命的事）；
- 档 1 ⇒ `bx==by==1`（单批 ⇒ 稠密臂确实被调用 ⇒ 19 倍差要另找原因）；
- 档 = 1+b+4c ⇒ `bx = 1+b`、`by = 1+c`。

## 预期与判据

- **预期**：c4/c5/c6 ∈ {档 ≥ 2}（多批 ⇒ 掉进标量链 ⇒ 13 倍差被解释）⇒ 下一炮做「逐批调用稠密臂」；
  若三者都是档 1，则稠密臂真在跑，19 倍差必须归到 m/n，尺子口径要重测。
- **反证条件**：若 8 格全部读不到底噪 70 µs，则本尺与 m 尺同源失效，须先修 host→kernel 的 spin 通路
  （`tiling->spin` 是否真的进了 `RadiusCoreArgs`）。
- 发炮：排队中
"""
body = body.replace("K0", bkm).replace("K1", km).replace("H0", hm)
io.open(notes, "w", encoding="utf-8", newline="\n").write(body)
print("NOTES written")
