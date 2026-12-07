# -*- coding: utf-8 -*-
"""把 `k32` 触发计数加进 build/c6k32_probe.py（一次性，纯文本替换）。"""
import io

P = 'build/c6k32_probe.py'
s = io.open(P, encoding='utf-8').read()
n0 = len(s)

REP = [
    ("'g_c_pkt', 'g_c_nspok', 'g_c_nqarm', 'g_c_nscal', 'g_c_nhsum')",
     "'g_c_pkt', 'g_c_nspok', 'g_c_nqarm', 'g_c_nscal', 'g_c_nhsum', 'g_c_k32')"),
    ("'qarm=%lld scal=%lld nhsum=%lld\\n\",\n'",
     "'qarm=%lld scal=%lld nhsum=%lld k32=%lld\\n\",\n'"),
    ("'        g_c_nhsum);\n'", "'        g_c_nhsum, g_c_k32);\n'"),
    ("KEY = ['q', 'adds'", "KEY = ['bar', 'q', 'adds'"),
    ("'qarm', 'scal', 'nhsum']", "'qarm', 'scal', 'nhsum', 'k32']"),
    # 可选锚点（只有新包有）
    ("INJ5 = RS.INJ + [",
     "INJ5 = RS.INJ + [\n"
     "    ('                    if (k32) {',\n"
     "     '                    if (k32) { __atomic_fetch_add(&g_c_k32, (long long)nb,"
     " __ATOMIC_RELAXED);', 1),"),
    # 允许"锚点不存在"（基线包没有 k32 那段）
    ("    for old, new in INJ5:\n        n = core.count(old)\n"
     "        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])",
     "    for it in INJ5:\n        old, new = it[0], it[1]\n        opt = (len(it) > 2)\n"
     "        n = core.count(old)\n"
     "        if opt and n == 0:\n            continue\n"
     "        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:70])"),
    ("        tot = sum(st.get(x, 0) for x in ('adds', 'mul', 'add', 'cmp', 'dup', 'gmask',",
     "        print('   k32 命中查询=%-6d   bar(全体 PIPEBarrier)=%-6d   (%.2f/查询)'\n"
     "              % (st.get('k32', 0), st.get('bar', 0),\n"
     "                 (st.get('bar', 0) / q if q else 0)))\n"
     "        tot = sum(st.get(x, 0) for x in ('adds', 'mul', 'add', 'cmp', 'dup', 'gmask',"),
]

for old, new in REP:
    assert s.count(old) == 1, (s.count(old), old[:60])
    s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok  %d -> %d B' % (n0, len(s)))
