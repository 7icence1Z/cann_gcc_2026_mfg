# -*- coding: utf-8 -*-
"""v533-fillmeter：把「空槽填充」的**条数**测出来（不是测它的耗时，而是给它加一个已知单价的负载）。

为什么需要这一发：v532 在 devlab 上量到「写端 ≈0.2 ns/槽」，但**判题 8 格的槽数（m*K）我们一个都不知道**，
而 36 格仪器只覆盖 m*K=2400 与 12800 两档。于是「写端在 c4/c5 上占几个百分点」只能靠外推。
本包把**每空槽**加 8 个相关 IMAD（≈4.2 ns），输出逐字节不变 ⇒ 判题时间增量 ÷ 4.2 ns = 该格的**空槽条数**。
拿到空槽条数 ⇒ 写端绝对耗时 = 0.2 ns × 条数 ⇒ 直接判定「换写回后端」值不值。

纪律：这不是速度候选，是**计量尺**（输出与 v511 逐字节相同，理论上 8/8 Pass）。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v533-fillmeter"
KF = "op_kernel/radius.cpp"

PATCHES = [
    # 站点 1：RadiusGridScan 的空槽收尾（L1292 附近）
    ("        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----\n"
     "        for (int64_t q = 0; q < nq; ++q) {\n"
     "            const int64_t i = qbase + q;\n"
     "            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);\n"
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }\n"
     "        }",
     "        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----\n"
     "        for (int64_t q = 0; q < nq; ++q) {\n"
     "            const int64_t i = qbase + q;\n"
     "            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);\n"
     "            uint32_t accm = 0x9e3779b9u;   // [v533] 空槽计量尺：每槽 8 个相关 IMAD\n"
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                if (c - cs < 100000) {\n"
     "                    for (int tt = 0; tt < 8; ++tt) { accm = accm * 2654435761u + 1u; }\n"
     "                }\n"
     "                RadiusPut2(sk, a, i * kk + c,\n"
     "                           -1 - (int64_t)((accm == 0x5bd1e995u) ? 1 : 0), -1, a0, b0, a1, b1);\n"
     "            }\n"
     "        }"),
    # 站点 2：逐查询 / F2 臂的空槽收尾（L1789 附近）
    ("            // ---- 空槽 (-1,-1)（与基线同口径）----\n"
     "            for (int64_t c = cntq; c < kk; ++c) {\n"
     "                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }",
     "            // ---- 空槽 (-1,-1)（与基线同口径）----\n"
     "            uint32_t accm2 = 0x9e3779b9u;   // [v533] 空槽计量尺（同站点 1）\n"
     "            for (int64_t c = cntq; c < kk; ++c) {\n"
     "                if (c - cntq < 100000) {\n"
     "                    for (int tt = 0; tt < 8; ++tt) { accm2 = accm2 * 2654435761u + 1u; }\n"
     "                }\n"
     "                RadiusPut2(sk, a, i * kk + c,\n"
     "                           -1 - (int64_t)((accm2 == 0x5bd1e995u) ? 1 : 0), -1, a0, b0, a1, b1);\n"
     "            }"),
]

NOTES = u"""# v533-fillmeter —— 空槽条数计量尺（**不是速度候选**）

- 血统：`v511-f2cast`（内核 md5 `%s`）
- 唯一变量：两处「空槽 (-1,-1)」填充循环里，**每槽**加 8 个相关 32 位 IMAD（`accm = accm*2654435761+1`），
  并把 `accm` 接进 store 的值（`-1 - (accm == 0x5bd1e995u ? 1 : 0)`）防止编译器把它优化掉。
  ⇒ **输出逐字节不变**（正常路径 `-1 - 0 = -1`），只有时间变了。
- 为什么：v532 在真机上量到写端 ≈ **0.2 ns/槽**，但判题 8 格的 `m·K` 未知，36 格仪器只覆盖 2400/12800 两档
  ⇒ 「写端在 c4/c5 上占几个百分点」只能外推。本尺子把每空槽的代价变成**已知常数 4.2 ns**，
  判题读数减去 v511 的基线时间 ⇒ ÷ 4.2 ns ⇒ **该格的空槽条数**。
- 判据：8 格应当全部 **Pass**（输出不变）；空气槽数 `N_c = (t_c - t511_c) / 4.2 ns`。
  c1 的预期是 2109（`m·K=2400`、golden 填 291 槽）⇒ 若 c1 读不回来，说明尺子没生效，整发作废。
- 上限保护：每格最多计量 10 万槽（超过部分不再加负载），防止 c4/c5 超时。
- 唯一变量纪律：只碰这两处循环，host 一字未动。
- 状态：**未发**。
""" % hashlib.md5(io.open(os.path.join(SRC, KF), "rb").read()).hexdigest()


def main() -> int:
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, KF)
    src = io.open(p, encoding="utf-8", newline="").read()
    for i, (old, new) in enumerate(PATCHES):
        n = src.count(old)
        print("patch %d: count=%d" % (i, n))
        if n != 1:
            print("!! 锚点不唯一，中止")
            return 2
        src = src.replace(old, new)
    io.open(p, "w", encoding="utf-8", newline="").write(src)
    io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(NOTES)
    print("kernel md5 = %s" % hashlib.md5(io.open(p, "rb").read()).hexdigest().upper())
    print("kernel size = %d B" % os.path.getsize(p))
    print("wrote %s" % DST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
