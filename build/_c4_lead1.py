# -*- coding: utf-8 -*-
import io

p = r'build\research\speed2\c4.md'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# ---------- A. §1.6 指令账：统一式 + 两条 Q 曲线 ----------
oldA = """| 基线 | `7Q`\uff08D=2\uff09/ `10Q`\uff08D=3\uff09 |
| \u6253\u5305\u5f62\u6001 | \u5e26\u6bb5 `4Q` + \u6253\u5305\u7cbe\u786e\u6bb5 `9`\uff08D=2\uff09/ `12`\uff08D=3\uff09 |
| **\u500d\u6570** | **`7Q/(4Q+9)`** \u21d2 Q=8 **1.37\u00d7**\u3001Q=4 1.12\u00d7\u3001Q=2 0.82\u00d7\u3001Q=1 0.54\u00d7\u3001**Q\u2192\u221e \u5929\u82b1\u677f 1.75\u00d7** |
| D=3 | **`10Q/(4Q+12)`** \u21d2 **Q=8 1.82\u00d7**\u3001Q=4 1.43\u00d7 \u21d2 **c5 \u6bd4 c4 \u66f4\u5403\u8fd9\u6761\u673a\u5236** |"""
newA = """| \u57fa\u7ebf | `S_b\u00b7Q`\uff0c**`S_b = 7`\uff08D=2\uff09/ `10`\uff08D=3\uff09**\uff0c\u4e24\u4e2a\u90fd\u662f\u5b9e\u6d4b\uff08233/32 \u2248 7.3\uff0c319/32 \u2248 10\uff09 |
| \u6253\u5305\u5f62\u6001 | \u5e26\u6bb5 `4Q` + \u6253\u5305\u7cbe\u786e\u6bb5 `E`\uff0c**`E = S_b + 2`** \u2014\u2014 \u90a3 `+2` \u5c31\u662f"\u538b\u5b9e\u628a\u5e73\u9762\u5e03\u5c40\u6253\u6563\u4e86\uff0c\u7cbe\u786e\u6bb5\u8981\u91cd\u65b0 `Gather` \u56de\u5ea7\u6807"\u7684\u4e24\u6761\u53d6\u6570 |
| **\u7edf\u4e00\u5f0f** | **`\u500d\u6570 = S_b\u00b7Q / (4Q + S_b + 2)`** |
| D=2\uff08c3/c4/c6\uff09 | `S_b=7, E=9` \u21d2 **`7Q/(4Q+9)`** |
| D=3\uff08c5\uff09 | `S_b=10, E=12` \u21d2 **`10Q/(4Q+12)`** |

**\u4e24\u6761 `Q` \u66f2\u7ebf\uff08lead \u8981\u7684\u4ea4\u53c9\u9a8c\u8bc1\uff1a\u540c\u4e00\u5f0f\u5b50\u7684\u4e24\u4e2a\u5b9e\u4f8b\uff0c\u4e0d\u662f\u4e24\u5957\u7b97\u6cd5\uff09**\uff1a

| Q | 1 | 2 | 4 | **8** | 16 | \u221e |
|---|---|---|---|---|---|---|
| D=2\uff08`7Q/(4Q+9)`\uff09 | 0.54 | 0.82 | 1.12 | **1.37** | 1.60 | 1.75 |
| D=3\uff08`10Q/(4Q+12)`\uff09 | 0.77 | 1.18 | 1.60 | **1.82** | 2.00 | 2.50 |

\u21d2 **1.82 \u51fa\u81ea D=3 \u90a3\u6761\u66f2\u7ebf**\uff08`80/44 = 1.818`\uff09\u3002\u4e24\u6761\u66f2\u7ebf\u7684\u5dee\u522b\u5168\u5728 `S_b`\uff087 vs 10\uff09\u3002
\u21d2 **\u53cd\u6821\u9a8c**\uff1a\u62ff `7Q/(4Q+9)` \u53bb\u5957 c5 \u5f97\u5230 1.37\uff0c\u90a3\u662f\u628a D=3 \u5f53 D=2 \u7684\u9519\u8bef\uff1bc5 \u57fa\u7ebf\u5b9e\u6d4b 319 cycles \u2248 10 \u6761\uff0c\u4e0d\u662f 7 \u6761\u3002
\u21d2 **fp16 \u540c\u4e00\u5f0f**\uff1afp16 \u53ea\u5728**\u5757\u5916**\u591a\u4e00\u6b21 `Cast`\uff08\u4e0d\u8fdb\u6bcf\u5bf9\u6210\u672c\uff09\u21d2 **\u82e5\u6253\u5305\u540e\u7684 `Gather` \u4ece"\u5df2 Cast \u7684 fp32 \u5e73\u9762"\u53d6\uff0c`E = 9` \u4e0d\u53d8\uff1b\u82e5\u53ea\u80fd\u4ece fp16 \u539f\u59cb\u5e73\u9762\u53d6\uff0c\u591a\u4e00\u6761 `Cast` \u21d2 `E = 10` \u21d2 Q=8 \u53ea\u6709 **1.33\u00d7**\u3002\u5dee \u22640.04\uff0c\u4e0d\u6539 c3 \u7684\u6392\u671f\u7ed3\u8bba**\u3002"""

