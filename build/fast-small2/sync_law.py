# -*- coding: utf-8 -*-
import io
p = 'build/fast-small2/LAW.md'
t = io.open(p, encoding='utf-8').read()
n0 = t.count('\n')

old = '| prep：造表 / 点 DMA / 解交错（`v624` − `v623`） | **1.597** | **不能**：向量化造表 4/4 RE（`v365`/`v371`/`v370`/`v640`） |'
new = ('| prep：造表 / 点 DMA / 解交错（`v624` − `v623`） | **1.597** | **三档不同性质**（见 `PREP.md` §1）：'
       '① 3×`Duplicate` **0.22 已删**（`v639`）；② 造表 **0.80 被真机反证封住**——免表路 `v380-notab` 逐字节对但**慢 2.5~3.5×**；'
       '③ 点 DMA 0.21 + 解交错 0.36 = 0.57 **无更便宜替代（非「没人试」）**。另：向量化造表 4/4 RE（`v365`/`v371`/`v370`/`v640`） |')
assert old in t, 'old1'
t = t.replace(old, new)

old2 = '⇒ **今天 c1 = 8.997 ⇒ 只剩 0.11 µs（1.01×）**。'
new2 = ('⇒ **今天 c1 = 8.997 ⇒ 只剩 0.11 µs（1.01×）**。\n'
        '**这 0.11 µs 的可读性**：同二进制重发分辨率 c1 **±0.05 µs**（`v854-gateA` 三发 9.173/9.267/9.210，'
        'sid `6b0601cb…`/`6b0608d3…`/`6b0616e2…`）⇒ 0.11 µs ≈ 2σ，**勉强可读**；但折成分数只有 **+0.07 均分**，'
        '**远低于 +0.5 发炮门**。（AGENTS §0.6 的「µs 格单发分辨率 ±2~3 µs」自 11-22 21:09 blockDim 固定后已过期。）')
assert old2 in t, 'old2'
t = t.replace(old2, new2)

old3 = '2. **每查询的 V→S 往返**（`W`）。'
new3 = ('**⚠️ 先排除一个看似是门的东西：「删造表」不是第三条门。** `ix` 有两个消费者——`Gather`（L1206-1208）与'
        '**`GatherMask` 的 `src0`（L1262）**；后者结构上必须吃一张实体表，且表长 `ntab=min(n,NB)` 已是下限、'
        '`workspace=0` 无法跨块共享。真机反证：`v380-notab` 免表（跨步 `DataCopyPad`）**逐字节对、rc=0、无 RE，'
        '但慢 2.5~3.5×**（表的价值 = `DD` 倍摊销）。详见 `PREP.md`。\n\n'
        '2. **每查询的 V→S 往返**（`W`）。')
assert old3 in t, 'old3'
t = t.replace(old3, new3)

anchor = '| `v579-bd1probe` c1 **3.547** |'
i = t.index(anchor)
j = t.index('\n', i)
row = ('| `v380-notab` 免表（11-20，第 166 炮前后） | 它**不是快、是慢**：慢 **2.5~3.5×** | '
       '这是「快得可疑」的镜像陷阱——**「删掉造表」听起来是纯删除，实测是大幅变慢**（4 B 块传输 5~11 ns/点/平面 vs 造表 5 ns/项且一次管 `DD` 个平面）。'
       '而且它**没能删干净**：NOTES §1 自记「`ixs` 仍要造，`GatherMask` 的 src0 要它」⇒ 任何「删表」提案先看这条 |\n')
t = t[:j+1] + row + t[j+1:]

io.open(p, 'w', encoding='utf-8').write(t)
print('lines', n0, '->', t.count('\n'))
print('ctrl', [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t'])
