# -*- coding: utf-8 -*-
"""Append FACTS.md §61 (corrected c4 account) and fix the two stale 5.0 lane/cycle citations."""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'FACTS.md')

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read()).bit_length() and len(open(p, 'rb').read())

# ---- in-place fix 1: L4503 style stale 5.0 lane/cycle row -------------------
OLD1 = '| `Gather` \u590d\u5236 | \u274c **5.0 lane/cycle** \u21d2 2048 lane \u8981 410 cycle\uff0c\u66f4\u5dee |'
NEW1 = ('| `Gather` \u590d\u5236 | \u274c **1.19 cycle/lane**\uff08\u00a749.1 \u5df2\u7528\u4e00\u624b\u6587\u6863\u9489\u6b7b\uff1b\u65e7\u5199\u7684\u300c5.0 lane/cycle\u300d**\u662f\u9519\u7684**\uff09'
        '\u21d2 2048 lane \u8981 **2 437** cycle\uff08\u4e0d\u662f 410\uff09\uff0c\u6bd4 `Duplicate` \u66f4\u5dee\u4e00\u4e2a\u6570\u91cf\u7ea7 |')
assert txt.count(OLD1) == 1, 'fix1 count=%d' % txt.count(OLD1)
txt = txt.replace(OLD1, NEW1, 1)

# ---- in-place fix 2: §59.2's 286 uses the abrogated price ------------------
OLD2 = '\u6b8b\u5dee\u53ef\u6307\u8ba4\u90e8\u5206\uff1a\u89e3\u4ea4\u9519 `Gather`\u00d73\uff08L1476\uff0c5.0 lane/cycle\uff09\u2248 286\uff1b'
NEW2 = ('\u6b8b\u5dee\u53ef\u6307\u8ba4\u90e8\u5206\uff1a\u89e3\u4ea4\u9519 `Gather`\u00d73\uff08L1476\uff09\u2248 **286 \U0001f534 \u8fd9\u4e2a\u6570\u7528\u7684\u662f\u4f5c\u5e9f\u4ef7 `5.0 lane/cycle`\uff0c\u5fc5\u987b\u91cd\u7b97**'
        '\uff08\u6b63\u786e\u516c\u5f0f = `\u00b7DD \u00d7 len \u00d7 1.19`\uff0c\u89c1 `\u00a761.2`\uff09\uff1b')
assert txt.count(OLD2) == 1, 'fix2 count=%d' % txt.count(OLD2)
txt = txt.replace(OLD2, NEW2, 1)

