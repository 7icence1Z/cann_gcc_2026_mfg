# -*- coding: utf-8 -*-
"""Correct FACTS.md §58.6 in place: the '813 = per-query / only 6% off' claim is dead."""
import hashlib
import io
import os
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'FACTS.md')

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())

# --- 1) banner right after the §58.6 heading
HEAD = '### \u00a758.6 \u2605\u2605\u2605\u2605 \u4fee\u6b63\u540e\u7684 `max` \u5f8b\u7acb\u523b\u628a c4 \u7684\u672a\u77e5\u91cf**\u53d8\u5927**\uff1a`634.2` \u2192 **763.2 cycle/\u67e5\u8be2\uff08\u5360 46.8%\uff09**\n'
assert txt.count(HEAD) == 1, 'heading count=%d' % txt.count(HEAD)
BANNER = HEAD + """
> **\U0001f534 2026-11-26 07:3x \u5934\u6761\u964d\u7ea7\uff1a\u672c\u8282\u7684 `634.2` \u4e0e `763.2` \u90fd\u4e0d\u80fd\u5f53\u300c\u67d0\u4e2a\u6784\u4ef6\u7684\u4ef7\u300d\u5f15\u7528\uff0c\u4e14\u4e0b\u9762\u7b2c 2 \u70b9\u6574\u6761\u4f5c\u5e9f\u3002**
> \u539f\u56e0\u89c1 `\u00a760`\uff1a\u2460 `RadiusCellGroup` \u7684\u70b9\u626b\u63cf\u662f**\u6bcf slab**\u3001\u4e0d\u662f\u6bcf\u67e5\u8be2\uff1b\u2461 `wfloor` \u90a3 41 \u6b21 UB \u6807\u91cf\u8bfb **311.7 \u662f\u865a\u6570**\uff08`v838`/`v867` \u5224\u514d\u8d39\uff09\uff1b
> \u2462 \u672c\u8282\u6f0f\u4e86\u5757\u2461 \u7684 `\u00d710 slab/\u683c` \u4e0e\u6574\u5757 `RadiusCellRows`\u3002\u9010\u9879\u91cd\u5b9a\u4ef7\u540e c4 \u6b8b\u5dee = **505~633**\uff0c\u7531\u5757\u2461 57 + \u5757\u2464 87~208 + \u5757\u2463 \u63a7\u5236 108 + \u9010\u547d\u4e2d\u5b58 49 \u62fc\u6210\uff08`\u00a760.5`\uff09\u3002
> **\u672c\u8282\u4fdd\u7559\u4e0b\u6765\u7684\u53ea\u6709\u4e24\u4ef6\u4e8b\uff1a\u6876 `E` \u4ece 640 \u964d\u5230 511\uff0c\u4ee5\u53ca\u300c\u603b\u91cf\u4e0d\u53d8\u65f6\u672a\u77e5\u91cf\u4f1a\u53d8\u5927\u300d\u8fd9\u4e2a\u65b9\u5411\u3002**\n"""
txt = txt.replace(HEAD, BANNER, 1)

