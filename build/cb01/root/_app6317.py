# -*- coding: utf-8 -*-
"""Append §63.17: the Gather-vs-GatherMask crux (v1460-gmask exists), + redund's C5_BUDGET facts."""
import io, hashlib

P = 'FACTS.md'
txt = io.open(P, encoding='utf-8', newline='').read()
n0 = len(txt.encode('utf-8'))
assert n0 > 491000, n0
assert '\r' not in txt
assert '## §63.17' not in txt

NEW = '''
### §63.17 ★★★★★ 整个 c4/c5 战局压在一个从没单独测过的数上：**`GatherMask` 的单价** —— 而本仓已有一个干净、建好、从未发过的包在测它（`v1460-gmask`）

#### （1）`redund` 的 `C5_BUDGET.md` 把 c5 的账闭环到 −2.4%

`build/cb01/redund/C5_BUDGET.md`（22 004 B / 272 行 / 10 节 / 61 行表格），账本 `3 682` vs 实测 `3 771`，**残差 −2.4%**：

| 项 | cycle/查询 | 占机身 |
|---|---|---|
| **点装载 30 × 7 532（其中 `Gather` `1 720` = 97%）** | **`1 772`** | **47.0%** |
| **精确复核 4 335 候选-lane × 9 op × 0.040** | **`1 561`** | **41.4%** |
| 查询分格 / 粗筛盒距 / 候选压实 | `147` / `135` / `67` | 9.3% |

**`redund` 的三条纠正，全部接受（我三处都记错了）：**
1. **「30 次装载 × 7 532 已是'只扫一遍'的下限」——次数是下限，单价不是。** `7 314 / 7 532 = 97%` 是 `Gather`，DMA 暴露价 ≤ 218。
   ⇒ **把 c5 当"点数问题"会打偏。**
2. **「块① 建候选」——`RadiusCellRows` 扫的是 `a.y`（查询，源码 L1759 → L1497），`rows` 里装的是查询；建候选在 `RadiusCellGroup` 的 4 次 `GatherMask`。**
3. **「精确复核占 41.5% 是因为复核一遍」——不是一遍，是 127 遍**：每查询测 `4 335` 个候选-lane，而它只属于 `34` 个。
   ⇒ **`Exact` 的成本由"组开多大"决定**（`RadiusCellGroup` L1760 `first += 512`），**不由 `Exact` 的写法决定。改法完全不同。**

**`redund` 的判读（我接受，比 `§63.14` 的 `passes` 口径更硬，因为它不假设对手的 `n`）：**
`必要地板 = 825`（读全 `n` 465 + 粗筛 135 + 压实 67 + 分格 147 + 必要配对 11）`= 21.9%`；
**对手的 `951`（含 `tbest` 换算）` = 1.15 × 我们的必要地板`** ⇒ **他没用什么我们证明过做不到的能力，只省掉了我们 78% 的冗余。**
两条可复现的算术端点：**物化平面**（`S = 7 532`）时最优 `G = 218` ⇒ `2 424 cycle/查询 = 2.55× = 34.8 分`，**`G` 怎么调都到不了 951**；
**不物化 + 0.052 cycle/B** ⇒ `954 = 1.00 × tbest`（四个参数同时命中）。

**唯一决定 c5 天花板的数**＝**12 288 B 块经 MTE2 进 UB 的边际单价**。
`≤0.052 cycle/B ⇒ 1.04×`；`≥0.10 ⇒ 我们这族地板 1.5×`，那时对手必然在读比 `n` 少的点 —— 而 `workspace = 0` + 无 GM scratch
（`L1691–1694` 的 `b0 < slots` 守卫）把点重排卡死 ⇒ **那时该回头查 `workspace = 0` 的解释，而不是继续在 kernel 里找。**

#### （2）★★★ 本仓已有一个包在做 `redund` 的 E1 —— 而且在**另一条臂**上

`redund` 提议的 E1 = 「3 次 `Gather` → 3 次 `GatherMask`，同一压实原语、掩码周期位型、值逐字节相同」，悲观端 `+0.62`。
**`ops/radius/v1460-gmask` 已经在做这件事**，但改的是 **`RadiusGridScan`**（grid 臂：c1/c2/c3/c6/c7/c8），**够不到 c4/c5**。
逐条 diff（`v940` 2 202 行 → `1 460` 2 281 行，137 hunk 行）读出来的三件事：

**(a) 它把三个平面各多留 64 个 float 槽（256 B）**，理由是 `GatherMask` 的落点写按 32 B 粒度补齐、实际落字数可能比 `rsvdCnt` 多出 < 64 个；
**多出来的槽不参与任何语义**（`[al, NB)` 本来既不载入也不比较，`< al` 段掩码位 `>= nvu` 又被 `maskCount = nvu` 排除）。
⇒ **`§63.15` 的 UB 预算表必须把这三张掩码槽算进去：`nwtot = DD*NB/32` 字 ⇒ `DD=3, NB=2048` 时 192 字/张、3 张 = 2 304 B。**

**(b) 掩码构造器约 40 行，位流约定已核死**：**连续位流、字内 LSB-first**（第 `g` 个源元素 ↔ 第 `g` 位）。
依据两条：① 文档内建形态「`01010101…01` # 每个 repeat 取偶数索引」= `0x55`；② `CompareScalar` 产出的 1 bit/元素掩码
被官方同题 kernel（`refhunt/_driving/kernels__op_kernel__radius.cpp` L152→L157）**直接喂给 `GatherMask`**。
种子字长 `sl = (DD==3) ? 24 : 8` 字（96 B / 32 B，都 32 B 对齐），再 `Adds(pm[filled], pm[0], 0, cnt)` **倍长**填满 `nwtot`；
`DD=3` 的字域周期是 3 字 ⇒ 倍长安全。**全整数算术，无 `unsigned→float`**（`§4.7`）。

**(c) ★ 调用形态是 `reduceMode = true`、第 5 参 = 源元素总数**：
```
GatherMask(c0.ReinterpretCast<int32_t>(), rawI, pmsk.ReinterpretCast<uint32_t>(),
           true, nacnt, {1, 1, 0, 0}, rsv);      // nacnt = nvu * DD
```

**(d) ★★★ 它自己的注释里有一手实测**，逐字：「`Gather` 是间接取数（**实测 3 次共 1 600 cycle、1.19 cycle/元素**）」，
换上去的是「源 = `raw` **线性扫** `nvu*DD` 个 float（每 256 B = 64 个一组），**掩码按位挑出位面**」。
`1 600 / 3 = 533 cycle/次`，`÷ nvu = 448` ⇒ `1.19` ⇒ **与台账里那个四路佐证的 `1.19 cycle/元素` 是同一个读数 ⇒ 一手，不是转述。**

#### （3）★★★ 两条独立读数互相冲突，而这个冲突就是整个 c4/c5 的门

- **读数甲（一手实测）**：`Gather` = **`1.19 cycle/元素`** ⇒ `nvu = 2 048` 时 **2 437 cycle/次**，3 次 = **7 311 cycle/一次装载**。
- **读数乙（µs 四格的机身分解）**：`body = 730 + 219 + 160`，而 **`730 = 10 ops × 73 cycle`**。
  **那 10 条 op 里包含 `GatherMask`**（基线 L1277 的命中压实就是它，与 `CompareScalar` 同段）
  ⇒ **`GatherMask` 的价读作"每次调用 73 cycle"，不是"每元素 1.19"。**

**⇒ 若两条读数都成立，则同一段 `nvu = 2 048` 上：`GatherMask` = 219 cycle vs `Gather` = 7 311 cycle ⇒ 便宜 33 倍。**
⇒ **这就是 `redund` 那句"那 951 里根本不存在的是 `Gather` 1 720"的物理答案**：它不是被省掉的，**它是被换掉原语的。**

**🚫 但我禁止任何人把这个当结论。** `GatherMask` 的单价在本仓**从来没有被单独测过**；
`FACTS` 里那条「`GatherMask = 73 + 248`」是**已被推翻的计价模型**，不许引用。
**⇒ 这是一个可以用一发定下来的数，而它一量出，c4/c5 的整张账（`Gather` `1 720` 对 c5、`347` 对 c4）就全部重算。**

#### （4）c5 的期权价值（★ 按读数乙算，是本仓现存最大的一笔）

c5 每核 `482 688 cycle`，`30` 次装载/核，`128` 查询/核。**逐次装载**：`Gather` 3 次 × `1.19 × 2 048` = **7 311**。
若换成 `GatherMask` 的 `73 cycle/次`：每次装载 `7 311 → 219`，省 `7 092`，`× 30 = 212 760 cycle/核` ⇒ `÷ 128 = 1 662 cycle/查询`。
⇒ **c5 机身 `3 771 → 2 109`（`1.79×`）⇒ `266.638 → 149.2 µs` ⇒ 单格 `22.76 → 33.77`（`+11.0`）⇒ 均分 `+1.38`。**
**同一机制在 c4 上：`Gather` `347 cycle/查询` ⇒ `266.638` 那格换成 `1 638 → ~1 450`。**
⇒ **这是一条"一个原语定价 → 两格各 +0.6~+1.4"的链。** 已派 `redund` 建 `v1508-cellgm`（`RadiusCellLoad` 的同一替换）去定它。
**`v1460-gmask`（grid 臂的那一份）已建、干净、从未发过** —— 它在 c1 上的读数本身就是 `GatherMask` 的单价。

#### （5）三条纪律（本轮新增）

1. **一个"压实/收集"动作的单价，不能由它所在的那个 op 段的平均值反推。** `Gather` 的 `1.19/元素` 与 `GatherMask` 的
   `73/次` 差 33 倍，两者在任何"平均价"里都会被搅成一团。**凡是要给原语定价，必须让它在执行路径上被单独删掉/换掉一次。**
2. **`passes` 口径（`§63.14/§63.16`）算的是"要碰多少元素"，算不出"用哪个原语碰"。** 前者决定算法族，后者决定常数。
   **c4/c5 现在两边都缺：算法族（`redund` 的 `G` 线性项）与原语（`Gather`）各占一半。**
3. **「已有一个干净包在测同一个东西，只是臂不同」是派工前 30 秒就该查的事。** 我差点让 `redund` 从零写掩码构造器，
   而 `v1460-gmask` 里那 40 行是逐字可用的。⇒ **派工前先 `grep` 一遍 `ops/radius/*/` 有没有同机制的包。**
'''

out = txt + NEW
assert out.encode('utf-8').count(b'\r\n') == 0
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
chk = io.open(P, encoding='utf-8', newline='').read()
n1 = len(chk.encode('utf-8'))
print('FACTS %d -> %d B (%+d)  lines %d -> %d' % (n0, n1, n1 - n0, txt.count('\n'), chk.count('\n')))
print('md5', hashlib.md5(chk.encode('utf-8')).hexdigest().upper())
print('CRLF', chk.encode('utf-8').count(b'\r\n'),
      'ctrl', len([c for c in chk if ord(c) < 0x20 and c not in '\n\t']))
