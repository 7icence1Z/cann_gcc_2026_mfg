# -*- coding: utf-8 -*-
# 由 build/v2030_split_c2/drv2030.cpp 派生 build/v2083_gate/drv2083.cpp：
#   ① mode 1 复刻 v2083 的新入口闸（`fastOK` 不再要求 `bx == 1`）；
#   ② STAT 之后多打一行 PROBE（读 kernel 里的 `V2083_MPROBE` 计数器）。
# 只写新文件，不动 v2030 的任何产物。
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'v2030_split_c2', 'drv2030.cpp')
DST = os.path.join(HERE, 'drv2083.cpp')

s = io.open(SRC, 'r', encoding='utf-8').read()

s = s.replace('// [v2030-split-c2 专用驱动]', '// [v2083-us4-slim 专用驱动]', 1)

old = '        if (okEnt && nq <= 0) { ++g_skip; continue; }'
assert old in s, 'anchor 1'
new = (
    '        //   ===== [v2083 · 轴 3] 复刻新入口闸：`fastOK` 不再要求 `bx == 1` =====\n'
    '        const bool entOK = (a.bx >= 1) && (a.by >= 1);\n'
    '        if (!entOK) { okEnt = false; }\n'
    '        if (okEnt && nq <= 0) { ++g_skip; continue; }'
)
s = s.replace(old, new, 1)

old2 = '    fprintf(stderr, "STAT mode=%lld hit=%ld fb=%ld skip=%ld dc=%lld get=%lld set=%lld vec=%lld gmsk=%lld put=%lld\\n",'
assert old2 in s, 'anchor 2'
new2 = (
    '#ifdef V2083_MPROBE   // 父包 TU（`_ab_parent.py`）没有这段插桩 ⇒ 必须条件编译\n'
    '    fprintf(stderr, "PROBE multi=%lld q=%lld nlo=%lld nhi=%lld\\n",\n'
    '            g_v2083_multi, g_v2083_q, g_v2083_nlo, g_v2083_nhi);\n'
    '#endif\n'
    + old2
)
s = s.replace(old2, new2, 1)

io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('written %s (%d B)' % (DST, len(s.encode('utf-8'))))
