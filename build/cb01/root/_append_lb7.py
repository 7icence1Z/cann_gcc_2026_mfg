# -*- coding: utf-8 -*-
"""Append LEADER_BUDGET_1126.md §7 — CORRECTED T-packing model (retraction of the +0.45 claim)."""
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(ROOT, 'LEADER_BUDGET_1126.md')

txt = io.open(p, encoding='utf-8', newline='').read()

TAIL = '''

## 7 \u2605\u2605\u2605 \u8865\u8bfb `RadiusCellUB`\uff08L1422\u2013L1456\uff09 + \u4e00\u6b21\u81ea\u5df1\u62e6\u4e0b\u7684\u9519\u8bef\uff1a`T` \u94fa lane \u7684\u5929\u82b1\u677f\u662f **1.86\u00d7**\uff0c\u4e0d\u662f 3.96\u00d7

### 7.1 UB \u5e03\u5c40\u5b9e\u6d4b\uff08\u9010\u884c\u6838\u5bf9\uff0c\u5168\u90e8\u5b57\u8282\u504f\u79fb\uff09

| \u4e0b\u6807 | \u504f\u79fb\uff08B\uff09 | \u5143\u7d20\u6570 | \u5b57\u8282 | \u533a\u95f4\uff08B\uff09 | \u5907\u6ce8 |
|---|---|---|---|---|---|
| `stride` | 0 | 2 048 u32 | 8 192 | [0, 8 192) | |
| `serial` | 8 192 | 2 048 f | 8 192 | [8 192, 16 384) | |
| `plane(0/1/2)` | 16 384 + 8 192\u00b7d | 2 048 f | 8 192 | d=0 [16 384, 24 576)\u2026d=2 \u5230 40 960 | `i32`/`o0row`/`o1row` \u585e\u5728 `plane(0)` \u6b7b\u533a |
| `packed(0/1/2)` | 40 960 + 16 384\u00b7d | **4 096 f** | 16 384 | d=2 \u5230 90 112 | **\u5bb9\u91cf\u5c31\u5728\u8fd9** |
| `raw` | 106 496 | 6 144 f (`3\u00b7slab`) | 24 576 | [106 496, 131 072) | \u4e0e `dist`/`term` **\u91cd\u53e0** |
| `halves` | 131 072 | 6 144 half | 12 288 | [131 072, 143 360) | |
| **`dist`** | 106 496 | **4 096 f** | 16 384 | [106 496, 122 880) | |
| **`term`** | 122 880 | **4 096 f** | 16 384 | [122 880, 139 264) | |
| **`work`** | 139 264 | **4 096 f** | 16 384 | [139 264, 155 648) | \u4e0e `hits` \u540c\u5740 |
| `mask` / `cut(t)` | 155 648 / 156 160 | 512 B / 256 B\u00d74 | | \u5230 157 184 | |
| `rows` | 157 696 | 8 192 u16 | 16 384 | [157 696, 174 080) | |
| `ys` | 174 080 | 1 536 f (`3\u00b7512`) | 6 144 | [174 080, 180 224) | `ys[d*512+q]` |
| `counts` | 180 224 | 512 i32 | 2 048 | [180 224, 182 272) | |
| | | | **\u6548\u7528 182 272** | **\u5269 10 240** | `static_assert` L1455 |

\u21d2 `dist` / `term` / `work` / `packed(d)` \u56db\u4e2a\u90fd\u662f 4 096 float\u3002**\u8fd9\u5c31\u662f `T_max` \u7684\u771f\u6b63\u51fa\u5904**
\uff08`T_max = min(4, 4096 // al)`\uff0c`AGENTS \u00a70.7` 9(a)\uff09\u3002**\u5b83\u4e0d\u662f `2 028`\u3002**

### 7.2 \U0001F534 \u64a4\u56de\uff1a\u672c\u4eba\u672c\u8282\u7684\u7b2c\u4e00\u7a3f\u5199\u8fc7\u300c`al` \u53d6 2 \u7684\u5e42\u3001`T = 4` \u21d2 \u6bcf\u67e5\u8be2 129\u3001\u7701 382\u3001\u5747\u5206 +0.45\u300d\u2014\u2014**\u90a3\u4e2a\u7b97\u6cd5\u628a 7 \u6761 op \u5168\u5f53\u6210\u53ef\u6b96\u5bbd\u7684\uff0c\u9519\u4e86\u4e00\u534a\u3002**

\u7b2c\u4e00\u7a3f\u7684\u9519\u8bef\u5f62\u5f0f\uff1a\u6709\u4e00\u6761\u4ee3\u6570\u4e8b\u5b9e\u786e\u5b9e\u6210\u7acb\u2014\u2014
`T\u00b7al` \u8d85\u8fc7\u4ea4\u70b9\u540e\uff0c`p = 0.036\u00b7T\u00b7al`\uff0c\u6bcf\u67e5\u8be2 `7\u00b7p/T = 0.252\u00b7al`\uff0c**`T` \u786e\u5b9e\u6d88\u6389**\u3002
**\u4f46\u8fd9\u4e2a\u4ee3\u6570\u53ea\u5728\u300c7 \u6761 op \u5168\u90e8\u53ef\u4ee5\u5728 `T\u00b7al` \u5bbd\u5ea6\u4e0a\u6267\u884c\u300d\u65f6\u624d\u6709\u610f\u4e49\uff0c\u800c\u5b83\u4eec\u4e0d\u662f\u3002**

**\u4e3a\u4ec0\u4e48\u4e0d\u662f\uff1a**`RadiusCellExact` \u7684 7 \u6761\u91cc\u6709 `DD = 2` \u6761\u662f

```cpp
L1534/1537   Adds(u.term, u.plane(d), -qx_or_qy, al);     // \u51cf\u6570\u662f\u4e00\u4e2a\u6807\u91cf\uff0c\u6bcf\u67e5\u8be2\u4e0d\u540c
```

`Adds` \u7684\u7b2c\u4e8c\u4e2a\u6e90\u662f**\u4e00\u4e2a\u6807\u91cf**\u3002\u8981\u8ba9 `T` \u6761\u67e5\u8be2\u5728\u4e00\u6761 op \u91cc\u5404\u81ea\u51cf\u81ea\u5df1\u7684 `q_d`\uff0c
\u5fc5\u987b\u6362\u6210 `Sub(term, plane_T, packed_d_T, T\u00b7al)`\uff0c\u800c `packed_d_T[t\u00b7al + i] = q_d(t)` \u4e0d\u662f\u4e00\u4e2a\u6807\u91cf\u5e7f\u64ad\uff0c
**\u5fc5\u987b\u7528 `T` \u6b21 `Duplicate`\uff08\u6bcf\u6b21\u5bbd\u5ea6 `al`\uff09\u9010\u4e2a\u67e5\u8be2\u5199\u5165\u5b50\u533a\u95f4\u3002**

\u21d2 **\u56fa\u5b9a\u6210\u672c `DD \u00d7 73 = 146`\uff0c\u4e0d\u53ef\u644a\u8584\u3002**

\u90a3 7 \u6761\u91cc\u771f\u6b63\u53ef\u644a\u8584\u7684\u53ea\u6709 `Mul`\u00d72 + `Add` + `CompareScalar` + `GatherMask` = **5 \u6761**\u3002

### 7.3 \u4fee\u6b63\u540e\u7684\u6a21\u578b\uff08\u4e24\u6761\u72ec\u7acb\u8def\u5f84\u5f97\u5230\u540c\u4e00\u4e2a\u6570\uff09

```
\u6bcf\u67e5\u8be2\u4ef7 = DD\u00b773  +  5 \u00d7 price(T\u00b7al) / T          \uff08al = 512, DD = 2\uff09
```

| `T` | `T\u00b7al` | `price` | \u53ef\u644a\u8584\u9879 | \u56fa\u5b9a\u9879 | **\u6bcf\u67e5\u8be2** | \u76f8\u5bf9 511 |
|---|---|---|---|---|---|---|
| 1 | 512 | 73 | 365 | 146 | **511** | 1.00\u00d7 |
| 2 | 1 024 | 73 | 182.5 | 146 | **328.5** | 1.56\u00d7 |
| 3 | 1 536 | 73 | 121.7 | 146 | **267.7** | 1.91\u00d7 |
| **4** | 2 048 | 73.7 | 92.1 | 146 | **238.1** | **2.15\u00d7** |
| 6 | 3 072 | 110.6 | 92.1 | 146 | **238.1** | 2.15\u00d7\uff08\u5c01\u9876\uff09 |
| \u221e | \u2014 | \u2014 | 0.252\u00b7512 = 129 | 146 | **275** | 1.86\u00d7 |

\u26a0\ufe0f `T = 4` \u6bd4 `T \u2192 \u221e` \u8fd8\u597d\uff0c\u56e0\u4e3a `price` \u6709 **73 \u7684\u5e95**\uff1a`al` \u5c0f\u65f6\u53cd\u800c\u5360\u4fbf\u5b9c\u3002
**\u21d2 \u6700\u4f18 `T = 4`\uff1a\u6bcf\u67e5\u8be2 238.1\uff0c\u7701 `511 \u2212 238 = 273`\uff0c\u5bf9\u5e94\u5355\u683c\u5206 +2.2 \u00b7 \u5747\u5206 +0.27\u3002**

**\u72ec\u7acb\u6821\u5bf9\uff1a`altarch` \u4ece\u53e6\u4e00\u6761\u8def\uff08op \u6570\u4e0b\u754c `3 + 4/T`\uff09\u5f97\u5230\u540c\u4e00\u4e2a\u7ed3\u8bba\u2014\u2014
`T=4` \u21d2 292 cycle\uff0c`T\u2192\u221e` \u21d2 219\uff0c\u4e14\u5b83\u7528\u5b8c\u6574\u7684\u5206\u6570\u94fe\u7b97\u51fa `+0.14 / +0.199`\u3002
\u4e24\u6761\u8def\u7684\u7ed3\u679c\u5728 `1.9~2.1\u00d7` \u4e0a\u4e00\u81f4 \u21d2 **`q-vs` \u7684 +0.20 \u5c31\u662f\u6570\u5b66\u4e0a\u9650\uff0c\u6ca1\u6709\u88ab\u4f4e\u4f30\u3002**\u672c\u4eba\u7b2c\u4e00\u7a3f\u7684 +0.45 \u662f\u9519\u7684\u3002**

### 7.4 \u4f46 7.2 \u90a3\u4e2a\u53d1\u73b0\u672c\u8eab\u4ecd\u7136\u6709\u4ef7\u503c\uff1a\u5b83\u628a `T` \u4ece\u300c\u6570\u5b66\u4e0a\u503c 3 \u500d\u300d\u62c9\u56de\u5230\u300c\u5de5\u7a0b\u4e0a\u503c 2 \u500d\u300d\uff0c\u5e76\u4e14\u7ed9\u51fa\u4e86\u4e00\u4e2a\u786c\u4e0b\u754c

`\u56fa\u5b9a\u9879 = DD \u00d7 73`\uff08\u6e90\u4e91 `Duplicate`\uff09\u8fd9\u4e00\u9879\u662f**\u4e0d\u53ef\u5220\u7684**\uff1a\u53ea\u8981\u6bcf\u6761\u67e5\u8be2\u6709\u81ea\u5df1\u7684\u5750\u6807\uff0c\u5c31\u8981\u628a\u5b83\u5e7f\u64ad\u5230 `al` \u4e2a lane \u4e0a\u3002
\u21d2 **`RadiusCellExact` \u7684\u4e0b\u754c = `2 \u00d7 73 = 146`\uff08D=2\uff09/ `3 \u00d7 73 = 219`\uff08D=3\uff09\u3002**
\u21d2 c4 \u7684 511 \u91cc\uff0c**146 \u662f\u7269\u7406\u5e95\u3001365 \u662f\u53ef\u62ff\u7684**\uff08T=4 \u62ff\u8d70 273\uff0c\u5269 92\uff09\u3002

**\u21d2 \u5bf9 `\u00a72.1` \u7684\u4fee\u6b63\uff1a**\u7b2c\u4e00\u7a3f\u8bf4\u300c`T = 3` \u514d\u8d39\u21d2 170.3\u300d\u2014\u2014\u53ea\u5bf9\u53ef\u644a\u8584\u90a3 5 \u6761\u6210\u7acb\uff0c\u52a0\u4e0a\u56fa\u5b9a 146 \u540e\u662f **267.7**\u3002
\u7ed3\u8bba\u65b9\u5411\u4e0d\u53d8\uff08\u4ecd\u7136\u503c\u5f97\u505a\uff09\uff0c\u4f46**\u4e0d\u8db3\u4ee5\u5355\u72ec\u53d1\u4e00\u70ae**\uff08+0.27 < +0.5 \u95e8\uff09\u3002

### 7.5 \u65b0\u589e\u4e00\u6761\u786c\u7ea6\u675f\uff1a`packed(d)` \u7684\u5bb9\u91cf\u5bf9 `T` \u662f\u771f\u9650\u5236\uff0c\u5bf9 `al` \u4e5f\u662f

`packed(d)` cap = 4 096 float\u3002`T=4`\u3001`al=512` \u21d2 \u9700 `2 048` \u2713\u3002
\u4f46 `T=4`\u3001`al=1 024`\uff08c4 \u683c\u5185 `used` \u6700\u5927 1 320 \u7684\u90a3\u51e0\u683c\uff09\u21d2 \u9700 `4 096` = **\u6070\u597d\u7206\u6ee1**\u3002
\u21d2 **`T` \u4e0d\u80fd\u4e00\u5200\u5207\u53d6 4\uff1b\u5fc5\u987b\u6309 `al` \u9010\u683c\u9009 `T = min(4, 4096 // al)`\u3002**
'''

assert '\u00a77.1 ' not in txt, 'already appended'
txt = txt.rstrip('\n') + TAIL
io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
print('LEADER_BUDGET_1126.md -> %d B, lines %d, CRLF=%d' % (len(raw), raw.count(b'\n'), raw.count(b'\r\n')))
