# -*- coding: utf-8 -*-
"""v2311-flat-narrow：消灭 `RadiusFlatIdx2` 的三类回退（resTrunc / poolTrunc / m 上界）。

父 = `ops/radius/v2307-c4c6-combo/`（T102，c4 417.491 µs）。

## 改动（唯一机制：**截断时把核窗切细重跑**，不截断时行为与父包逐字节等价）
1. **切片重试**：把「res 建表 + 查询收集 + 40 子格循环」整段包进
   `for (pass = 0; pass < 2; ++pass)`：
   - `pass 0`：`nSX = nSY = 1` ⇒ 片=整格 ⇒ **与父包同一路径、同一成本**；
   - 只要本核出现 `trunc`（resTrunc 或 poolTrunc）⇒ `over = false` 后用
     `nSX = nSY = 2`（4 片，片界对齐子格边界）**整核重跑一次**。
   片内子格数按 `8/nSX × 5/nSY` 取（总子格数恒 40）⇒ 每片 `nRes` ≈ 1/4、每池 ≈ 1/4。
   逐片写回是**幂等**的：每条查询只属于一个片，且每片都把该查询的整行（含 `-1` 补位）写完。
2. **`m > 65536` 门放开**（`m <= 65536` 只是保守估计，判题 c4 的 `m` 无实测上界）。
   `k <= 64` 门保留（`rowI=1024 = 2*nb*kk8` 是结构上限）。

用法：python -B build/v2311_mk.py
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2307-c4c6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2311-flat-narrow')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ('NOTES.md',):
    p = os.path.join(DST, junk)
    if os.path.isfile(p):
        os.remove(p)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
N0 = len(s)


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new)


# ---------------- 1) 放开 m 上界 ----------------
rep('if (n < 4096 || n > 65536 || m < 512 || m > 65536) { return false; }',
    'if (n < 4096 || n > 65536 || m < 512) { return false; }   // [v2311] m 上界放开')

# ---------------- 2) 切片重试：包住 res 建表 + 查询收集 + 子格循环 ----------------
ANCH_HEAD = ('    int32_t nRes = 0;\n'
             '    bool resTrunc = false;   // [v2293] 超 RCAP 只截前缀\n')
HEAD = (
    '    // [v2311] 截断即切细重跑：pass0 = 整格（与父包同一路径），pass1 = 2x2 片\n'
    '    for (int32_t pass = 0; pass < 3; ++pass) {\n'
    '    const int32_t nSX = 1 << pass, nSY = 1 << pass;   // 1 -> 2 -> 4 片\n'
    '    bool anyTr = false;\n'
    '    for (int32_t syi = 0; syi < nSY; ++syi) {\n'
    '    const int32_t scyBeg = (5 * syi) / nSY, scyEnd = (5 * (syi + 1)) / nSY;\n'
    '    for (int32_t sxi = 0; sxi < nSX; ++sxi) {\n'
    '    const int32_t scxBeg = (8 * sxi) / nSX, scxEnd = (8 * (sxi + 1)) / nSX;\n'
    '    const bool xLoO = (col == 0) && (scxBeg == 0), xHiO = (col == 7) && (scxEnd == 8);\n'
    '    const bool yLoO = (rw == 0) && (scyBeg == 0), yHiO = (rw == 4) && (scyEnd == 5);\n'
    '    const float qx0s = xLoO ? -3.0e38f : (X0 + sw * (float)scxBeg);\n'
    '    const float qx1s = xHiO ? 3.0e38f : (X0 + sw * (float)scxEnd);\n'
    '    const float qy0s = yLoO ? -3.0e38f : (Y0 + sh * (float)scyBeg);\n'
    '    const float qy1s = yHiO ? 3.0e38f : (Y0 + sh * (float)scyEnd);\n'
    '    const float px0s = xLoO ? -3.0e38f : (qx0s - a.r);\n'
    '    const float px1s = xHiO ? 3.0e38f : (qx1s + a.r);\n'
    '    const float py0s = yLoO ? -3.0e38f : (qy0s - a.r);\n'
    '    const float py1s = yHiO ? 3.0e38f : (qy1s + a.r);\n'
    '    int32_t nRes = 0;\n'
    '    bool resTrunc = false;\n'
)
rep(ANCH_HEAD, HEAD)

# res 建表用片窗
rep('Adds(tA, ddx, -px0, cnt);', 'Adds(tA, ddx, -px0s, cnt);')
rep('Adds(tB, ddx, -px1, cnt);', 'Adds(tB, ddx, -px1s, cnt);')
rep('Adds(tB, ddy, -py0, cnt);', 'Adds(tB, ddy, -py0s, cnt);')
rep('Adds(tB, ddy, -py1, cnt);', 'Adds(tB, ddy, -py1s, cnt);')
# 查询收集用片窗
rep('Adds(tA, ddx, -qx0, cnt);', 'Adds(tA, ddx, -qx0s, cnt);')
rep('Adds(tB, ddx, -qx1, cnt);', 'Adds(tB, ddx, -qx1s, cnt);')
rep('Adds(tA, ddy, -qy0, cnt);', 'Adds(tA, ddy, -qy0s, cnt);')
rep('Adds(tB, ddy, -qy1, cnt);', 'Adds(tB, ddy, -qy1s, cnt);')

# 子格循环：由 s=0..39 改成片内的全局子格范围
rep('    for (int32_t s = 0; s < 40; ++s) {\n'
    '        const int32_t scx = s & 7, scy = s >> 3;\n',
    '    for (int32_t scy = scyBeg; scy < scyEnd; ++scy) {\n'
    '    for (int32_t scx = scxBeg; scx < scxEnd; ++scx) {\n')

# trunc 上报到 anyTr
rep('        const bool trunc = resTrunc || poolTrunc;\n',
    '        const bool trunc = resTrunc || poolTrunc;\n'
    '        if (trunc) { anyTr = true; }   // [v2311] 本片被截断 => 整核切细重跑\n')

# 子格循环体收尾多一层大括号
rep('        }\n    }\n            nqc = 0;\n',
    '        }\n    }\n    }\n            nqc = 0;\n')

# 查询 for(;;) 收尾后：关片循环 + 判定是否重跑
rep('        if (stq >= m) { break; }\n    }\n',
    '        if (stq >= m) { break; }\n'
    '    }\n'          # for(;;)
    '    }\n'          # sxi
    '    }\n'          # syi
    '    if (!anyTr) { break; }        // 本核没截断 => 就地收工（pass0 是常态）\n'
    '    if (pass < 2) { over = false; }   // 还会重跑才清；最后一级的 over 必须留到投票\n'
    '    }\n')         # pass

s = s.replace('if (n < 4096 || n > 65536 || m < 512) { return false; }   // [v2311] m 上界放开',
              'if (n < 4096 || n > 65536 || m < 512) { return false; }   // [v2311] m 上界放开')
assert s.count('[v2311]') >= 3
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(DST, rel))
print('kernel = %d B (was %d, +%d)' % (os.path.getsize(P), N0, os.path.getsize(P) - N0))
print('4 files total = %d B  (limit 385000 / red 390000)' % tot)
