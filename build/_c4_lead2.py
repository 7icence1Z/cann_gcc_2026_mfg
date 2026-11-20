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


# 1. §5 row1 收益列补 c3
rep('| **1** | **#15 Q \u6279\u6253\u5305\uff08Q=8\uff09** | **1.37\u00d7**\uff08c4\uff09\uff1b**1.82\u00d7**\uff08c5\uff0cD=3\uff09 |',
    '| **1** | **#15 Q \u6279\u6253\u5305\uff08Q=8\uff09** | **1.37\u00d7**\uff08c3+c4\uff0c\u4e00\u53d1\u4e24\u683c\uff09\uff1b**1.82\u00d7**\uff08c5\uff0cD=3\uff09 |', 'S5row1')

# 2. §5 那段"为什么不先打 c3" 改成按分数说话的硬表
old2 = ('**\u4e3a\u4ec0\u4e48\u4e0d\u5148\u6253 c3\uff08\u8fb9\u9645\u5206 6 \u500d\u4e8e c4\uff09**\uff1a`#1b` \u7684\u4ee3\u7801\u662f**\u540c\u4e00\u6bb5**\uff0c'
        '\u95f8\u95e8\u51b3\u5b9a\u5403\u54ea\u51e0\u683c\u3002\u5148\u5728\u6700\u5e72\u51c0\u7684\u4e00\u683c\uff08c4\uff0c`D=2/fp32`\uff0c\u4ee3\u7801\u8def\u5f84\u6700\u77ed\u3001`raw` \u5f62\u6001\u6700\u786e\u5b9a\uff09'
        '\u628a"\u7a84\u6bb5\u5ef6\u8fdf\u80fd\u4e0d\u80fd\u88ab Q \u644a\u5e73"\u8fd9\u4e2a\u672a\u77e5\u91cf**\u6d4b\u51fa\u6765**\uff0c\u518d\u96f6\u6210\u672c\u6269\u5230 c3/c5 \u2014\u2014 '
        '\u8fd9\u6bd4\u4e00\u4e0a\u6765\u5c31\u8d4c\u4e09\u683c\u66f4\u7701\u53d1\u70ae\u6b21\u6570\u3002**\u8fd9\u4e0d\u662f\u6309 `t/tbest` \u6392\u5e8f\uff0c\u662f\u6309"\u4e00\u6b21\u8bfb\u6570\u80fd\u89e3\u9501\u51e0\u683c"\u6392\u5e8f\u3002**')
new2 = """**为什么"闸门 `DD==2 && kk>=64`"比"只开 c4"值钱 7 倍（lead 算的账，我复核过）**：

| 格 | 现值 µs | `t/tbest` | 现分 | 1.37× 后 | 新分 | **Δ** |
|---|---|---|---|---|---|---|
| **c3**（fp16 D=2 K≥64） | 92.935 | **1.842** | 39.9 | 67.8 | **57.8** | **+17.9** |
| c4（fp32 D=2 K≥64） | 1572.428 | 7.049 | 17.2 | 1147.8 | 19.8 | +2.6 |
| c6（D=2 K<64） | 592.768 | 5.259 | 19.6 | 432.7 | 23.2 | +3.6 |
| c5（fp16 D=3 K≥64，1.82×） | 1024.237 | 8.159 | 16.2 | 562.8 | 21.3 | +5.1 |

⇒ **c3 一格的 +17.9 就能让均分涨 +2.24，是 c4 的 7 倍** —— 因为 c3 的 `t/tbest` 只有 1.84，**`ln` 曲线在那里最陡**。
⇒ 所以首发闸门**不许带 `!FP16`**：c3 与 c4 都是 `D=2`、基线同为 7 条指令、fp16 只在**块外**多一次 `Cast`（实测 ≤0.24%，c1 vs c7 只差 0.287 µs）⇒ **同一套打包代码、同一发命中 c3 + c4**，预期均分 **+2.56**。
⇒ 而 c5 要另加 `DD==3`（第 2 发，零新代码）、c6 要松 `kk` 闸（第 3 发）—— **都不是同一发的事**。"""
rep(old2, new2, 'S5why')

# 3. §6 闸门行：只开 c4 → 命中 c3+c4
rep('\uff08\u4e0d\u533a\u5206 dtype\uff09\uff08\u53ea\u5f00 c4\uff09\uff1b',
    '\uff08\u4e0d\u533a\u5206 dtype\uff09\u21d2 **\u547d\u4e2d c3 + c4 \u4e24\u683c**\uff1b', 'S6gate')

# 4. #5 行：v378-p6tail 取代 v376
rep('| 4 | #5 \u7a7a\u69fd\u5c3e\u6bb5 | \u672a\u77e5 | \u4f4e | **lead \u5df2\u653e\u5f00\u4f46\u5df2\u6709\u4eba\u5728\u98de\uff08`v376-tailfill`\uff09\u21d2 \u6211\u4e0d\u505a**\uff0c\u53ea\u4ea4\u914d\u5408\u65b9\u6848 |',
    '| 4 | #5 \u7a7a\u69fd\u5c3e\u6bb5 | \u672a\u77e5 | \u4f4e | **lead \u5df2\u653e\u5f00\u4f46\u5df2\u6709\u4eba\u5728\u98de**\uff1a`v376-tailfill` \u21d2 **`v378-p6tail`**\uff08\u540c\u4f4d\u7f6e\u3001\u66f4\u5b8c\u6574\uff0c\u6b63\u5728\u6392 A/B\uff09\u21d2 **\u6211\u4e0d\u505a\uff0c\u4e5f\u4e0d\u5f80\u540c\u4e00\u6bb5\u53e0\u7b2c\u4e8c\u4e2a\u6539\u52a8**\uff08\u4e00\u53d1\u4e24\u53d8\u91cf\uff09\uff1b`qct/qfl` \u5408\u5e76\u65b9\u6848\u7b49 `v378` \u8bfb\u6570\u4e0b\u6765\u518d\u8bf4 |', 'S5row4')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
