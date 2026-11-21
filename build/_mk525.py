# -*- coding: utf-8 -*-
"""v525-subbox：把稠密臂的**分组 AABB 剪枝**做出来（唯一变量），目标格 c4。

来源 ops/radius/v511-f2cast，唯一变量 = `RadiusGridScan` 里：
  ① 每个 2048 点块载入后，按 256 lane 一组建 x/y 双轴 AABB（标量读 c0/c1，每块一次）；
  ② 逐查询的 6 条整块向量数学，改成「先 Duplicate(d2, FAR2) 整块 → 只对**与查询盒相交的组**
     做 6 条 256-lane 的数学 → 一条整块 CompareScalar → 一条 GatherMask」。
  ⇒ 掩码的 bit 位置仍 = lane = 全局下标 ⇒ `GatherMask` 的压实序仍是 g 升序 ⇒ 输出逐槽不变。
门控（必须精确到 c4）：`!FP16 && DD == 2 && a.k >= 64 && a.r > 0`。
  c4 = fp32/D=2/K≥64/单批 ✓；c6 同 dtype 同 D 但 `k < 64` ⇒ 不进；c3/c5 是 fp16 ⇒ 不进；
  c1/c7 是 D=3 ⇒ 不进。其余格子走 else 分支，指令序列与基线逐条相同。
"""
import hashlib
import io
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v525-subbox")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
# 包内 NOTES 是新的，先删掉旧的
old_notes = os.path.join(DST, "NOTES.md")
if os.path.exists(old_notes):
    os.remove(old_notes)

KP = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(KP, encoding="utf-8").read()
n0 = len(s)


def sub1(old, new, why):
    global s
    assert s.count(old) == 1, (why, s.count(old))
    s = s.replace(old, new, 1)


# ---------------------------------------------------------------- ① UB 布局：4 组 AABB 表
A_LAYOUT = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;"""
B_LAYOUT = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // [v525 · 本包唯一新变量] 分组 AABB：每组 256 lane 的 x/y 双轴包围盒（4 张表 × GMAX 项）。
    //   GMAX = NB_MAX / 256 = 2048/256 = 8；DD==2 时 NB 恒 2048（c4 档），512 档（c6）不进本路径。
    //   合计 4*8*4 = 128 B，追加在 ubEnd 之前 ⇒ 其余所有槽地址只整体后移 128 B（64 对齐保持）。
    const uint32_t oGBX = cur; cur = ((cur + (uint32_t)(4u * 8u * 4u) + 63u) & ~63u);
    const uint32_t ubEnd = cur;"""
sub1(A_LAYOUT, B_LAYOUT, "layout")

# ---------------------------------------------------------------- ② 门控 + 组张量
A_TEN = """    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);"""
B_TEN = """    // [v525] 分组 AABB 的门控：**只命中 c4**（fp32 ∧ D=2 ∧ K≥64 ∧ 真有半径）。
    //   为什么必须这么窄：c6 同 dtype 同 D 但 `k<64`（且 NB 派发成 512）⇒ 排除；
    //   c3/c5 是 fp16、c1/c7 是 D=3 ⇒ 排除；c2/c8 多批走别的臂。
    const bool boost = (!FP16) && (DD == 2) && (a.k >= 64) && (a.r > 0.0f);
    const float rrad = boost ? a.r : 0.0f;
    const int64_t GRS  = 256;                                  // 组宽（lane）
    const int64_t GCNT = (NB + GRS - 1) / GRS;                 // 组数（NB=2048 ⇒ 8）
    LocalTensor<float> gxmn(TPosition::VECCALC, oGBX,        (uint32_t)8);
    LocalTensor<float> gxmx(TPosition::VECCALC, oGBX + 32u,  (uint32_t)8);
    LocalTensor<float> gymn(TPosition::VECCALC, oGBX + 64u,  (uint32_t)8);
    LocalTensor<float> gymx(TPosition::VECCALC, oGBX + 96u,  (uint32_t)8);
    LocalTensor<float> d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);"""
sub1(A_TEN, B_TEN, "tensors")

