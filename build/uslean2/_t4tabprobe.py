# -*- coding: utf-8 -*-
"""`zz-t4tab`：把 `v2474-t4tab` 的**新建表段**插桩，报三件事：
1. `seed` 实际执行次数、`Adds` 实际调用次数（父包口径 = 1 024 次 `int64` 同址 `SetValue`/核）；
2. `Adds` 覆盖的元素总数（应 = `ntab - 8`）；
3. **建表结果的逐项自校验**：`ix[j] == j` 全表比对，报 mismatch 数（应 0）——
   这是本包在本地**唯一有校验力**的证据（shim 无排序模型 ⇒ golden 对 Tile4 无效）。
用完删除。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-t4tab')

ANCHOR = """            PipeBarrier<PIPE_ALL>();
            for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
                const uint32_t cnt = ((ntab - sp) < sp) ? (ntab - sp) : sp;
                const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
                Adds(ixt[sp], ixt, (int32_t)sp, c8);
                PipeBarrier<PIPE_V>();
            }
        }"""

PROBE = """            g_tab_ntab = ntab;
            PipeBarrier<PIPE_ALL>();
            for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
                const uint32_t cnt = ((ntab - sp) < sp) ? (ntab - sp) : sp;
                const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
                Adds(ixt[sp], ixt, (int32_t)sp, c8);
                ++g_tab_adds;
                g_tab_elems += cnt;
                PipeBarrier<PIPE_V>();
            }
            {
                uint32_t mm = 0;
                for (uint32_t j = 0u; j < ntab; ++j) {
                    if (ixt.GetValue(j) != (int32_t)j) { ++mm; }
                }
                g_tab_mismatch += mm;
            }
        }"""

CNT = '''// ======== [zz-t4tab] 建表插桩（一次性，用完删）========
#include <cstdio>
static long     g_tab_seed     = 0;
static long     g_tab_adds     = 0;
static long     g_tab_elems    = 0;
static long     g_tab_mismatch = 0;
static uint32_t g_tab_ntab     = 0;
struct T4TabDump {
    ~T4TabDump() {
        std::fprintf(stderr, "[TAB] seed=%ld adds=%ld elems=%ld ntab=%u mismatch=%ld\\n",
                     g_tab_seed, g_tab_adds, g_tab_elems, (unsigned)g_tab_ntab, g_tab_mismatch);
    }
};
static T4TabDump g_t4tabdump;
'''


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    s = io.open(src, encoding='utf-8', newline='').read()
    assert s.count(ANCHOR) == 1, 'ANCHOR 命中 %d 次' % s.count(ANCHOR)
    s = s.replace(ANCHOR, PROBE)
    # seed 计数：插在 seed 循环体里
    old_seed = '                ixt.SetValue(j, (int32_t)j);'
    assert s.count(old_seed) == 1
    s = s.replace(old_seed, old_seed + ' ++g_tab_seed;')
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + CNT, 1)
    assert 'T4TabDump' in s.split('// ======== [CORE-END]')[0]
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
    print('zz-t4tab kernel %d B md5 %s CRLF=%d' % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n')))


if __name__ == '__main__':
    main()
