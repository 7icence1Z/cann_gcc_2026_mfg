# -*- coding: utf-8 -*-
"""r4_03 第 9 轮（分隔发）：覆盖律最后一项的 calCount 由字面量 2048u 换成变量 al，
   并打印 al / nvu。该项仍 256 => al 无罪、问题在掩码所在槽位；变成 8 => al 有罪。"""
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


rep('                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, 2048u);',
    '                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, al);   // 变量 al（原为字面量 2048u）',
    'alvar')

rep('        p0[2125] = (int64_t)md.GetValue(1999);  // 期望 7',
    '        p0[2125] = (int64_t)md.GetValue(1999);  // 期望 7\n'
    '        p0[2130] = (int64_t)al;\n'
    '        p0[2131] = (int64_t)nvu;',
    'alprint')

rep('                printf("      md: sum=%lld',
    '                printf("      al=%lld nvu=%lld\\n", (long long)got0[2130], (long long)got0[2131]);\n'
    '                printf("      md: sum=%lld',
    'print')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss, 'bytes:', len(s.encode('utf-8')))
