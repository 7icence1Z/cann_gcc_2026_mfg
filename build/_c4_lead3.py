# -*- coding: utf-8 -*-
import io

p = r'build\research\speed2\c4.md'
s = io.open(p, encoding='utf-8', newline='').read()

kV = '\u4e3a\u4ec0\u4e48\u4e0d\u5148\u6253 c3'
i = s.find(kV)
if i < 0:
    print('MISS key')
else:
    j = s.find('\n', i)
    new = """**\u4e3a\u4ec0\u4e48"\u95f8\u95e8 `DD==2 && kk>=64`"\u6bd4"\u53ea\u5f00 c4"\u503c\u94b1 7 \u500d\uff08lead \u7b97\u7684\u8d26\uff0c\u6211\u590d\u6838\u8fc7\uff09**\uff1a

| \u683c | \u73b0\u503c \u00b5s | `t/tbest` | \u73b0\u5206 | 1.37\u00d7 \u540e | \u65b0\u5206 | **\u0394** |
|---|---|---|---|---|---|---|
| **c3**\uff08fp16 D=2 K\u226564\uff09 | 92.935 | **1.842** | 39.9 | 67.8 | **57.8** | **+17.9** |
| c4\uff08fp32 D=2 K\u226564\uff09 | 1572.428 | 7.049 | 17.2 | 1147.8 | 19.8 | +2.6 |
| c6\uff08D=2 K<64\uff09 | 592.768 | 5.259 | 19.6 | 432.7 | 23.2 | +3.6 |
| c5\uff08fp16 D=3 K\u226564\uff0c1.82\u00d7\uff09 | 1024.237 | 8.159 | 16.2 | 562.8 | 21.3 | +5.1 |

\u21d2 **c3 \u4e00\u683c\u7684 +17.9 \u5c31\u80fd\u8ba9\u5747\u5206\u6da8 +2.24\uff0c\u662f c4 \u7684 7 \u500d** \u2014\u2014 \u56e0\u4e3a c3 \u7684 `t/tbest` \u53ea\u6709 1.84\uff0c**`ln` \u66f2\u7ebf\u5728\u90a3\u91cc\u6700\u9661**\u3002
\u21d2 \u6240\u4ee5\u9996\u53d1\u95f8\u95e8**\u4e0d\u8bb8\u5e26 `!FP16`**\uff1ac3 \u4e0e c4 \u90fd\u662f `D=2`\u3001\u57fa\u7ebf\u540c\u4e3a 7 \u6761\u6307\u4ee4\u3001fp16 \u53ea\u5728**\u5757\u5916**\u591a\u4e00\u6b21 `Cast`\uff08\u5b9e\u6d4b \u22640.24%\uff0cc1 vs c7 \u53ea\u5dee 0.287 \u00b5s\uff09\u21d2 **\u540c\u4e00\u5957\u6253\u5305\u4ee3\u7801\u3001\u540c\u4e00\u53d1\u547d\u4e2d c3 + c4**\uff0c\u9884\u671f\u5747\u5206 **+2.56**\u3002
\u21d2 c5 \u8981\u53e6\u52a0 `DD==3`\uff08\u7b2c 2 \u53d1\uff0c\u96f6\u65b0\u4ee3\u7801\uff09\u3001c6 \u8981\u677e `kk` \u95f8\uff08\u7b2c 3 \u53d1\uff09\u2014\u2014 **\u90fd\u4e0d\u662f\u540c\u4e00\u53d1\u7684\u4e8b**\u3002"""
    s = s[:i] + new + s[j:]
    print('replaced line')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
