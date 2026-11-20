# -*- coding: utf-8 -*-
"""修 r4_03：al/nvu 是块作用域，dump 在循环外 => 用跨块变量带出来。"""
import io

P = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(P, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


rep('    uint32_t pref[9];            // mode 20/22 的段前缀和（dump 在收尾之后做）',
    '    uint32_t pref[9];            // mode 20/22 的段前缀和（dump 在收尾之后做）\n'
    '    uint32_t g_al = 0u, g_nvu = 0u;   // 跨块带出（dump 在循环外）', 'decl')

rep('                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, al);   // 变量 al（原为字面量 2048u）',
    '                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, al);   // 变量 al（原为字面量 2048u）\n'
    '                g_al = al;\n'
    '                g_nvu = nvu;', 'carry')

rep('        p0[2130] = (int64_t)al;\n        p0[2131] = (int64_t)nvu;',
    '        p0[2130] = (int64_t)g_al;\n        p0[2131] = (int64_t)g_nvu;', 'use')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss, 'bytes:', len(s.encode('utf-8')))
