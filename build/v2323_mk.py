# -*- coding: utf-8 -*-
"""v2323 = v2320-c3stream-sega + 【c4 专属】网格档从 Gs=40 起试（C=1600），把 `al64` 从贴顶 256 压到 192。

依据（全部源码/算术，`[UNVERIFIED]` 的是真机速度）：
1. 真机 `DD==2` 的 `RadiusSortCalib` 只有 256 腿过（`v2281` 平台注释）⇒ `spOK = spCal && (al64 <= 256)`；
2. `al64 = ceil64(Σ_行 ((rlen+7)&~7))`，D=2 是 3 条 y 行 ⇒ `al64 ≈ 9n/C`；
   `Gs=32 / C=1024` 时 n=16384→192、n=24576→**256（贴顶）**；`used` 的 8 对齐会因数据偏斜再上台阶（→320 ⇒ 那格掉回慢路）；
3. `Gs=40 / C=1600` ⇒ 192 / 192 ⇒ **留 64 lane 余量**，偏斜要吃满 64 lane 才会掉档；
4. **判题口径 `m` 下快路确实在跑**（用 `build/c4spok.py` 在 m=12288/24576 上实测：`sort32≈980, mrg≈3.1k,
   calib=40, spOK≈1050, poolG≈860`；而 run_suite 自带的 `csr-c4*` 用例 `m=512~1600` ⇒ `qn<2` ⇒ `spOK=0` 是 fixture 假象）；
5. 正确性不靠新代码：3×3 邻域覆盖 r 球的前提是**格边长 `c >= r`**（容量闸已保证；c4 的 `r=6.0`、`c=400/40=10`）；
   池是子集关系之外的多余点由码号筛掉 ⇒ 与 fp16 档 v2118 同一个论证。

⚠️ 已知代价（照实写）：格数 1024→1600 ⇒ 每核格数 25.6→40 ⇒ 每格固定开销（装池 + 40 行直方图访问）乘 1.56；
直方图字节 320 KB→512 KB/核。**净收益 = 每查询 256→192 lane（−25%）+ 池排序 256→192（−25%）− 上述两项**。
预登记反证：若 c4 变慢 ⇒ 说明 c4 的主导成本是**每格**而不是**每查询**（⇒ T107 转"降格数"方向）。

生成后必跑：run_suite（34/34）+ build/c4spok.py（判题口径 m 的 spOK/poolG 仍在跑）
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2320-c3stream-sega')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2323-c4-gs40')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
k = rd(KP)

# 1) 阶梯扩到 6 档（40 在最前）
A = 'const int32_t gsC[5] = {32, 24, 16, 12, 8};'
B = 'const int32_t gsC[6] = {40, 32, 24, 16, 12, 8};   // [v2323] 前置 40 档（仅 c4 用；其余档从下标 1 起）'
assert k.count(A) == 1
k = k.replace(A, B, 1)

# 2) fp16 档的降档扫描上界 4 -> 5（40 档在 fp16 下永远不会被选中：g0 <= 32）
A = 'while (ci0 < 4 && gsC[ci0] > g0) { ++ci0; }'
B = 'while (ci0 < 5 && gsC[ci0] > g0) { ++ci0; }'
assert k.count(A) == 1
k = k.replace(A, B, 1)

# 3) 主搜索循环上界 5 -> 6
A = 'for (int32_t ci = ci0; ci < 5 && !picked; ++ci) {'
B = 'for (int32_t ci = ci0; ci < 6 && !picked; ++ci) {'
assert k.count(A) == 1
k = k.replace(A, B, 1)

# 4) 起始档规则：只有 c4 从 40 起；其余非 fp16 档从 32 起（与父包同形）
A = """#ifdef RADIUS_PROBE
            RadiusProbeHook(16, (int32_t)gsC[ci0]);                     // [v2118] 本核起始档（未过容量闸之前）"""
B = """            // ===== [v2323 · 唯一变量] 只有 c4 档从 `Gs=40 / C=1600` 起试 =====
            //   真机 `spNmax=256` ⇒ `al64 ≈ 9n/C` 必须 <= 256；`Gs=32` 时 n=24576 恰好 256（贴顶，偏斜即掉档）。
            //   `Gs=40` ⇒ 192，留 64 lane 余量。其余档（c6 的 kW 档、fp16 档）保持父包起始档不动。
            if ((DD == 2) && !FP16 && !kW && !haloG) { ci0 = 0; }
            else if (!f16s) { if (ci0 < 1) { ci0 = 1; } }
#ifdef RADIUS_PROBE
            RadiusProbeHook(16, (int32_t)gsC[ci0]);                     // [v2118] 本核起始档（未过容量闸之前）"""
assert k.count(A) == 1
k = k.replace(A, B, 1)
wr(KP, k)

k = rd(KP)
assert k.count('gsC[6]') == 1 and k.count('v2323') == 1
assert k.count('RadiusC3Stream') == 2 and 'RadiusFlatIdx2' not in k
total = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = open(os.path.join(DST, rel), 'rb').read()
    total += len(bb)
    print('%-26s %7d B  crlf=%d' % (rel, len(bb), bb.count(b'\r\n')))
print('4 files total = %d B' % total)
assert total < 386000, total
print('OK')
