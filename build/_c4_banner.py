# -*- coding: utf-8 -*-
'''给 §1.6 / §5 / §9.4 加真机律横幅（不重算历史推导，只标明口径变更）。'''
import io

DOC = r'build\research\speed2\c4.md'
s = io.open(DOC, encoding='utf-8', newline='').read()
miss = []


def after(anchor, text, tag):
    global s
    if anchor in s:
        i = s.find(anchor)
        j = s.find('\n', i) + 1
        s = s[:j] + text + s[j:]
    else:
        miss.append(tag)


T16 = ('\n> ⚠️ **本节所有 `1.37×` / `1.82×` 都是 32 B 地址律之前的算法值。真机实测（§11.1C）要求每段补齐到\n'
       '> 8 个元素（32 B）并在精算段多 1 条 `And`，即 `E = S_b + 3` ⇒ **正式口径是 D=2 `1.33×` / D=3 `1.78×`**。\n'
       '> 本节推导过程不再改写（它给出的是 `S_b·Q/(4Q+E)` 这个统一式，改 `E` 即可复用）。\n')

T5 = ('\n> ⚠️ 下表的分数增益按 `1.37×`/`1.82×` 算。按真机地址律换成 `1.33×`/`1.78×` 后，**每一格的分数增量只缩水\n'
      '> 不到 1 分（`ln` 压缩）⇒ 排序不变**，不必重算；正式承诺倍数用 §11.1C 的 `1.33/1.78`。\n')

T94 = ('\n> **`r4_03`（§11）给第三条**：**`GatherMask` 的 `dst` 只要不是 32 B 对齐就崩 `507035`**\n'
       '> （`errorStr: The UB address accessed by the VEC instruction is not aligned`，真机原文）。\n'
       '> ⇒ 任何「按命中数首尾相接」的打包/压实，段起点必须补齐到 8 个元素；**这条是设备律，不是实现选择**。\n'
       '> ⇒ 连带把 `v377-x0cut` 的 `507035` 归因钉死：**窄 `dst` 起点没落在 32 B 上**，不是 `Gather` 的语义问题。\n'
       '> ⚠️ 同时记住反面：`rsvdCnt` 在探针形态下只等于 **64-lane 窗口内**的命中数（§11.2）⇒ **不许拿它做前缀和**，\n'
       '> 除非先在真实位置打出发 `selv` = 真实命中数 的读数。\n')

after('### 1.6 打包（Q 个查询塞进同一条宽指令）', T16, 'sec16')
after('## 5. 排序（按', T5, 'sec5')
after('### 9.4 负向清单（`v377` 给的', T94, 'sec94')

io.open(DOC, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss, 'bytes:', len(s.encode('utf-8')))
