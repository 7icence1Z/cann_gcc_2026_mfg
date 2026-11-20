# -*- coding: utf-8 -*-
"""把 1.37/1.82 一律改成真机律后的 1.33/1.78，并给 #15 加裁决指针。逐处锚点校验。"""
import io
import re

DOC = r'build\research\speed2\c4.md'
s = io.open(DOC, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


rep("**1.37×**（Q=8；Q→∞ 天花板 1.75×）",
    "**1.33×**（Q=8；Q→∞ 天花板 1.75×；32 B 地址律后由 1.37 下调，见 §11.1C）", 'row189a')
rep("**c5 = 1.82×**", "**c5 = 1.78×**", 'row189b')
rep("c4/c3/c6 = 1.37×", "c4/c3/c6 = 1.33×", 'row189c')
rep("`#15`（D=2，`1.37×`）", "`#15`（D=2，`1.33×`）", 'c3row')
rep("**`#15` 首发（Q=8，`1.37×`，唯一变量）**", "**`#15` 首发（Q=8，`1.33×`，唯一变量；**计数地基未验，见 §11.2**）", 'c4row')
rep("**`#15`（D=3，`1.82×` —— 全 8 格最高）**", "**`#15`（D=3，`1.78×` —— 全 8 格最高）**", 'c5row')
rep("**1.37×**（c3+c4，一发两格）；**1.82×**（c5，D=3）",
    "**1.33×**（c3+c4，一发两格）；**1.78×**（c5，D=3）", 'rank1')
rep("`#15` 打包：把 `Q=8` 个查询的候选用**运行期 dst 偏移**首尾相接压进同一条 2048-lane 缓冲（**不需要 scatter**），再跑一次 32-repeat 精确段 ⇒ **c4 1.37×、c5 1.82×（全 8 格最高）、天花板 1.75×**。",
    "`#15` 打包：把 `Q=8` 个查询的候选用**运行期 dst 偏移**首尾相接压进同一条 2048-lane 缓冲（**不需要 scatter**），再跑一次 32-repeat 精确段 ⇒ **c4 1.33×、c5 1.78×（全 8 格最高）、天花板 1.75×**（1.37/1.82 是 32 B 地址律之前的算法，真机律见 §11.1C）。", 'tail')

# §8 第 7 条：运行期偏移已裁决
rep("① 8 次 `GatherMask` 的**运行期 dst 偏移**真机上是否同价；",
    "① ~~8 次 `GatherMask` 的**运行期 dst 偏移**真机上是否同价~~ ⇒ **已裁决（§11.1B）：同价，671.3 vs 660.1 µs，逐位相同**，但**`rsvdCnt` 拿到的是 64-lane 窗口内的命中数（§11.2）**，计数地基仍未验；",
    'sec8item7')

io.open(DOC, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
left = [m.start() for m in re.finditer(r'1\.37×|1\.82×', s)]
print('remaining 1.37/1.82 count:', len(left))
for p in left:
    print('   ...', s[max(0, p - 60):p + 12].replace('\n', ' ')[-72:])
print('bytes:', len(s.encode('utf-8')))