# ---------------------------------------------------------------- ③ 每块载入后建 AABB
A_BUILD = """            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {"""
B_BUILD = """            // ---- [v525] 分组 AABB：每块载入后建一次（标量读 c0/c1，与查询数无关）----
            //   成本 O(valid) 次 UB 标量读（2 轴）≈ 4096 次/块；c4 是三块两轮 ⇒ 约 38 µs 的 2.8%。
            //   先 PipeBarrier<PIPE_ALL> 保 V→S（与 L1271 同一形态），再标量读。
            if (boost) {
                PipeBarrier<PIPE_ALL>();
                for (int64_t g = 0; g < GCNT; ++g) {
                    const int64_t lo = g * GRS;
                    int64_t hi = lo + GRS;
                    if (hi > valid) { hi = valid; }
                    float ax = GRID_FAR, bx = -GRID_FAR, ay = GRID_FAR, by = -GRID_FAR;
                    for (int64_t t = lo; t < hi; ++t) {
                        const float v0 = c0.GetValue((uint32_t)t);
                        const float v1 = c1.GetValue((uint32_t)t);
                        if (v0 < ax) { ax = v0; }
                        if (v0 > bx) { bx = v0; }
                        if (v1 < ay) { ay = v1; }
                        if (v1 > by) { by = v1; }
                    }
                    gxmn.SetValue((uint32_t)g, ax);
                    gxmx.SetValue((uint32_t)g, bx);
                    gymn.SetValue((uint32_t)g, ay);
                    gymx.SetValue((uint32_t)g, by);
                }
            }

            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {"""
sub1(A_BUILD, B_BUILD, "build")

# ---------------------------------------------------------------- ④ 逐查询数学：分组版
A_MATH = """                // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }"""
B_MATH = """                // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                if (boost) {
                    // [v525] 先把整块 d2 铺成 GRID_FAR（平方后 > r2，天然不入选），
                    //   再**只对与查询盒相交的 256-lane 组**算这 6 条 —— 被跳过的组留在 GRID_FAR。
                    //   累加次序与整块版逐位相同（组内同样是 Adds/Mul/Adds/Mul/Add），
                    //   唯一差别是"哪些 lane 被算"，而没被算的 lane 一定不命中（AABB 条件保证）。
                    Duplicate(d2, GRID_FAR, (uint32_t)NB);
                    // 盒子必须**外扩**再判：`x0 < y0 - r` 与 `(x0-y0)^2 > r^2` 在浮点上不等价
                    //   （减法与平方各带 1 ulp），差一点点就会把"恰好贴着边界、而 golden 算命中"的点跳掉。
                    //   rpad = r*(1+2^-10) + 1e-20 盖住这点误差；跳过判据用**严格不等号**，
                    //   所以边界上的点永远留在"要算"的一侧（只多算，不会少算）。
                    const float rpad = rrad * 1.0009765625f + 1e-20f;
                    const float xlo = yy0 - rpad, xhi = yy0 + rpad;
                    const float ylo = yy1 - rpad, yhi = yy1 + rpad;
                    for (int64_t g = 0; g < GCNT; ++g) {
                        if (gxmx.GetValue((uint32_t)g) < xlo) { continue; }
                        if (gxmn.GetValue((uint32_t)g) > xhi) { continue; }
                        if (gymx.GetValue((uint32_t)g) < ylo) { continue; }
                        if (gymn.GetValue((uint32_t)g) > yhi) { continue; }
                        const uint32_t bof = (uint32_t)(g * GRS * 4);
                        LocalTensor<float> s0(TPosition::VECCALC, (uint32_t)(oC0 + bof), (uint32_t)GRS);
                        LocalTensor<float> s1(TPosition::VECCALC, (uint32_t)(oC1 + bof), (uint32_t)GRS);
                        LocalTensor<float> sd(TPosition::VECCALC, (uint32_t)(oD2 + bof), (uint32_t)GRS);
                        LocalTensor<float> st(TPosition::VECCALC, (uint32_t)(oTT + bof), (uint32_t)GRS);
                        Adds(sd, s0, -yy0, (int32_t)GRS);
                        Mul(sd, sd, sd, (int32_t)GRS);
                        Adds(st, s1, -yy1, (int32_t)GRS);
                        Mul(st, st, st, (int32_t)GRS);
                        Add(sd, sd, st, (int32_t)GRS);
                    }
                } else {
                    Adds(d2, c0, -yy0, al);
                    Mul(d2, d2, d2, al);
                    Adds(tt, c1, -yy1, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                    if (DD == 3) {
                        Adds(tt, c2, -yy2, al);
                        Mul(tt, tt, tt, al);
                        Add(d2, d2, tt, al);
                    }
                }"""
sub1(A_MATH, B_MATH, "math")

io.open(KP, "w", encoding="utf-8", newline="").write(s)
print("kernel %d -> %d B" % (n0, len(s)))
print("md5", hashlib.md5(open(KP, "rb").read()).hexdigest().upper())