# ---- append §61 ------------------------------------------------------------
TAIL = '''

## \u00a761 2026-11-26 07:4x\u2014\u2014**c4 \u7684\u8d26\u91cd\u5efa\uff1a\u6b8b\u5dee\u4ece 505~633 \u964d\u5230 \u2248256\uff0c\u800c\u65b0\u70b9\u540d\u7684\u4e24\u9879\u5168\u662f\u540c\u4e00\u4ef6\u4e8b**

> \u672c\u8282\u4e0d\u662f\u4efb\u4f55 agent \u7684\u8f6c\u8ff0\u3002\u6e90\u7801\u4f4d\u7f6e\u5168\u90e8\u7ed9\u51fa\uff0c\u53ef\u5f53\u573a\u590d\u6838\u3002
> \u524d\u63d0\uff1a\u57fa\u51c6 = `v940-c2vec`\uff0cc4 `584.988` \u00b5s\uff08\u5224\u9898 `585.741`\uff09\uff0c`n \u2248 20 032`\u3001`m = 25 757`\u3001`nc = 80`\u3001`u.slab = 2 048`\u3001`blockDim = 40`\u3002
> \u5168\u683c\u9884\u7b97 = `585.741e-6 \u00d7 1.803e9 \u00d7 40 = ` **42.24 M cycle**\uff1b\u9664 `m` \u5f97\u6bcf\u67e5\u8be2 **1 639.7 cycle**\u3002

### \u00a761.1 \u91cd\u5efa\u540e\u7684\u9010\u9879\u8868

| \u9879 | \u65e7\u53e3\u5f84 | **\u672c\u8282\u91cd\u5efa** | \u4f9d\u636e |
|---|---|---|---|
| \u5757\u2460 \u524d\u5bfc\uff08`RadiusCellGroup` L1621\u2013L1632\uff09 | 146 | **175.6** | `RadiusLoadPoint` = `\u00b7DD` \u6b21 GM \u6807\u91cf\u8bfb = `2\u00d773`\uff1b`rows.GetValue` 7.4\uff1b`ys.SetValue`\u00d72 = 14.8\uff1b`counts.SetValue` 7.4 |
| \u5757\u2461 \u70b9\u626b\u63cf\uff08L1634\u2013L1681\uff0c\u6bcf\u683c 10 slab\uff09 | **57** | **176.6** | \u89c1 \u00a761.2\uff1a\u65e7\u503c\u7528\u4e86\u4f5c\u5e9f\u7684 `5.0 lane/cycle` |
| \u5757\u2462 `RadiusCellExact` 7 op\uff08L1526\u2013L1549\uff09 | 511 | **511** | `7 \u00d7 73`\uff0c`al = 640 < 2027.8` \u21d2 \u4ef7\u6052 73 |
| \u5757\u2462 \u9010\u547d\u4e2d GM \u5b58 | 49 | **49** | `v835` \u76f4\u63a5 2.67% |
| \u5757\u2463 \u5faa\u73af\u63a7\u5236 | 108 | **108** | `[UNVERIFIED]` 4 cycle/iter |
| **\u5757\u2464 `RadiusCellRows`\uff08L1489\u2013L1524\uff09** | 87~208 | **356.8** | \u89c1 \u00a761.3 |
| **\u5408\u8ba1** | 1 007~1 128 | **1 377.0** | |
| **\u5bf9 1 639.7 \u7684\u6b8b\u5dee** | 505~633 | **262.7\uff0816.0%\uff09** | |

**\u21d2 \u6b8b\u5dee\u4ece 505~633\uff0829%\uff09\u964d\u5230 \u2248263\uff0816%\uff09\uff0c\u800c\u4e14\u4e24\u4e2a\u6700\u5927\u7684\u65b0\u9879\uff08\u5757\u2461 176.6 + \u5757\u2464 356.8 = **533.4**\uff09\u662f\u540c\u4e00\u4ef6\u4e8b\u3002**

### \u00a761.2 `Gather` \u4ef7\u7684\u6b67\u8def\u5df2\u7ecf\u5b9a\u6b7b\uff0c\u4f46\u4e24\u5904\u5f15\u7528\u6ca1\u6539\u8fc7\u6765\u2014\u2014\u800c\u5b83\u4eec\u90fd\u5728\u7b97 `RadiusCellLoad`

`FACTS \u00a749.1`\uff08L3862\uff09\u5df2\u7528\u4e00\u624b\u6587\u6863\u9489\u6b7b\uff1a**`Gather` = 1.19 cycle/\u5143\u7d20**\uff1b
\u300c5 el/cycle\u300d\uff08= 1/5 cycle/\u5143\u7d20\uff09**\u662f\u9519\u7684**\uff0c\u5dee **6\u00d7**\u3002\u4f46\u4e24\u5904\u8fd8\u5728\u7528 5.0\uff1a

| \u4f4d\u7f6e | \u65e7\u6587 | \u5904\u7406 |
|---|---|---|
| `\u00a756.7` \u7684\u5bf9\u6bd4\u8868\uff08\u539f L4503\uff09 | \u300c`Gather` \u590d\u5236 \u274c 5.0 lane/cycle \u21d2 2048 lane \u8981 410 cycle\u300d | **\u5df2\u5c31\u5730\u6539\u6b63**\uff1a2048 lane \u771f\u503c **2 437** cycle\u3002\u7ed3\u8bba\uff08\u4e0d\u53ef\u7528\uff09\u4e0d\u53d8\uff0c\u53ea\u662f\u66f4\u5dee |
| `\u00a759.2` \u7684 c5 \u6b8b\u5dee\u5206\u89e3\uff08\u539f L5020\uff09 | \u300c\u89e3\u4ea4\u9519 `Gather`\u00d73 \u2248 286\u300d | **\u5df2\u52a0\u6807\u8bb0**\uff1a\u5fc5\u987b\u91cd\u7b97\uff0c\u6b63\u786e\u516c\u5f0f = `\u00b7DD \u00d7 len \u00d7 1.19` |

**\u4e3a\u4ec0\u4e48\u5f71\u54cd\u8fd9\u4e48\u5927 \u2014\u2014 `RadiusCellLoad` \u5c31\u662f\u7528 `Gather` \u505a\u89e3\u4ea4\u9519\u7684\uff0c\u800c\u5b83\u88ab\u8c03\u7528\u7684\u6b21\u6570\u662f O(nc) \u7684\uff1a**

```cpp
// L1497\uff08RadiusCellRows \u5185\uff09\u2014\u2014 \u8bfb\u300c\u67e5\u8be2\u70b9\u300d a.y
RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);
// L1637\uff08RadiusCellGroup \u5185\uff09\u2014\u2014 \u8bfb\u300c\u70b9\u96c6\u300d a.x
RadiusCellLoad<DD,FP16>(u,a.x,st,len);
```

\u6bcf\u6b21 `RadiusCellLoad` = `DD` \u6b21 `Gather`\uff0c\u6bcf\u6b21 `Gather("len=2048")` = `2 048 \u00d7 1.19 = ` **2 437 cycle**\u3002
\u6240\u4ee5 D=2 \u65f6\u6bcf\u6b21 `RadiusCellLoad` = **4 874 cycle**\uff08\u65e7\u53e3\u5f84\u7684\u300c820\u300d\u4f4e\u4e86 **5.9\u00d7**\uff09\u3002

**\u5757\u2461 \u7684\u6b63\u786e\u4ef7**\uff08\u6bcf slab\uff09\uff1a`4 874`\uff08Load\uff09`+ 11 op \u00d7 73.7 = 811`\uff08clamp \u5f62\u5f0f L1642\u2013L1655\uff1aD=2 \u4e3a 9 \u6761\u7b97\u672f + `Adds` + `CompareScalar`\uff09`+ 3 \u00d7 GatherMask`
`+ 9 \u9053 PIPE_V + 1 \u9053 PIPE_ALL \u2248 10` \u21d2 **\u2248 5 690/slab**\u3002
\u6bcf\u683c 10 slab\u3001\u6bcf\u6838 2 \u683c\u3001\u5171 40 \u6838\uff1a`800 \u00d7 5 690 / 25 757 = ` **176.7 cycle/\u67e5\u8be2**\u3002

### \u00a761.3 `RadiusCellRows` = 356.8 cycle/\u67e5\u8be2\uff08\u8981\u540c\u65f6\u5199\u4e24\u4e2a\u5206\u6bcd\uff09

`RadiusCellRows` \u88ab `RadiusQueryCells` L1759 \u8c03\u7528\u65f6\u4f20\u7684\u662f `length = a.m`\uff08c4 `m = 25 757 < 65 536` \u21d2 `epoch` \u53ea\u8dd1 1 \u8f6e\uff09\uff0c
\u800c**\u5b83\u5728 `for (cell)` \u5faa\u73af\u91cc\u9762** \u21d2 \u6bcf\u6761 cell \u90fd\u628a\u5168\u90e8 `m` \u6761\u67e5\u8be2\u6574\u626b\u4e00\u904d\uff1a

```
\u6bcf cell slab \u6570 = ceil(25 757 / 2 048) = 13
\u5168\u683c slab \u8f7d\u5165\u6b21\u6570 = 80 cell \u00d7 13 = 1 040
\u53bb\u91cd\u540e\u53ea\u9700 13 \u21d2 \u5197\u4f59 80\u00d7
\u6bcf slab \u5168\u4ef7 \u2248 4 874 (Load) + 295 (4\u00d7CompareScalar@al=2048) + 1 184 (SWAR \u63a9\u7801\u5408\u5e76 32 \u5b57\u00d75\u00d77.4)
        + 73 (GatherMask \u4e0b\u754c) + 2 412 (\u9010\u547d\u4e2d SetValue/GetValue) + 2 \u2248 8 840
\u5168\u683c = 1 040 \u00d7 8 840 = 9.19 M cycle \u00f7 25 757 \u6761\u67e5\u8be2 = 356.8 cycle/\u67e5\u8be2
```

> **\u2605 \u5206\u6bcd\u5fc5\u987b\u540c\u65f6\u51fa\u73b0\u300c\u51e0\u6761\u67e5\u8be2\u300d\u4e0e\u300c\u51e0\u6b21 cell \u8bbf\u95ee\u300d**\u2014\u2014\u5206\u5b50\u91cc\u542b `80 cell \u00d7 13 slab`\u3002
> \u65e7\u4f30\u503c 87~208 \u4f4e\u4e86 1.7~4\u00d7\uff0c\u539f\u56e0\u662f\u6309 10 slab \u7b97\u3001\u4e14\u6ca1\u4e58 `nc`\u3002\u8fd9\u6b63\u662f `AGENTS \u00a70.7`(e) \u90a3\u6761\u7eaa\u5f8b\u3002

### \u00a761.4 \u2605\u2605\u2605 \u4e24\u4e2a\u6700\u5927\u9879\u662f\u540c\u4e00\u4ef6\u4e8b\uff1a**\u540c\u4e00\u6279\u5750\u6807\u88ab\u8bfb\u4e86 80 \u904d\uff0c\u5360\u5168\u683c 21.3%**

| \u8bfb\u7684\u662f\u8c01 | \u8c03\u7528\u70b9 | slab \u6b21\u6570 | `Gather` cycle | \u53bb\u91cd\u540e\u5e94\u6709 |
|---|---|---|---|---|
| \u67e5\u8be2\u70b9\u5750\u6807 `a.y` | L1497\uff08`Rows`\uff09 | `80 \u00d7 13 = 1 040` | **5.07 M** | 13 |
| \u70b9\u96c6\u5750\u6807 `a.x` | L1637\uff08`Group`\uff09 | `80 \u00d7 10 = 800` | **3.90 M** | 10 |
| \u5408\u8ba1 | | **1 840** | **8.97 M** | **23** |

**`8.97 M \u00f7 42.24 M = 21.3%`\u3002\u6ca1\u6709\u4efb\u4f55\u7b97\u672f\u5728\u91cc\u9762\u2014\u2014\u7eaf\u7cb9\u662f\u628a\u540c\u4e00\u6279\u5750\u6807\u91cd\u590d\u8bfb\u4e86 `nc = 80` \u904d\u3002**

\uff08\u5df2\u77e5\u4f46\u4e0d\u53ef\u5e76\uff1a`\u00a760.3` \u6307\u51fa\u4e24\u5904 `Gather` \u8bfb\u7684\u662f\u540c\u4e00\u6279\u70b9\uff0c57% \u91cd\u590d\uff1b\u4f46 `size` \u5fc5\u987b\u5148\u4e8e `Group` \u5faa\u73af\u77e5\u9053 \u21d2 \u5408\u5e76\u4f1a\u6539\u53d8\u626b\u63cf\u987a\u5e8f\u3002
**\u672c\u8282\u4e0d\u63d0\u51fa\u6362\u987a\u5e8f\uff0c\u53ea\u70b9\u540d\u91cf\u7ea7\u3002**\uff09

### \u00a761.5 \u2605\u2605\u2605 `nc` \u8fd9\u4e2a\u65cb\u94ae\u4e5f\u662f\u5c01\u6b7b\u7684\uff0c\u800c\u4e14\u5c01\u6b7b\u5b83\u7684\u662f `u.packet`

`nc = (a.n > 32768) ? 40 : 80`\uff08L1701\uff09\u3002c4 `n \u2248 20 032` \u21d2 `nc = 80`\u3002\u4e09\u4e2a\u65b9\u5411\u90fd\u8bd5\u4e00\u904d\uff1a

| \u6539\u6cd5 | `used` \u4f30 | `al` | `Exact` 7 op \u7684\u4ef7 | `Rows` \u4ef7 | \u51c0 |
|---|---|---|---|---|---|
| `nc = 80`\uff08\u73b0\u72b6\uff09 | \u6700\u5927 1 320 | 640 | `7\u00d773 = 511` | 356.8 | \u57fa\u51c6 |
| `nc = 160` | \u2248316 | 320 | **`7\u00d773 = 511`**\uff08\u4e0d\u53d8\uff01\uff09 | **713.6** | **\u2248\u2212357** |
| `nc = 40` | \u22482 640 | 2 688 | `7\u00d70.036\u00d72 688 = 677` | 178.4 | \u2014\uff08\u4f46\u89c1\u4e0b\uff09 |
| `nc = 20` | \u22485 280 | 5 312 | `7\u00d70.036\u00d75 312 = 1 339` | 89.2 | \u2212\uff08\u2212700\uff09 |

**\u5173\u952e\uff1a\u5728 `max(73, 0.036\u00b7al)` \u4e0b\uff0c`used` \u4ece 630 \u538b\u5230 63\u3001`al` \u4ece 640 \u538b\u5230 128\uff0c`Exact` \u7684\u4ef7\u4e00\u5206\u4e0d\u964d\u3002**
\u6240\u4ee5\u300c\u628a\u683c\u5207\u7ec6\u300d\u5728 `al < 2 027.8` \u8fd9\u4e00\u4fa7**\u5b8c\u5168\u4e0d\u4ea7\u751f\u6536\u76ca**\uff0c\u53ea\u4ea7\u751f `Rows` \u7684\u7ebf\u6027\u4ee3\u4ef7\u3002

\u800c `nc = 40` \u4e0d\u80fd\u7528\u7684\u771f\u6b63\u539f\u56e0\u4e0d\u662f\u4ef7\uff0c\u662f**\u5bb9\u91cf**\uff1a\u73b0\u5728 `used`\u6700\u5927 1 320 < `u.packet = 2 048`\uff0c**\u8fd9\u6b63\u662f `F = 1`\u3001`RadiusCellExact` \u6bcf\u683c\u53ea\u8c03\u4e00\u6b21\u7684\u8bc1\u660e**\uff08\u00a760.1\u3002
`nc` \u51cf\u534a \u21d2 `used` \u7834 2 048 \u21d2 \u8d70 L1677 \u7684\u591a\u6b21 flush \u8def\u5f84 \u21d2 `Exact` \u7ffb\u500d \u21d2 **\u51c0\u8d1f**\u3002

**\u21d2 `nc = 80` \u662f\u88ab `u.packet = 2 048` \u9489\u4f4f\u7684\uff0c\u4e0d\u662f\u88ab\u6210\u672c\u6a21\u578b\u9009\u51fa\u6765\u7684\u3002**\u8fd9\u4e0e `\u00a759.4`\u300cc5 \u7684 `al = 2 112` \u662f `packet` \u4ea7\u7269\u540c\u4e00\u4e2a\u673a\u5236\u3002

### \u00a761.6 \u7559\u7ed9\u540e\u4eba\u7684\u4e09\u6761

1. **\u5757\u2461 + \u5757\u2464 \u7684 533.4 cycle/\u67e5\u8be2\u662f\u4e00\u4e2a\u5e76\u4e0d\u5c0f\u7684\u76ee\u6807\uff08\u5168\u683c 32.5%\uff09\uff0c\u800c\u5b83\u4eec\u7684\u5171\u540c\u7279\u5f81\u662f\u300c\u540c\u4e00\u6279\u5750\u6807\u91cd\u590d\u8bfb\u300d\u3002**
   \u4f46\u5c40\u9650\u5728\u5bb9\u91cf\uff1a`workspace_bytes \u5fc5\u987b = 0` \u21d2 \u6ca1\u6709 GM \u6682\u5b58\u533a\uff1bUB \u4f59\u91cf\u53ea\u6709 \u22488 KB\uff0c\u800c\u67e5\u8be2\u8868\u8981 `m \u00d7 1 B = 25 KB`\u3002
2. **\u4efb\u4f55\u65b0\u7684 c4 \u4f30\u503c\uff0c\u5fc5\u987b\u5148\u95ee\u300c`RadiusCellLoad` \u88ab\u8c03\u4e86\u51e0\u6b21\u300d**\uff1b\u5b83\u662f\u672c\u683c\u5355\u4ef7\u6700\u9ad8\u7684\u6784\u4ef6\uff08`4 874 cycle/2048 \u70b9`\uff09\u3002
3. **`\u00a759.2` \u7684 c5 \u6b8b\u5dee\u5206\u89e3\u5df2\u5931\u6548**\uff08\u7528\u4e86\u4f5c\u5e9f\u7684 5.0\uff09\uff1b\u636e\u6b64\u63a8\u51fa\u7684\u300c\u4e24\u683c\u5171\u7528\u4e00\u4e2a\u65e0\u6a21\u578b\u6876\u300d\u65b9\u5411\u4ecd\u53ef\u80fd\u6210\u7acb\uff0c\u4f46**\u6570\u5b57\u5fc5\u987b\u91cd\u7b97**\u3002
'''

assert '\u00a761.1 ' not in txt, 'already appended'
txt = txt.rstrip('\n') + TAIL

io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('FACTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s' % hashlib.md5(raw).hexdigest().upper())
print('residual "5.0 lane/cycle" count =', t2.count('5.0 lane/cycle'))
