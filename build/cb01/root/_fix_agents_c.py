# -*- coding: utf-8 -*-
"""Rewrite AGENTS.md 0.7 item (c) with the repriced residual; add (e) amortization rule.
Budget: 65140 effective ceiling; must keep >=400 B headroom."""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'AGENTS.md')

OLD = """   \u21d2 **c4 \u7684 `634.2`\uff08\u5360 39%\uff09\u5f52\u5c5e\u4ecd\u672a\u5b9a**\uff08V\u2192S \u63e1\u624b / `GatherMask` \u5ef6\u8fdf / \u4e0a\u6e38\u7b49\u5f85\uff0c\u4e09\u8005\u7ed3\u6784\u6027\u4e0d\u53ef\u5206\u8fa8\uff09\u3002
   **\u4e0d\u8bb8\u628a\u4efb\u4f55\u4e00\u4e2a\u5f53\u7ed3\u8bba\u5f15\u7528**\uff1b\u5224\u522b\u53ea\u6709 L1 \u6bb5\u5bbd\u6216 L2 `T` \u94fa lane \u4e24\u6761\uff0c\u90fd\u8981\u5e73\u53f0\u3002
"""

NEW = """   \u21d2 **\u90a3\u4e2a"634.2"\u4e0d\u662f\u4e00\u4e2a\u6784\u4ef6\u7684\u4ef7\u3002** 2026-11-26 \u9010\u9879\u91cd\u5b9a\u4ef7\u540e c4 \u6b8b\u5dee **505~633**\uff0c\u7531\u56db\u5757\u62fc\u6210\uff1a
   \u5757\u2461 \u6f0f\u4e58 \u00d710 slab/\u683c\uff082.5\u2192**57**\uff09\u3001\u5757\u2464 `RadiusCellRows` **\u6574\u5757\u6f0f\uff0887~208\uff09**\u3001\u5757\u2463 \u5faa\u73af\u63a7\u5236 **108**\u3001\u9010\u547d\u4e2d GM \u5b58 **49**\uff1b
   `wfloor` \u90a3 41 \u6b21 UB \u6807\u91cf\u8bfb **311.7 \u662f\u865a\u6570**\uff08`v838`/`v867` \u5224\u514d\u8d39\uff09\u3002**\u4e24\u5904\u8bef\u5dee\u6070\u597d\u62b5\u6d88 \u21d2 "\u95ed\u73af"\u4e0d\u7b49\u4e8e"\u5355\u4ef7\u5bf9"\u3002**
   **\u4e0d\u8bb8\u628a\u4efb\u4f55\u4e00\u4e2a\u5f53\u7ed3\u8bba\u5f15\u7528**\uff1b\u5224\u522b\u53ea\u6709 L1 \u6bb5\u5bbd\u6216 L2 `T` \u94fa lane \u4e24\u6761\uff0c\u90fd\u8981\u5e73\u53f0\u3002

   **(e) \u644a\u9500\u7684\u5206\u6bcd\u91cc\u5fc5\u987b\u540c\u65f6\u6709\u300c\u51e0\u6761\u67e5\u8be2\u300d\u548c\u300c\u51e0\u6b21\u5757\u8bbf\u95ee\u300d\uff0c\u53ea\u51fa\u73b0\u4e00\u4e2a\u662f 100% \u4f1a\u9519\u7684\u3002**
   \u5757\u2461 \u7684 `11 op \u00d7 73 + 10 \u00d7 1.04 = 813.4` \u662f**\u4e00\u4e2a slab** \u7684\u4ef7\uff1b\u4e00\u683c 10 slab \u670d\u52a1 322 \u67e5\u8be2 \u21d2 \u6bcf\u67e5\u8be2 `10 \u00d7 813/322 = 25.2`
   \uff08\u6211\u4e24\u6b21\u5199\u6210 813 \u4e0e 2.5\uff09\u3002\u53cd\u5411\u66f4\u9690\u853d\uff1a**\u53cd\u89e3\u51fa\u7684\u4e58\u6570\u5bf9\u81ea\u5df1\u7684\u5047\u8bbe\u6c38\u8fdc\u6709\u6548\uff0c\u4e0d\u80fd\u5f53\u8bc1\u636e**\uff08\u5b83\u5438\u6536\u4e00\u5207\u672a\u547d\u540d\u9879\uff09\u3002
   \u540c\u7406 **`nq` \u4e0d\u662f\u65cb\u94ae**\uff1a\u5f8b 2\u2032 \u4e0b `al` \u600e\u4e48\u53d8\u90fd\u662f 73 \u21d2 `Exact` \u6052 511\uff0c\u800c `nq` \u51cf\u534a \u21d2 \u5757\u2461 `25+32\u219250+64` \u21d2 **\u51c0 \u221257/\u67e5\u8be2**\u3002
"""

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())
assert txt.count(OLD) == 1, 'anchor count = %d' % txt.count(OLD)
txt = txt.replace(OLD, NEW, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s  crc32=%08X  headroom(vs 65140)=%d'
      % (hashlib.md5(raw).hexdigest().upper(),
         __import__('zlib').crc32(raw) & 0xFFFFFFFF, 65140 - len(raw)))
