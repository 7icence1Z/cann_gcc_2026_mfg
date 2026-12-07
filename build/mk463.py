# -*- coding: utf-8 -*-
"""v463-probe-ruler —— 仪器：把每格的 `n`（点数）直接用时间量出来。

血统 = v431-pairnb 整目录复制。唯一变量 = 核函数体：
  取完 tiling 后跑一个**已知结构**的标量循环，次数 `iters = 64*n + 100000`，
  循环体是 LCG 依赖链 `acc = acc*1664525 + 1013904223`（防止被折成闭式），
  最后把 `acc` 与 `n` 写进 out[0]/out[1]（防止整段被 DCE 掉）后 return。

读数：`t_cell = 入口 + k*(64*n + 100000)`，`k` = 一次 LCG 迭代的周期数（3~6，未知但**所有格相同**）。
⇒ 8 个格子联立：**相邻格差分** ⇔ `64*k*(n_i - n_j)` ⇒ **`n` 的比值精确**；
  绝对值差一个全局因子 `k`（预期 3~6）⇒ `n` 的绝对标度有 ±40% 不确定，**但"量级/比值"是硬的**。
   参照上界：census 的 bit5 已证**所有格 n < 131072**，可用它把标度反钉一下。

为什么值得一炮：`n` 是本项目唯一**从未测到**的量（BIGN §1.2 明确说 P=m·n 反解不出来）。
而 c8 的 8.8 µs「真活」到底是 131071 点的不可压缩扫描还是 2048 点的开销，决定了 c2/c8 该走哪条路。
"""
import hashlib
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v431-pairnb")
DST = os.path.join(REPO, "ops", "radius", "v463-probe-ruler")

ENTRY_OLD = """    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);
    op.Process();"""

ENTRY_NEW = """    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    (void)x; (void)y; (void)ptr_x; (void)ptr_y;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    // ===== [v463 仪器] 唯一变量：n 计时尺 =====
    //   iters = 64*n + 100000；循环体是依赖 LCG（不可折成闭式）。
    //   `volatile` 不用于 UB，但 acc 最后写进 GM ⇒ 编译器无从删。
    const uint32_t nn = (uint32_t)tiling_data.n;
    const uint32_t iters = 64u * nn + 100000u;
    uint32_t acc = 2166136261u ^ nn;
    for (uint32_t t = 0; t < iters; ++t) {
        acc = acc * 1664525u + 1013904223u + t;
    }
    __gm__ int64_t *oe = (__gm__ int64_t *)out;
    oe[0] = (int64_t)acc;
    oe[1] = (int64_t)nn;
    return;"""


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
kp = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8", newline="").read()
assert s.count(ENTRY_OLD) == 1, s.count(ENTRY_OLD)
io.open(kp, "w", encoding="utf-8", newline="").write(s.replace(ENTRY_OLD, ENTRY_NEW))
print("v463-probe-ruler  kernel md5 =", md5(kp).upper(), os.path.getsize(kp), "B")