rep(oldA, newA, 'A')

# ---------- B. 8 格预测行：c5 m_c 标待测 ----------
oldB = ("**8 \u683c\u9884\u6d4b\uff08\u540c\u4e00\u6bb5\u4ee3\u7801\uff0c\u95f8\u95e8\u51b3\u5b9a\u5403\u54ea\u683c\uff09**\uff1ac5\uff08D=3,m_c=93\uff09**1.82\u00d7** > "
        "c4/c3/c6\uff08D=2\uff09**1.37\u00d7** > c1/c7\uff08m_c=2 \u21d2 Q=2\uff09**0.82\u00d7 \u6b7b** = c2/c8\uff08m_c=1 \u21d2 Q=1\uff09**0.54\u00d7 \u6b7b**\u3002")
newB = ("**8 \u683c\u9884\u6d4b\uff08\u540c\u4e00\u6bb5\u4ee3\u7801\uff0c\u95f8\u95e8\u51b3\u5b9a\u5403\u54ea\u683c\uff09**\uff1ac5\uff08D=3\uff09**1.82\u00d7** > "
        "c3/c4/c6\uff08D=2\uff09**1.37\u00d7** > c1/c7\uff08`m_c\u22482` \u21d2 Q=2\uff09**0.82\u00d7 \u6b7b** = c2/c8\uff08`m_c=1` \u21d2 Q=1\uff09**0.54\u00d7 \u6b7b**\u3002\n"
        "> \u26a0\ufe0f **c5 \u7684 `m_c = 93`\uff08`m\u22483720`\uff09\u662f\u4ece `tbest` \u53cd\u89e3\u7684\uff0c\u800c \u00a71.2 \u5df2\u8bc1\u660e `tbest` \u53cd\u89e3\u6b20\u5b9a \u21d2 \u6807\u3010\u5f85\u6d4b\u3011\uff0c\u4e0d\u8bb8\u5f53\u5df2\u77e5\u91cf\u5f15\u7528\u3002** "
        "c5 \u7684\u7ed3\u8bba\u53ea\u4f9d\u8d56\u4e00\u4e2a\u5f31\u6761\u4ef6\uff1a`m_c \u2265 8`\uff08D=3 \u7684 `t/tbest = 8.16` \u21d2 \u6bcf\u6838\u67e5\u8be2\u6570\u4e0d\u53ef\u80fd < 8\uff09\u3002")
rep(oldB, newB, 'B')

# ---------- C. 闸门：去掉 !FP16 ----------
for old, new in (
    ('`DD == 2 && !FP16 && kk >= 64`', '`DD == 2 && kk >= 64`\uff08**\u4e0d\u533a\u5206 dtype**\uff09'),
    ('`DD==2 && !FP16 && kk>=64`', '`DD==2 && kk>=64`\uff08\u4e0d\u533a\u5206 dtype\uff09'),
    ('`DD == 2 && !FP16 && a.k >= 64`', '`DD == 2 && a.k >= 64`\uff08\u4e0d\u533a\u5206 dtype\uff09'),
):
    rep(old, new, 'C:' + old[:24])
# 状态行里的 "首发闸门（`!FP16` / `DD==2`）挡在外面"
rep('**\u9996\u53d1\u95f8\u95e8\uff08`!FP16` / `DD==2`\uff09\u6321\u5728\u5916\u9762\u3002**',
    '**\u9996\u53d1\u95f8\u95e8 `DD==2 && kk>=64`\uff08\u4e0d\u533a\u5206 dtype\uff09\u21d2 c3 \u4e0e c4 \u540c\u4e00\u53d1\u547d\u4e2d\u3002**', 'C:266')

