# -*- coding: utf-8 -*-
"""把两处仪器块从交付包里彻底删掉（平台静态扫描 `fprintf/stdio/stderr` ⇒ HTTP 400）。
仪器改为在 build/v2264_stream.py 里文本注入。"""
import io

P = r'ops\radius\v2264-c3-stream\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

# 1) 头部 stdio include 块
head = ('#if defined(RADIUS_C3_STREAM_STATS)\n'
        '#include <stdio.h>      // 仅本机仪器轮：宏只在 build/v2264 的驱动里定义，平台/五门编译都不含本行\n'
        '#endif\n')
assert t.count(head) == 1, '头块形状变了'
t = t.replace(head, '')

# 2) 尾部 stats 块
tail = ('#ifdef RADIUS_C3_STREAM_STATS\n'
        '    fprintf(stderr, "[v2264] bid=%d/%d poolN=%d trunc=%d nq=%d nqMax=%d\\n",\n'
        '           (int)a.bid, (int)bn, (int)poolN, (int)trunc, (int)nqTot, (int)nqMax);\n'
        '#endif\n')
assert t.count(tail) == 1, '尾块形状变了'
t = t.replace(tail, '')

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
b = open(P, 'rb').read()
print('kernel %d B CRLF %d' % (len(b), b.count(b'\r\n')))
low = b.lower()
for kw in [b'printf', b'stdio', b'stderr', b'cout', b'cerr', b'cstdio', b'puts', b'getenv']:
    print('  %-9s %d' % (kw.decode(), low.count(kw)))
