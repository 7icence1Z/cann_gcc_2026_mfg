# -*- coding: utf-8 -*-
# [v2597-c3vec] 探针扩展：把「burst UB 落点」这一支也数出来（bs=true 的判题拓扑）
import io

p = r'build/v2597_probe.py'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
orig = t

# ---- 1) 计数器声明：加 ubrow / ubchunk
old = "        'static long long g_v2597_gate = 0;  // 进入门打开的次数\\n'\n"
assert t.count(old) == 1
t = t.replace(old, old +
    "        'static long long g_v2597_ubrow = 0; // 整行写法落点①（写进 burst UB 缓冲）的行数\\n'\n"
    "        'static long long g_v2597_ubchunk = 0; // bs=true 的 chunk 个数\\n'\n")

old = ("        '    fprintf(stderr, \"V2597 row=%lld prev=%lld dma=%lld gate=%lld\\\\n\",\\n'\n"
       "        '            g_v2597_row, g_v2597_prev, g_v2597_dma, g_v2597_gate);\\n'\n")
assert t.count(old) == 1, t.count(old)
t = t.replace(old,
    "        '    fprintf(stderr, \"V2597 row=%lld prev=%lld dma=%lld gate=%lld ubrow=%lld ubchunk=%lld\\\\n\",\\n'\n"
    "        '            g_v2597_row, g_v2597_prev, g_v2597_dma, g_v2597_gate, g_v2597_ubrow, g_v2597_ubchunk);\\n'\n")

# ---- 2) 两个注入锚
old = "    # 5) 落盘笔数\n"
assert t.count(old) == 1
t = t.replace(old, '''    # 5b) bs=true 的 chunk（判题拓扑走这一支）
    ('        sk.burst = bs;',
     '        sk.burst = bs;\\n'
     '        if (bs) { __atomic_fetch_add(&g_v2597_ubchunk, 1, __ATOMIC_RELAXED); }'),
    # 5c) 落点①：整行写进 burst UB 缓冲
    ('                                vecUBw = true;',
     '                                __atomic_fetch_add(&g_v2597_ubrow, 1, __ATOMIC_RELAXED);\\n'
     '                                vecUBw = true;'),
''' + old)

# ---- 3) 打印列 + 判据（两条落点合起来算 anyrow）
old = ("    print('%-20s b%-2d %-5s %-6s row=%-5s prev=%-5s dma=%-5s gate=%-5s' % (\n"
       "        'case', 0, '', '', '', '', '', ''))\n")
assert t.count(old) == 1
t = t.replace(old,
    "    print('%-20s b%-2d %-5s %-6s row=%-5s prev=%-5s dma=%-5s gate=%-5s ubrow=%-5s ubchunk=%-5s' % (\n"
    "        'case', 0, '', '', '', '', '', '', '', ''))\n")

old = ("            print('%-20s b%-2d %-5s %-6s row=%-5d prev=%-5d dma=%-5d gate=%-5d' % (\n"
       "                name, bn, 'PASS' if ok else 'FAIL', msg,\n"
       "                st.get('row', 0), st.get('prev', 0), st.get('dma', 0), st.get('gate', 0)))\n")
assert t.count(old) == 1
t = t.replace(old,
    "            print('%-20s b%-2d %-5s %-6s row=%-5d prev=%-5d dma=%-5d gate=%-5d ubrow=%-5d ubchunk=%-5d' % (\n"
    "                name, bn, 'PASS' if ok else 'FAIL', msg,\n"
    "                st.get('row', 0), st.get('prev', 0), st.get('dma', 0), st.get('gate', 0),\n"
    "                st.get('ubrow', 0), st.get('ubchunk', 0)))\n")

old = "            anyrow += st.get('row', 0)\n"
assert t.count(old) == 1
t = t.replace(old, "            anyrow += st.get('row', 0) + st.get('ubrow', 0)\n")

# ---- 4) 用例：dense 两档同时跑 bn=1（bs=false，走 GM 落盘）与 bn=40（bs=true，走 UB 落点）
old = "    ('c3like-n8k-dense',  8192, 346, 2, 64, 2.0, 'f16', 0, False,   4, 1, 1, (1,)),"
assert t.count(old) == 1
t = t.replace(old, "    ('c3like-n8k-dense',  8192, 346, 2, 64, 2.0, 'f16', 0, False,   4, 1, 1, (1, 40)),")
old = "    ('c3like-n16k-dense', 16384, 346, 2, 64, 2.0, 'f16', 0, False,  4, 1, 1, (1,)),"
assert t.count(old) == 1
t = t.replace(old, "    ('c3like-n16k-dense', 16384, 346, 2, 64, 2.0, 'f16', 0, False,  4, 1, 1, (1, 40)),")

io.open(p, 'w', encoding='utf-8', newline='').write(t)
print('probe patched %d -> %d B' % (len(orig.encode()), len(t.encode())))