# ---------- D. §1.5 追加 v377 真机证据 ----------
oldD = ("**\u21d2 \u4e00\u53e5\u8bdd\uff1a`S` \u5df2\u88ab roofline / FMA-WA \u5c01\u6b7b\uff0c`r` \u4e0d\u80fd\u51cf\uff08\u8d8a\u51cf\u8d8a\u8d35\uff09\uff0c"
        "\u53ea\u6709\"\u6bcf\u6307\u4ee4\u591a\u5c11\u5bf9\"\u80fd\u62c9 \u21d2 \u6253\u5305\u662f\u552f\u4e00\u51fa\u8def\u3002**")
newD = oldD + """

### 1.5b \u2605 `v377-x0cut` \u771f\u673a A/B\uff1a**L4 \u88ab\u72ec\u7acb\u9a8c\u8bc1**\uff08lead \u63d0\u4f9b\uff0c910B3\uff0c\u9501\u5185\u80cc\u9760\u80cc\uff0c`reps=30`\uff09

`v377` = "\u538b\u5b9e\u540e\u8dd1\u7a84\u94fe"\uff08\u4e0e\u6211\u7684 `#1` \u540c\u673a\u5236\uff09\uff0c\u5bf9\u7167 `v373`\uff1a

| \u7ec4 | shape | `v373` med | `v377` med | \u6bd4\u503c |
|---|---|---|---|---|
| A | fp32 D=3 n=256 | 22.30 | 22.94 | 1.029 |
| A | fp32 D=3 n=2048 | 41.28 | 43.46 | 1.053 |
| A | fp32 D=3 n=8192 | 50.42 | 48.60 | **0.964** |
| B | fp16 n=256 | 13.78 | 22.56 | **1.637** |
| **C** | **fp16 D=3 n=131072\uff08c5-like\uff09** | **418.48** | **628.42** | **1.502** |

\u21d2 **\u5168\u90e8\u843d\u5728 `0.95\u20131.1\u00d7` \u6863\uff08C \u7ec4\u751a\u81f3 1.50\u00d7 \u66f4\u6162\uff09\u21d2 \u6309 L4\uff1a\u771f\u673a `f \u2264 1.3`\uff0c
`233 = 7\u00d732` \u7684\u5206\u89e3\u6210\u7acb\uff0c`x0cut` \u4e00\u65cf\u6b63\u5f0f\u5224\u6b7b\u3002** \u800c\u6211\u7684\u5bbd\u5ea6\u626b\u63cf\u90a3\u4e2a **1.84\u00d7 \u662f\u63a2\u9488 regime \u7684\u8bfb\u6570\uff08\u63a2\u9488 `f\u224849`\uff09\uff0c\u4e0d\u53ef\u5916\u63a8** \u2014\u2014 \u73b0\u5728\u6709\u4e86\u771f\u673a\u5bf9\u7167\uff0c\u8fd9\u53e5\u8bdd\u4e0d\u518d\u662f\u63a8\u7406\u3002

**\u4e24\u6761\u6bd4"\u6162"\u66f4\u81f4\u547d\u7684\u8d1f\u5411\u8bc1\u636e**\uff08\u5df2\u8bb0\u5165 \u00a79 \u8d1f\u5411\u6e05\u5355\uff09\uff1a
1. `fp32 n=256` **\u9996\u8dd1 `rc=507035`\u3001\u540c\u683c\u91cd\u8dd1 `rc=0 PASS`** \u2014\u2014 **\u4e0d\u53ef\u590d\u73b0\u7684 RE**\uff0c\u800c\u5224\u9898\u53ea\u8dd1\u4e00\u6b21\u3002
2. C \u7ec4\u90a3\u4e00\u81c2**\u7591\u4f3c hang \u2265 4 \u5206\u949f**\uff1b`507035` \u4e0e hang \u90fd\u6307\u5411\u90a3 3 \u6b21 `Gather`\u3002
\u21d2 **\u7ea6\u675f\uff1a`Gather`\uff08\u4e0d\u662f `GatherMask`\uff09\u5728 `D=3` \u5927 `n` \u4e0a\u4e0d\u5b89\u5168\uff0c\u4e0d\u80fd\u7528\u6765\u5b9e\u73b0\u538b\u5b9e\u3002**"""
rep(oldD, newD, 'D')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