# --- 2) replace the whole wrong "point 2" block between markers
A = '2. **\u5b83\u53cd\u800c\u8ba9\u300c\u5feb\u8def\u4e0d\u8dd1\u300d\u66f4\u786e\u5b9a\u4e86**'
B = '3. **\u300c\u4e0a\u754c\u300d\u4e5f\u8ddf\u7740\u53d8**'
assert txt.count(A) == 1, 'A count=%d' % txt.count(A)
assert txt.count(B) == 1, 'B count=%d' % txt.count(B)
i, j = txt.index(A), txt.index(B)
assert 0 < i < j
NEW = """2. **\U0001f534 \u672c\u70b9\u6574\u6761\u4f5c\u5e9f\uff082026-11-26 07:3x\uff0c\u89c1 `\u00a760`\uff09\u3002** \u539f\u6587\u628a `RadiusCellGroup` \u7684\u70b9\u626b\u63cf\u5f53\u6210\u4e86**\u6bcf\u67e5\u8be2\u4e00\u6b21**\u3001\u7b97\u51fa `\u7ea6 813 cycle`\u3001\u53c8\u8bf4\u5b83\u4e0e\u6b8b\u5dee `763.2` \u300c\u53ea\u5dee 6%\u300d\u3002**\u4e24\u4e2a\u6570\u90fd\u9519\u5728\u5206\u6bcd\u4e0a**\uff1a
   \u5b83\u662f**\u6bcf slab** \u7684\u4e00\u6b21\u626b\u63cf\uff1bc4 \u4e00\u683c **10 \u4e2a slab**\uff08`\u230820 032 / 2 048\u2309`\uff0c\u4e0e `rowcov` \u786c\u8ba1\u6570 `flush = 80` / \u6bcf\u683c 800 \u70b9 slab \u4e92\u76f8\u5bf9\u4e0a\uff09\uff0c\u8fd9 10 \u4e2a slab \u670d\u52a1 **322 \u6761\u67e5\u8be2**\uff1a
   \u5355 slab \u4ef7 `11 op \u00d7 73 + 10 \u00d7 1.04 = 813.4` \u644a\u9500\u5230\u6bcf\u67e5\u8be2\u662f `10 \u00d7 813.4 / 322 = 25.2`\uff1b\u53e0\u4e0a `RadiusCellLoad`\uff08`2 \u00d7 Gather(2 048) @ 5 lane/cycle = 820` + DMA \u2248 200\uff0c\u540c\u6837 \u00d710/322\uff09\u21d2 **\u5757\u2461 \u7ea6 57 cycle/\u67e5\u8be2**\u3002
   **\u21d2 \u5b83\u6bd4 763.2 \u5c0f\u4e00\u4e2a\u91cf\u7ea7\uff0c\u300c\u6bcf\u67e5\u8be2\u90a3 1 \u6b21 `RadiusCellGroup` \u7684\u56fa\u5b9a\u5f00\u9500\u300d\u8fd9\u4e2a\u5019\u9009\u4e0d\u6210\u7acb\u3002**
   \uff08\u6211\u628a\u8fd9\u4e2a\u5206\u6bcd\u9519\u4e86**\u4e24\u6b21**\uff1a\u5148\u5f53 813/\u67e5\u8be2\uff0c\u540e\u5f53 813/322 = 2.5 \u2014\u2014 \u4e24\u6b21\u90fd\u6f0f\u4e86\u300c10 slab/\u683c\u300d\u3002\u7eaa\u5f8b\u5df2\u8fdb `AGENTS \u00a70.7`(e)\u3002\uff09

"""
txt = txt[:i] + NEW + txt[j:]

# --- 3) caveat on point 3's premise
C = '**\u21d2 \u53d6\u6d88\u6211\u5728 `\u00a757.3` \u7b97\u51fa\u7684\u300c\u5168 (D) \u503c +1.43 \u5747\u5206\u300d\u7684\u4f5c\u4e3a\u53ef\u884c\u4f30\u503c**\uff1b\u5b83\u4ecd\u7136\u662f\u4e00\u4e2a\u4e0a\u754c\uff0c**\u4e0d\u662f\u4e00\u4e2a\u53ef\u62a5\u8d26\u7684\u9884\u671f**\u3002\u914d\u5957\u7684 `\u00a70.7` 9(d) \u7ed3\u8bba\u4e0d\u53d8\uff08D1+D2 \u4ecd\u4e0e `v838` \u51b2\u7a81\uff09\u3002'
assert txt.count(C) == 1, 'C count=%d' % txt.count(C)
txt = txt.replace(C, C + '**\u26a0\ufe0f \u4f46\u672c\u70b9\u91cc\u90a3\u4e2a\u300c763 \u7684\u56fa\u5b9a\u5f00\u9500\u300d\u524d\u63d0\u5df2\u5224\u5426\uff08\u89c1\u4e0a\uff09\uff0c\u6240\u4ee5\u300c984 \u91cc\u6709 763 \u662f\u91cd\u590d\u8ba1\u4ef7\u300d\u8fd9\u53e5\u4f5c\u5e9f\uff1b\u672c\u70b9\u7684\u4e0a\u754c\u6027\u8d28\u4e0d\u53d8\u3002**', 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('FACTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s' % hashlib.md5(raw).hexdigest().upper())
print('still-wrong count of "8 x 73 = 584" :', t2.count('8 \u00d7 73 = 584'))
print('still-wrong count of "\u53ea\u5dee 6%"        :', t2.count('\u53ea\u5dee 6%'))
