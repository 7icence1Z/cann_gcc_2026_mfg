# -*- coding: utf-8 -*-
# 池的填充槽若 x==y==PSN，则 Sub(x,y)==0 => 填充槽被判成"命中"(d=0)，行里塞满 (qi,-1)。
# 改法：填充槽 x=+PSN / y=-PSN => 差 2e30 => 平方溢出 inf => 必然判不中。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:80])
    s = s.replace(old, new, cnt)


rep('            poolY.SetValue((uint32_t)t, PSN);',
    '            poolY.SetValue((uint32_t)t, -PSN);')
rep('            Duplicate(poolY[(uint32_t)np8], PSN, PP - np8);',
    '            Duplicate(poolY[(uint32_t)np8], -PSN, PP - np8);')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('pad y -> -PSN, %d B' % len(s.encode()))
