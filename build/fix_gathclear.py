# -*- coding: utf-8 -*-
# 诊断兼兜底：每次取 j 之前把 gathJ 整段清成 -1，排除"GatherMask 少写、尾部读到上一个查询的脏值"。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = """                uint64_t nhv = 0;
                RADIUS_RGM(gathJ, poolJ, PP, nhv);"""
new = """                Duplicate(gathJ, (int32_t)-1, PP);
                PipeBarrier<PIPE_V>();
                uint64_t nhv = 0;
                RADIUS_RGM(gathJ, poolJ, PP, nhv);"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('gathJ clear added, %d B' % len(s.encode()))
