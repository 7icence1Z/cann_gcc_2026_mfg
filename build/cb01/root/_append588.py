# -*- coding: utf-8 -*-
"""Append FACTS.md 58.8 -- RadiusCellRows read verbatim; a never-modelled per-cell pass."""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'FACTS.md')

SEC = '''
### \u00a758.8 \u2605\u2605\u2605\u2605 `RadiusCellRows`\uff08L1489\u20131524\uff09\u2014\u2014**\u4e00\u4e2a\u4ece\u672a\u8fdb\u8fc7\u4efb\u4f55\u6210\u672c\u6a21\u578b\u7684\u3001\u6bcf\u683c\u5bf9\u5168\u90e8\u67e5\u8be2\u70b9\u7684\u626b\u63cf\u5f0f**\uff0c\u5b83\u91cc\u9762\u8fd8\u6709\u4e00\u4e2a\u9010\u547d\u4e2d\u7684**\u6d6e\u70b9\u9664\u6cd5**

\u9010\u5b57\uff08\u4eca\u65e5\u4eb2\u8bfb\uff0c\u672c\u9879\u76ee\u9996\u6b21\uff09\uff1a
```cpp
L1490  int RadiusCellRows(a, u, epoch, int length, const int *bin, const int *width, const float cuts[3][16]) {
L1493      int found = 0;
L1494      for (int st=0; st<length; st+=u.slab) {          // \u2190 \u626b\u3010\u5168\u90e8\u67e5\u8be2\u70b9\u3011\uff0c\u6bcf slab 2048
L1496          int al = (len+63)&~63;
L1497          RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);      // \u2190 DMA \u8bfb\u67e5\u8be2\u70b9 a.y
L1498          for (int d=0; d<DD; ++d) {
L1499              if (bin[d])            CompareScalar(u.cut(2*d),   u.plane(d), cuts[d][bin[d]],   CMPMODE::LT, al);
L1500              if (bin[d]+1<width[d]) CompareScalar(u.cut(2*d+1), u.plane(d), cuts[d][bin[d]+1], CMPMODE::LT, al);
L1501          }                                              // \u2192 \u6700\u591a 2\u00b7DD = 4 \u6761 CompareScalar
L1502          PipeBarrier<PIPE_ALL>();
L1509          for (int w=0; w<(len+63)/64; ++w) {            // \u2190 \u2605 \u6807\u91cf\u63a9\u7801\u5408\u5e76\uff0clen/64 = 32 \u5b57
L1510              uint64_t bits = ~0ull;
L1511              for (int d=0; d<DD; ++d) {
L1512                  if (bin[d])            bits &= ~(uint64_t)u.cut(2*d).GetValue(w);     // UB \u6807\u91cf\u8bfb
L1513                  if (bin[d]+1<width[d]) bits &=  (uint64_t)u.cut(2*d+1).GetValue(w);   // UB \u6807\u91cf\u8bfb
L1514              }
L1515              words64.SetValue(w,(int64_t)bits);        // UB \u6807\u91cf\u5199
L1516          }
L1517          PipeBarrier<PIPE_ALL>();
L1519          GatherMask(u.hits, u.stride, words, true, (uint32_t)len, {1,1,0,0}, count);
L1520          PipeBarrier<PIPE_ALL>();
L1521          for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }
L1523      return found;
```

**\u4e09\u6761\u7ed3\u6784\u4e8b\u5b9e**

1. **\u8fd9\u662f\u4e00\u904d\u5bf9\u3010\u5168\u90e8 `m` \u4e2a\u67e5\u8be2\u70b9\u3011\u7684\u626b\u63cf\uff0c\u800c\u4e14\u662f\u6bcf\u4e2a\u683c\u4e00\u904d**\uff08`L1759`\uff1a`size = RadiusCellRows(...)`\uff0c\u5728 `for (cell=0; cell<nc; ++cell)` \u91cc\uff09\u3002
   c4\uff1a`nc = 80`\u3001\u6bcf\u6838 2 \u683c\u3001`m = 25 757`\uff08`epoch` \u53ea\u8f6c\u4e00\u8f6e\uff09\u3001`u.slab = 2048` \u21d2 **\u6bcf\u683c 13 \u4e2a slab\uff0c\u6bcf\u6838 26 \u4e2a slab \u904d\u5386**\uff0c\u6bcf\u4e2a slab \u90fd\u8981\u4e00\u6b21 `RadiusCellLoad` DMA\u3002
   \u62ff 643.9 \u67e5\u8be2/\u6838 \u644a \u21d2 \u7ea6 **0.04 \u4e2a slab/\\u67e5\u8be2**\uff0c\u8fd9\u4e00\u5c42\u5f88\u8f7b\u3002

2. **\u2605 L1509\u2013L1516 \u662f\u4e00\u4e2a\u3010\u6807\u91cf\u3011\u63a9\u7801\u5408\u5e76\u5faa\u73af\uff0c\u6bcf slab \u8dd1 `len/64 = 32` \u8f6e**\uff0c\u6bcf\u8f6e\u6700\u591a **`2\u00b7DD` \u6b21 UB \u6807\u91cf\u8bfb + 1 \u6b21 UB \u6807\u91cf\u5199**\uff08DD=2 \u4e14\u4e24\u4e2a `bin` \u90fd\u771f \u21d2 5 \u6b21\uff09\u3002
   \u21d2 \u6bcf slab **\u7ea6 160 \u6b21 UB \u6807\u91cf\u8bbf\u95ee**\uff1b\u6bcf\u683c 13 slab \u21d2 **\u7ea6 2 080 \u6b21**\uff1b\u6bcf\u6838 2 \u683c \u21d2 **\u7ea6 4 160 \u6b21**\uff1b\u9664 643.9 \u21d2 **\u7ea6 6.5 \u6b21/\u67e5\u8be2**\u3002
   \u6309 UB \u6807\u91cf 7.4 \u21d2 **\u7ea6 48 cycle/\u67e5\u8be2**\u3002\uff08\u4e0d\u5927\uff0c\u4f46\u4e5f\u4ece\u6765\u6ca1\u8ba1\u8fc7\u3002\uff09

3. **\u2605\u2605 L1521 \u662f\u4e00\u4e2a\u9010\u547d\u4e2d\u7684\u6807\u91cf\u5faa\u73af\uff0c\u91cc\u9762\u6709\u4e00\u4e2a\u3010\u6d6e\u70b9\u9664\u6cd5\u3011**\uff1a`u.hits.GetValue(j)/(4*DD)`\u3002
   `u.hits` \u662f float \u5f20\u91cf\uff0c`GetValue` \u8fd4\u56de `float` \u21d2 **`float / int` \u662f\u6d6e\u70b9\u9664**\uff0c\u7ed3\u679c\u518d\u9690\u5f0f\u622a\u65ad\u6210 `int64_t` \u53c2\u4e0e `st + ...`\uff0c\u6700\u540e `SetValue`\u3002
   **\u6bcf\u547d\u4e2d = 1 \u6b21 UB \u8bfb +\u4e00\u6b21\u6d6e\u70b9\u9664 + 1 \u6b21 UB \u5199 + \u4e00\u6b21\u6d6e\u2192\u6574\u8f6c\u6362\u3002**
   c4 \u91cf\uff1a`count` \u5728 80 \u4e2a\u683c\u4e0a\u62ff 2.26 \u500d\u91cd\u53e0\u644a \u2248 `2.26 \u00d7 m = 58 200` \u5904\u7406\uff0c/40 \u6838 /643.9 \u67e5\u8be2 \u21d2 **\u7ea6 2.25 \u6b21/\u67e5\u8be2**\u3002
   \u6309\uff08UB \u8bfb 7.4 + \u6d6e\u9664 \u7ea6 20~40 + UB \u5199 7.4 + \u8f6c\u6362\uff09\u4f30 \u21d2 **\u7ea6 90\u2013140 cycle/\u67e5\u8be2**\u3002

**\u21d2 `RadiusCellRows` \u5408\u8ba1\u4f30 `[UNVERIFIED]` \u7ea6 150\u2013200 cycle/\u67e5\u8be2\uff08\u5360 c4 \u673a\u8eab\u7684 9%\u201312%\uff09**\u3002
**\u8fd9\u4e0d\u662f 763 \u7684\u4e3b\u4eba\uff0c\u4f46\u5b83\u662f\u4e00\u4e2a\u3010\u4ece\u672a\u88ab\u547d\u540d\u3011\u7684\u6784\u4ef6**\uff0c\u800c\u4e14\u4e09\u4e2a\u6876\u5206\u89e3\u91cc\u6ca1\u6709\u5b83\u7684\u4f4d\u7f6e\uff1a
`wfloor` \u7684 `E`\uff087 \u6761 op\uff09\u3001`H`\uff08GM \u5199\uff09\u3001`O`\uff08UB \u8bfb + \u5c4f\u969c\uff09**\u4e09\u8005\u90fd\u4e0d\u5305\u542b `RadiusCellRows`**\u3002

**\u21d2 \u4e24\u4e2a\u53ef\u80fd\u7684\u4fee\u6b63\u65b9\u5411\uff08\u90fd\u9700\u8981\u5148\u628a\u4e0a\u9762\u7684\u91cf\u672c\u673a\u6570\u51fa\u6765\uff0c\u4e0d\u8bb8\u76f4\u63a5\u5efa\u5305\uff09**
- **L1521 \u7684\u6d6e\u9664\u53ef\u80fd\u662f\u514d\u8d39\u7684**\uff1a`4*DD` \u662f\u7f16\u8bd1\u671f\u5e38\u6570\uff08DD=2 \u21d2 8\uff09\uff0c\u4f46 `u.hits` \u662f **float** \u6240\u4ee5\u9664\u6cd5\u5728\u6d6e\u70b9\u7ba1\u91cc\u2014\u2014**\u9664\u975e\u628a `u.hits` \u6539\u6210 int32 \u5f20\u91cf\u3002** \u5982\u679c `GatherMask` \u7684`dst`\u80fd\u76f4\u63a5\u662f `int32`\uff0c\u90a3 L1521 \u5c31\u4ece\u6d6e\u9664\u53d8\u6210\u7f16\u8bd1\u671f\u5e38\u91cf\u7684\u79fb\u4f4d\u3002**\u8fd9\u4e00\u6761\u8981\u67e5 `GatherMask` \u7684\u53c2\u6570\u7c7b\u578b\u8868\uff08\u4e0a\u7f51\uff0c\u5b98\u65b9 API \u9875\uff09\u3002**
- `L1515` \u7684 `SetValue` \u4e0e `L1503` \u7684 `words` \u5171\u7528 `u.mask`\uff0c\u800c `u.mask` \u4e0e `L1543` \u7684 `u.mask` **\u662f\u540c\u4e00\u5757 UB** \u2014\u2014 \u4e24\u4e2a\u51fd\u6570\u4e0d\u4f1a\u540c\u65f6\u5728\u98de\uff0c\u6240\u4ee5\u6ca1\u6709\u51b2\u7a81\uff0c\u4f46**\u8fd9\u4e5f\u610f\u5473\u7740 `RadiusCellRows` \u7684\u4e2d\u95f4\u91cf\u4e0e `Exact` \u7684\u4e2d\u95f4\u91cf\u4e0d\u80fd\u901a\u8fc7 UB \u5e03\u5c40\u4f18\u5316\u4e92\u76f8\u907f\u8ba9\u3002**

**\u2605 \u8fd9\u4e2a\u53d1\u73b0\u7684\u65b9\u6cd5\u8bba\u4ef7\u503c\u9ad8\u4e8e\u6570\u503c**\uff1a**\u4e09\u6876\u5206\u89e3\u300c\u95ed\u73af\u5230 0.05%\u300d\u53ef\u4ee5\u5b8c\u5168\u6b63\u786e\uff0c\u800c\u540c\u65f6\u6574\u6574\u6f0f\u6389\u4e00\u4e2a\u51fd\u6570**\u3002
\u5b83\u4eec\u4e4b\u6240\u4ee5\u80fd\u95ed\u73af\uff0c\u662f\u56e0\u4e3a\u6876 `E` \u7684 640 \u662f\u53cd\u89e3\u51fa\u6765\u7684\u2014\u2014**\u53cd\u89e3\u4f1a\u81ea\u52a8\u5438\u6536\u6240\u6709\u6ca1\u88ab\u547d\u540d\u7684\u9879**\u3002\u4e00\u6982\u5ff5\u4e0a\u201c\u95ed\u73af\u201d\u7684\u5206\u89e3\uff0c\u5b83\u7684\u5206\u914d\u5bb9\u9519\u5ea6\u5c31\u662f\u5b83\u6ca1\u547d\u540d\u7684\u90e8\u5206\u3002
'''

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())
assert '\u00a758.8 ' not in txt
if not txt.endswith('\n'):
    txt += '\n'
txt += SEC
io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('FACTS.md %d -> %d B (+%d)  lines %d  CRLF=%d ctrl=%d md5=%s'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'),
         len(ctrl), hashlib.md5(raw).hexdigest().upper()))
