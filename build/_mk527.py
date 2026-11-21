# -*- coding: utf-8 -*-
"""v527-allhit：整块「每条 lane 都命中」时，压实是**恒等映射** ⇒ 跳过取值循环里的 nvu 次 UB 读 + 除法。

来源 ops/radius/v526-surowner（未发，见该包 NOTES）。本包唯一变量 = `RadiusGridScan` 逐查询段
在 `GatherMask` 之后加一条**饱和快判**：

    if ((!a.ignSame) && (nh >= (int64_t)al)) { 直接 g = nbase + r 走 0..al-1 } else { 原循环 }

三条理由说明它**非负**：
  ① 判据来自 `selv`（GatherMask 的出参 = 命中数），**与掩码位序无关**：若整块 al 条 lane 全命中，
     则第 r 个命中必然是第 r 条 lane ⇒ `sel[r] == r*(DD*4)` ⇒ 恒等映射，不需要读 `sel`。
     （掩码位序在本仓从未测出来，所以任何"读掩码字节判全 1"的写法都有位序风险 —— 这条没有。）
  ② `a.ignSame` 为真时命中序会因自剔除而错位 ⇒ 直接不进快路（fail-closed）。
  ③ 不进快路时**只多读一次 `nh`**（本来就要读）⇒ 边际成本 0；`GatherMask` 保持原样（不敢为省它而多插一次排空）。

省什么：原循环每条命中一次 `sel.GetValue(r)`（UB 标量读 4~6 cycle）+ 编译期常量除法（1~3 cycle）
⇒ 每查询 ≈ 5×min(nh,kk) cycle。`K>=64` 且稠密的格子（c3）若真饱和 ⇒ 每查询省 ~320 cycle。
判据：c3 ≤ 70.0 µs（−8%，噪声 ±2.4% 可读）或 c4 ≤ 1290 µs（±0.02% 极可读）⇒ 机制成立；
两格都 ±0.5% 内 ⇒ 说明这几格根本没饱和（那 `nh==al` 这条事实本身也是有价值的形状信息）。
"""
import hashlib
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v526-surowner")
DST = os.path.join(REPO, "ops", "radius", "v527-allhit")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, "NOTES.md")
if os.path.exists(p):
    os.remove(p)

KP = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(KP, encoding="utf-8").read()
n0 = len(s)

A = """                for (int64_t r = 0; r < nh && cntq < kk; ++r) {"""
B = """                // [v527 · 本包唯一变量] 饱和快判：整块 al 条 lane 全命中 ⇒ 压实是恒等映射。
                //   判据只用 `selv`（命中数）与 `al`，**不碰掩码字节** ⇒ 与从未测过的掩码位序无关。
                //   `ignSame` 为真时命中序会错位 ⇒ 不进快路；尾块 al > valid 时远端 lane 是 GRID_FAR ⇒ nh < al ⇒ 也不进。
                if ((!a.ignSame) && (nh >= (int64_t)al)) {
                    const int64_t iq = qbase + q;
                    for (int64_t r = 0; r < (int64_t)al && cntq < kk; ++r) {
                        const int64_t g = nbase + r;
                        if (sure) {
                            RadiusPut2Own(sk, a, iq * kk + cntq, iq, g);
                        } else {
                            RadiusPut2(sk, a, iq * kk + cntq, iq, g, a0, b0, a1, b1);
                        }
                        ++cntq;
                    }
                } else
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {"""
assert s.count(A) == 1, s.count(A)
s = s.replace(A, B, 1)

io.open(KP, "w", encoding="utf-8", newline="").write(s)
print("kernel %d -> %d B" % (n0, len(s)))
print("md5", hashlib.md5(open(KP, "rb").read()).hexdigest().upper())
