# -*- coding: utf-8 -*-
"""v528-nodup：整块（valid == NB）时那三条 `Duplicate(VEC_FAR)` 是死写 —— 只在尾块才需要。

来源 ops/radius/v526-surowner（04:47 档）。唯一变量 = 块载入段的三条整块铺底加一个尾块门：

    Duplicate(c0, GRID_FAR, NB); Duplicate(c1, ...); [c2]
  ⇒ if (valid < NB) { 三条 }

为什么等价：这三条的存在理由是「`Gather` 只覆盖 [0, nvu)，[nvu, NB) 必须留 GRID_FAR」。
整块时 nvu == NB == valid（且 al == NB）⇒ `Gather` 覆盖整块、掩码也覆盖整块
⇒ 没有任何一条 lane 依赖铺底值 ⇒ 跳过它们，向量寄存器里那些 lane 的最终值仍由 `Gather` 写定。
尾块（valid < NB）走原路，逐字不变。**不动任何屏障、不碰 DMA、不碰写端。**

预估：3 条 × (NB/64) 个 lane-step ≈ 96 lane-step ≈ 150 cycle/整块；
c4 每查询约 2.2 个整块、单查询 ≈2045 cycle ⇒ −16% ⇒ c4 +0.10 均分；c3（K=64 稠密）同量级 ⇒ +0.3~0.6。
判据：c4 ≤ 1150 µs（−14%，±0.02% 极可读）⇒ 机制成立；c3 ≤ 71.5 µs（−6%，±2.4% 可读）；否则关线。
"""
import hashlib
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v526-surowner")
DST = os.path.join(REPO, "ops", "radius", "v528-nodup")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, "NOTES.md")
if os.path.exists(p):
    os.remove(p)

KP = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(KP, encoding="utf-8").read()
n0 = len(s)

A = """            Duplicate(c0, GRID_FAR, (uint32_t)NB);
            Duplicate(c1, GRID_FAR, (uint32_t)NB);
            if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }
            PipeBarrier<PIPE_V>();"""
B = """            // [v528 · 本包唯一变量] 铺底只在**尾块**需要：
            //   整块时 nvu == NB == valid、al == NB ⇒ `Gather` 覆盖整块、掩码也覆盖整块
            //   ⇒ 没有一条 lane 的最终值依赖这三条 `Duplicate` ⇒ 跳过它们是死写消除，不是语义放宽。
            //   尾块（valid < NB）逐字走原路。[valid, al) 那段的残留由 maskCount=nvu 截断（同基线）。
            if (valid < (int64_t)NB) {
                Duplicate(c0, GRID_FAR, (uint32_t)NB);
                Duplicate(c1, GRID_FAR, (uint32_t)NB);
                if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }
            }
            PipeBarrier<PIPE_V>();"""
assert s.count(A) == 1, s.count(A)
s = s.replace(A, B, 1)

io.open(KP, "w", encoding="utf-8", newline="").write(s)
print("kernel %d -> %d B" % (n0, len(s)))
print("md5", hashlib.md5(open(KP, "rb").read()).hexdigest().upper())
