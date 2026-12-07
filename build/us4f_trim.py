# -*- coding: utf-8 -*-
"""us4f_trim.py: 把 us4_floor_REPORT.md 压到 <=140 行（只动排版，不动数字与结论）。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\us4_floor_REPORT.md'
t = io.open(P, encoding='utf-8', newline='').read()

# 1) c2 tbest 脚注：4 行 -> 2 行
old = ("> \u26a0\ufe0f c2 \u7684 `tbest` \u6709\u4e24\u5957\u6570\uff1a`4.460`\uff08\u672c\u8f6e lead \u7ed9\u7684\uff09\u4e0e **`4.527`**\uff08`AGENTS.md` \u00a70.1 \u56db\u683c\u8868\uff09\u3002\n"
       "> \u7528 `4.527` \u21d2 \u6bd4\u503c 1.5229 \u2192 ln 0.4206 \u2192 1.0373 \u2192 2.0373 \u2192 **49.08**\uff08\u6bd4\u4e0a\u8868\u7684 48.21 \u9ad8 0.87 \u5355\u683c\u5206 = +0.11 \u5747\u5206\uff09\u3002\n"
       "> **\u62a5\u8d26\u524d\u7528 `build\\_read_shot.py` \u5f53\u573a\u90a3\u5957**\uff0c\u522b\u6284\u4efb\u4f55\u6587\u6863\u3002\n"
       "> \u53e6\uff1a`AGENTS.md` \u00a70.1 \u5df2\u72ec\u7acb\u5f97\u51fa\u540c\u5411\u7ed3\u8bba \u2014\u2014\u300c`tbest` \u56db\u683c\u5168\u90e8 \u2265 3.547 \u21d2 \u522b\u4eba\u53ea\u662f\u53d1\u5c04\u4fbf\u5b9c\uff0c\u673a\u8eab\u662f 1.583 / 0.980 / 1.650 / 1.113 \u00b5s\u300d\uff0c\n"
       "> \u4e0e\u672c\u8282 \u00a76 \u7684\u300c\u4e0d\u8981\u62ff 3.1~3.5 \u5f53 \u00b5s \u56db\u683c\u7684\u76ee\u6807\u300d\u4e00\u81f4\u3002\n")
new = ("> \u26a0\ufe0f c2 \u7684 `tbest` \u6709\u4e24\u5957\uff1a`4.460`\uff08lead \u7ed9\uff09\u4e0e **`4.527`**\uff08`AGENTS.md` \u00a70.1\uff09\u2014\u2014\u7528\u540e\u8005 c2 = **49.08**\uff08+0.11 \u5747\u5206\uff09\uff1b\u62a5\u8d26\u7528 `_read_shot.py` \u5f53\u573a\u90a3\u5957\u3002\n"
       "> \u53e6\uff1a`AGENTS.md` \u00a70.1 \u5df2\u72ec\u7acb\u5f97\u51fa\u540c\u5411\u7ed3\u8bba\uff1a`tbest` \u56db\u683c\u5168 \u2265 3.547 \u21d2 \u522b\u4eba\u673a\u8eab\u53ea\u6709 1.583/0.980/1.650/1.113 \u00b5s\uff0c\u4e0e \u00a76 \u4e00\u81f4\u3002\n")
assert old in t
t = t.replace(old, new)

# 2) 台账块压缩
i = t.index('\n## 11. ')
head = t[:i]
app = u"""
## 11. \u53f0\u8d26\uff08\u9010\u53d1\u539f\u59cb\u8bfb\u6570\u89c1 `build\\_us4_ledger.md`\uff09

```
\u53d8\u4f53  \u4e2d\u4f4d\u6570 (us)\uff08\u6bcf\u70b9\u5355\u6b21 msprof --launch-count 5 --warm-up 3\uff09
A   B1 3.92 / B4 3.48 / B8 3.70 / B12 4.06 / B16 4.34 / B20 4.84\uff08\u590d\u6d4b 4.68 / 4.82\uff09
B   B20 5.44
C   B20 7.10
D   B20 7.82\uff08\u590d\u6d4b 7.96\uff09/ B19 7.94 / \u539a\u8def\u5f84 n=8192 15.52\uff08\u540c\u5f62 A 4.64\uff09
D \u626b\u63cf  B2 42.74 / B3 31.08 / B4 23.70 / B5 12.12 / B6 10.68 / B8 9.40 / B10 8.66 / B12 8.26 / B16 7.58
MIN \uff08.o 12 392 B\uff09  B1 4.44 / B4 3.68 / B20 4.90
NOTIL  B1 3.88 / B20 4.14
DEAD\uff08\u6b7b\u7801\u672a\u5165\u4ea7\u7269\uff09 B20 4.06      COLD\uff08--warm-up 0\uff09 NO_DATA
```
"""
t = head + app
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('LINES=%d' % t.count('\n'))
