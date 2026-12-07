# -*- coding: utf-8 -*-
"""v2316-t104-combo：三项严格正交改动的合包（lead 12:2x 直接下令）。

父 = `ops/radius/v2314-c3-flat2d`（= v2307 + fp16 常驻臂，本地 34/34 + c3diag 8/8）。

1. **c3**：v2314 的 fp16/D=2 常驻臂（已含）＋ 把臂的 `n > 65536` 门抬到 **`n > 131072`**
   （AGENTS §0.3：8 格全部 `N < 131072` ⇒ c3 不会再被 n 门挡）。同时放开 `m > 65536`（v2311 的二号门）。
2. **切片重试**（逐字沿用 `build/v2311_mk.py` 已验证的那段）：`pass=0` 与父包同一路径，出现
   `resTrunc/poolTrunc` 时自动 `2x2` → `4x4` 切细重跑 ⇒ 聚类/大 n 也是零回退。
3. **µs 四格**：逐字沿用 `ops/radius/v2315-us4-fast` 的唯一变量（`RadiusSmallDirect` 压实段
   `Duplicate→cS` + `GatherMask→cS`，删掉 `Adds(cS,tmpf,0)` 纯拷贝与它的一道 WAR 屏障）。

用法：python -B build/v2316_mk.py
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2314-c3-flat2d')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2316-t104-combo')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'NOTES.md')
if os.path.isfile(p):
    os.remove(p)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
N0 = len(s)


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new)


# ---------------- 1) 两道门一起放开：n 65536 -> 131072、m 上界删除 ----------------
rep('if (n < 4096 || n > 65536 || m < 512 || m > 65536) { return false; }',
    'if (n < 4096 || n > 131072 || m < 512) { return false; }   // [v2316] n 门 65536->131072(8格全 N<131072)、m 上界放开')

# ---------------- 2) 切片重试（逐字来自 build/v2311_mk.py，已在 v2311 上验过）----------------
ANCH_HEAD = ('    int32_t nRes = 0;\n'
             '    bool resTrunc = false;   // [v2293] 超 RCAP 只截前缀\n')
HEAD = (
    '    // [v2311/v2316] 截断即切细重跑：pass0 = 整格（与父包同一路径），之后 2x2 -> 4x4\n'
    '    for (int32_t pass = 0; pass < 3; ++pass) {\n'
    '    const int32_t nSX = 1 << pass, nSY = 1 << pass;\n'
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
    '    bool resTrunc = false;\n')
rep(ANCH_HEAD, HEAD)

rep('Adds(tA, ddx, -px0, cnt);', 'Adds(tA, ddx, -px0s, cnt);')
rep('Adds(tB, ddx, -px1, cnt);', 'Adds(tB, ddx, -px1s, cnt);')
rep('Adds(tB, ddy, -py0, cnt);', 'Adds(tB, ddy, -py0s, cnt);')
rep('Adds(tB, ddy, -py1, cnt);', 'Adds(tB, ddy, -py1s, cnt);')
rep('Adds(tA, ddx, -qx0, cnt);', 'Adds(tA, ddx, -qx0s, cnt);')
rep('Adds(tB, ddx, -qx1, cnt);', 'Adds(tB, ddx, -qx1s, cnt);')
rep('Adds(tA, ddy, -qy0, cnt);', 'Adds(tA, ddy, -qy0s, cnt);')
rep('Adds(tB, ddy, -qy1, cnt);', 'Adds(tB, ddy, -qy1s, cnt);')

rep('    for (int32_t s = 0; s < 40; ++s) {\n'
    '        const int32_t scx = s & 7, scy = s >> 3;\n',
    '    for (int32_t scy = scyBeg; scy < scyEnd; ++scy) {\n'
    '    for (int32_t scx = scxBeg; scx < scxEnd; ++scx) {\n')

rep('        const bool trunc = resTrunc || poolTrunc;\n',
    '        const bool trunc = resTrunc || poolTrunc;\n'
    '        if (trunc) { anyTr = true; }\n')

rep('        }\n    }\n            nqc = 0;\n',
    '        }\n    }\n    }\n            nqc = 0;\n')

rep('        if (stq >= m) { break; }\n    }\n',
    '        if (stq >= m) { break; }\n'
    '    }\n'
    '    }\n'
    '    }\n'
    '    if (!anyTr) { break; }\n'
    '    if (pass < 2) { over = false; }\n'
    '    }\n')

# ---------------- 3) µs 四格：v2315-us4-fast 的唯一变量（逐字）----------------
rep('                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）',
    '                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);   // [v2315] 预填直接落发布行')

rep('        for (int32_t t = 0; t < rem; ++t) {\n'
    '            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;\n'
    '            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**\n'
    '            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),\n'
    '                       ixf.template ReinterpretCast<int32_t>(),\n'
    '                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // GatherMask → Adds\n'
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);\n'
    '            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）\n',
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;\n'
    '            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);\n'
    '            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**\n'
    '            GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),\n'
    '                       ixf.template ReinterpretCast<int32_t>(),\n'
    '                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // GatherMask → 下一轮预填（WAR）\n')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(DST, rel))
print('kernel %d -> %d B (%+d)' % (N0, os.path.getsize(P), os.path.getsize(P) - N0))
print('4 files total = %d B  (cap 386000 / red 390000)' % tot)
