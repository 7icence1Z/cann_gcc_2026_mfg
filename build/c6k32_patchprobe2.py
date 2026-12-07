# -*- coding: utf-8 -*-
"""给 c6k32_probe 加"V→S 排空点"计数（原子、按站点），替换不可靠的 g_n_bar。"""
import io

P = 'build/c6k32_probe.py'
s = io.open(P, encoding='utf-8').read()
n0 = len(s)

REP = [
    ("'g_c_nhsum', 'g_c_k32')",
     "'g_c_nhsum', 'g_c_k32', 'g_c_drain', 'g_c_drain1')"),
    ("k32=%lld bar=%lld", "k32=%lld drain=%lld drain1=%lld"),
    ("g_c_nhsum, g_c_k32, (long long)g_n_bar);",
     "g_c_nhsum, g_c_k32, g_c_drain, g_c_drain1);"),
    ("KEY = ['bar', 'q', 'adds'", "KEY = ['q', 'adds'"),
    ("'pkt', 'nspok', 'qarm', 'scal', 'nhsum', 'k32']",
     "'pkt', 'nspok', 'qarm', 'scal', 'nhsum', 'k32', 'drain', 'drain1']"),
    # ① 老臂的逐查询排空点（两个包都有，文本未改）
    ("    ('                    if (k32) {',",
     "    ('                               true, al, {1, 1, 0, 0}, nh);'\n"
     "     '\\n                    PipeBarrier<PIPE_ALL>();',\n"
     "     '                               true, al, {1, 1, 0, 0}, nh);'\n"
     "     '\\n                    PipeBarrier<PIPE_ALL>();'\n"
     "     '\\n                    __atomic_fetch_add(&g_c_drain, 1, __ATOMIC_RELAXED);'),\n"
     "    ('                    if (k32) {',"),
    # ② 新臂的批级排空点（只有 v2388 有 ⇒ 可选锚点）
    ("     1),\n]",
     "     1),\n"
     "    ('                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S',\n"
     "     '                        PipeBarrier<PIPE_ALL>();'\n"
     "     '\\n                        __atomic_fetch_add(&g_c_drain1, 1, __ATOMIC_RELAXED);', 1),\n]"),
    # 打印
    ("   [v2388] k32 新臂命中查询=%-6d (占 %5.1f%%)   bar(全体 PipeBarrier)=%-6d  %.3f/查询'",
     "   [v2388] k32 新臂命中查询=%-6d (占 %5.1f%%)   V→S 排空: 老臂点=%-6d(%.3f/查询)  新臂点=%-6d(%.3f/批)'"),
    ("              % (st.get('k32', 0), (100.0 * st.get('k32', 0) / nq if nq else 0.0),\n"
     "                 st.get('bar', 0), (st.get('bar', 0) / q if q else 0.0)))",
     "              % (st.get('k32', 0), (100.0 * st.get('k32', 0) / nq if nq else 0.0),\n"
     "                 st.get('drain', 0), (st.get('drain', 0) / q if q else 0.0),\n"
     "                 st.get('drain1', 0), (st.get('drain1', 0) / st.get('pkt', 1))))"),
]

for old, new in REP:
    n = s.count(old)
    assert n == 1, (n, old[:70])
    s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok %d -> %d B' % (n0, len(s)))
