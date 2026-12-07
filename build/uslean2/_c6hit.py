# -*- coding: utf-8 -*-
"""`zz-c6hit`：c6 Tile4 内层的**命中剖面**插桩（一次性，用完删）。

lead 2026-12-04 20:0x 的问题：c6 的 `tbest = 30.991 µs` 低于"全量扫"的造型下界，
唯一解释是"不算全部 n"——要么早退（每查询前 K 个点就满），要么剪枝。
本仪器量的是**早退能不能兑现**：

- `nh`    = 每个（查询, 点块）的掩码命中数（= `GatherMask` 的 `selv4[t]`，fp32 下就是精确命中数）
- `pos`   = 该（查询, 点块）真正进池的条数（受 `end = kk - cntA` 截断）
- `satK`  = `nh >= kk`（该查询在这一块就满了）
- `sat32` = 掩码第 0..31 位全 1（"前 32 个点全中" ⇒ 一条合法的零扫描快路）
- `pairs` = （查询, 点块）对总数 ⇒ `pairs / nq` = **每查询实际扫了几个点块**（早退的直接证据）
- `nq`    = 进过 Tile4 查询循环的查询数

判据：若 `pairs/nq < nblk`，早退在跑；若 `== nblk`，早退**一次都没开**。
用完删除（`ops/radius/zz-c6hit`）。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-c6hit')

CNT = '''// ======== [zz-c6hit] c6 命中剖面（一次性仪器，用完删）========
#include <cstdio>
static long g_h[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
struct T4C6HitDump {
    ~T4C6HitDump() {
        std::fprintf(stderr,
            "[HIT] nq=%ld pairs=%ld nhsum=%ld nhmax=%ld satK=%ld nh0=%ld possum=%ld possat=%ld"
            " first32=%ld posmax=%ld\\n",
            g_h[10], g_h[7], g_h[0], g_h[1], g_h[2], g_h[3], g_h[4], g_h[5], g_h[6], g_h[8]);
        if (g_h[10] > 0) {
            std::fprintf(stderr, "[HIT] perQ: nh=%.2f pairs=%.2f pos=%.2f satK=%.1f%% first32=%.1f%%\\n",
                (double)g_h[0] / (double)g_h[10], (double)g_h[7] / (double)g_h[10],
                (double)g_h[4] / (double)g_h[10],
                100.0 * (double)g_h[2] / (double)g_h[10], 100.0 * (double)g_h[6] / (double)g_h[10]);
        }
    }
};
static T4C6HitDump g_t4c6hitdump;
'''


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    s = io.open(src, encoding='utf-8', newline='').read()
    L = s.split('\n')

    def find(sub, start=0):
        for i in range(start, len(L)):
            if sub in L[i]:
                return i
        raise AssertionError('未找到: ' + sub)

    # --- 站点 1：`if (cntA[q] < (int32_t)kk) {` （每（查询,点块）一次；cntA==0 即首块）---
    i1 = find('if (cntA[q] < (int32_t)kk) {')
    L.insert(i1 + 1, '                            if (cntA[q] == 0) { ++g_h[10]; }')
    # --- 站点 2：`if (nh > NB) { nh = NB; }` 之后 ---
    i2 = find('if (nh > NB) { nh = NB; }', i1)
    ins2 = [
        '                        {',
        '                            ++g_h[7];',
        '                            g_h[0] += nh;',
        '                            if (nh > g_h[1]) { g_h[1] = nh; }',
        '                            if (nh >= (int64_t)kk) { ++g_h[2]; }',
        '                            if (nh == 0) { ++g_h[3]; }',
        '                            LocalTensor<uint32_t> mk4w(TPosition::VECCALC,',
        '                                (uint32_t)(oMK4 + (uint32_t)(((uint32_t)t * (uint32_t)al) >> 3)), 1u);',
        '                            const uint32_t m32 = mk4w.GetValue(0u);',
        '                            if (m32 == 0xFFFFFFFFu) { ++g_h[6]; }',
        '                        }',
    ]
    for k, line in enumerate(ins2):
        L.insert(i2 + 1 + k, line)
    # --- 站点 3：`cntA[qq] += (int32_t)pos;` 之后 ---
    i3 = find('cntA[qq] += (int32_t)pos;', i2)
    ins3 = [
        '                        {',
        '                            g_h[4] += pos;',
        '                            if (pos >= (int64_t)kk) { ++g_h[5]; }',
        '                            if (pos > g_h[8]) { g_h[8] = pos; }',
        '                        }',
    ]
    for k, line in enumerate(ins3):
        L.insert(i3 + 1 + k, line)

    s = '\n'.join(L)
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + CNT, 1)
    assert 'T4C6HitDump' in s.split('// ======== [CORE-END]')[0]

    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp'):
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            io.open(d, 'w', encoding='utf-8', newline='\n').write(s)
        else:
            io.open(d, 'wb').write(io.open(os.path.join(SRC, rel), 'rb').read())
    out = io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'rb').read()
    assert out.count(b'\r\n') == 0
    print('zz-c6hit kernel %d B md5 %s CRLF=%d' % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n')))


main()
