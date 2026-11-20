# -*- coding: utf-8 -*-
import io

r = open('AGENTS.md', 'rb').read()
t = r.decode('utf-8')
print('AGENTS.md %d B / %d 行 / 余 %d B (cap 65141)' % (len(r), t.count('\n'), 65141 - len(r)))
print('  NEW 块存在:', '2026-11-19 00:3x' in t, '| 死区原文已不在正文:', '锚点尺 7 炮全表' not in t)

n = io.open('ops/radius/v279-halfsplit/NOTES.md', encoding='utf-8').read()
print('v279 NOTES 说三份 CMakeLists:', '三份 CMakeLists.txt' in n, '| 还有四条?', '四条 CMake' in n)
print('v279 NOTES 存档横幅:', '不再发炮' in n)

f = io.open('build/overnight/FIRE_1119.md', encoding='utf-8').read()
print('FIRE_1119 md5 e713c3f9:', 'e713c3f9' in f, '| a95ddaab 残留:', 'a95ddaab' in f, '| 4.60 收尾:', '4.60' in f)

for p in ['README.md', 'ops/radius/CONTRACT.md', 'build/asks/README.md', 'build/remote/ut/NOTES_UT.md']:
    s = io.open(p, encoding='utf-8').read()
    print('%-34s 94炮:%s  停发:%s  作废:%s' % (p, '94' in s, '不再发炮' in s or '🛑' in s, '作废' in s))
