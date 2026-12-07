# -*- coding: utf-8 -*-
"""从 build/v2004_c3tile4/drv_t4.cpp 生成 v2007 的探针驱动（只改名 + 增一列 chunks）。"""
import io

SRC = 'build/v2004_c3tile4/drv_t4.cpp'
DST = 'build/v2007_c3anynq/drv_v2007.cpp'

s = io.open(SRC, newline='').read()
s = s.replace('V2004_C3T4_PROBE', 'V2007_C3AN_PROBE').replace('g_v2004_t4_', 'g_v2007_')
s = s.replace('[v2004] bn=40', '[v2007] bn=40')
s = s.replace('T4 block=', 'T7 block=')
s = s.replace('T4NQ nqsum=', 'T7NQ nqsum=')
s = s.replace('T4TOTAL launch=', 'T7TOTAL launch=')
s = s.replace('(long long)(c.fp16 ? 1 : 0), (long long)bn);',
              '(long long)(c.fp16 ? 1 : 0), (long long)bn);')

# ① 每核多记一个 chunks
s = s.replace('        const long long b0 = g_v2007_batches;',
              '        const long long b0 = g_v2007_batches;\n'
              '        const long long c0 = g_v2007_chunks;')
s = s.replace('launch=%lld hits=%lld batches=%lld\\n"',
              'launch=%lld hits=%lld batches=%lld chunks=%lld\\n"')
s = s.replace('g_v2007_launch - l0, g_v2007_hits - h0, g_v2007_batches - b0);',
              'g_v2007_launch - l0, g_v2007_hits - h0, g_v2007_batches - b0,\n'
              '                g_v2007_chunks - c0);')
# ② 汇总多记 chunks
s = s.replace('"T7TOTAL launch=%lld queries=%lld batches=%lld hits=%lld\\n",',
              '"T7TOTAL launch=%lld queries=%lld batches=%lld hits=%lld chunks=%lld\\n",')
s = s.replace('g_v2007_launch, g_v2007_queries, g_v2007_batches, g_v2007_hits);',
              'g_v2007_launch, g_v2007_queries, g_v2007_batches, g_v2007_hits, g_v2007_chunks);')

open(DST, 'wb').write(s.encode('utf-8'))
print('written', DST, len(s))
for tag in ('V2007_C3AN_PROBE', 'g_v2007_', 'T7', 'V2004', 'T4'):
    print(tag, s.count(tag))
