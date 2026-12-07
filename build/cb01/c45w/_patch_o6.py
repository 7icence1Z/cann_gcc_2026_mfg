# -*- coding: utf-8 -*-
p = 'build/cb01/c45w/REPORT.md'
t = open(p, encoding='utf-8').read()
old = '### 11.7.5 c5 \u7684\u94b1\u5728\u54ea\uff08`al` \u5df2\u5230\u5cf0\u503c\u4e0b\u7684\u66ff\u4ee3\u89e3\u91ca\uff09'
new = old + '\n\n' + '\n'.join([
 '> \u26d4 **2026-11-26 \u672c\u8282\u5df2\u88ab [O6.md](O6.md) \u63a8\u7ffb\uff0c\u4e0d\u8981\u5f15\u7528\u4e0b\u9762\u8fd9\u5f20\u8868\u3002** \u7406\u7531\u4e24\u6761\uff1a',
 '> \u2460 `O6 = nblk\u00b7D\u00b72048\u00b7g` \u91cc\u7684 `g` \u662f `account()` \u7684\u9ed8\u8ba4\u53c2\u6570\uff08L45\uff09\uff0c\u53ea\u4e3a\u95ed\u5408\u800c\u5b58\u5728',
 '> \u21d2 **1874.7 \u662f\u6b8b\u5dee\uff0c\u4e0d\u662f `L1476` \u7684\u4ef7**\uff1b\u2461 \u300c\u5df2\u5728\u5cf0\u503c\u300d\u81ea\u76f8\u77db\u76fe\uff08\u9690\u542b 0.509 cyc/lane vs 0.036 = 14\u00d7\uff09\u3002',
 '> \u73b0\u5728\u53ea\u77e5\u9053 `O6` \u7684\u533a\u95f4\uff1ac4 **[62, 372]**\u3001c5 **[315, 802] cyc/\u67e5\u8be2**\uff08\u4e0b\u754c=\u5b98\u65b9 `Gather` \u5cf0\u503c\uff0c\u4e0a\u754c=\u5b9e\u6d4b\u51cf\u5df2\u7b97\u9879\uff09\u3002',
 '> **\u4e14\u300c\u7a7a\u95f4\u91cd\u6392\u70b9\u300d\u6253\u4e0d\u5230 `L1476`**\uff08\u8f93\u5165\u662f\u884c\u4e3b\u5e8f\u3001`workspace=0`\u3001`v380-notab` \u5df2\u5224\u8d1f 2.5~3.5\u00d7\uff09\u3002',
])
assert old in t, 'header not found'
assert t.count(old) == 1, 'ambiguous'
t = t.replace(old, new)
open(p, 'w', encoding='utf-8', newline='\n').write(t)
bad = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
print('REPORT.md', len(t.encode()), 'ctrl', bad, 'CRLF', t.count(chr(13)))
q = open('build/cb01/c45w/O6.md', encoding='utf-8').read()
print('O6.md', len(q.encode()), 'ctrl', [hex(ord(c)) for c in q if ord(c) < 0x20 and c not in '\n\t'], 'CRLF', q.count(chr(13)))
