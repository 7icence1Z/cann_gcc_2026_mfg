# -*- coding: utf-8 -*-
"""在 FACTS.md 末尾追加 §16。只许追加，不许改动既有任何一行。

用法：python -B build/facts16/append_facts16.py
防重复：文件里已存在 "## §16" 则报错退出（不写）。
换行：io.open(..., newline='') 读写，只用 LF；追加前断言原文无 CR、待追加文本无控制字符。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.normpath(os.path.join(HERE, '..', '..', 'FACTS.md'))

SECTION = r"""
## §16 2026-11-25 18:2x：**c4 的钱不在 `RadiusCellExact`（真机 A/B 探针）＋ H3 静态死亡 ＋ `v1004-mix` 净 −1.79**

> 本节两类依据：① 判题机探针包 / 判题读数；② `v940-c2vec/op_kernel/radius.cpp` 的静态清点。
> 没有判题机读数支撑的推论一律标 `[UNVERIFIED]`；"应到"值都是**外推**，不是读数。

### 16.1 c4 的钱不在 `RadiusCellExact`（推翻 `ms-gap` 的两个中心结论）

真机 A/B 探针（判题机，探针包 `v833-probe-notexact`：把精确复核函数的第一行改成 `return 1`）：

- `v833` c4 = **355.797 µs**；同窗口未删的 `v810` c4 = **659.090 µs**。
- ⇒ **建候选 ＋ 入口 = 355.8 µs（54%）**、**精确复核 = 303.3 µs（46%）**。
- 按今天 `v940` 的 c4 = 584.988 µs 推算：**建候选 ≈ 355.8（61%） / 精确复核 ≈ 229（39%）**。
- ⇒ **把 `RadiusCellExact` 整个删掉，c4 也只能到 355.8 µs**；任何 c4 ≥ +0.5 均分的收益都**必须**来自建候选阶段。

⇒ `ms-gap` 的两条中心结论作废：①「Exact 占 83~88%」；②「每查询 1030 cycle 残余」。
后者同时抹掉 `§15.4` 的「剩下的唯一活口」第 ① 条；第 ② 条（换族）不受影响。

### 16.2 1848 cycle/op 的收敛事实

355.8 µs 的建候选 = 约 **388 个块级 op**。其中 220 个「盒距离桶」已定价 **371 cycle/op**（`v839` 读数）≈ 45 µs；
剩下 **310 µs 摊在 168 个异质 op 上 = 1848 cycle/op**（涉及 `DataCopy` / `Gather` / `GatherMask` / `CompareScalar`）。

- 账：`355.797 = 78·P_L + 310·P_C`。
- 对照：同一份代码里另一段干净满宽 op 只要 **359 cycle**（`40 + 0.156·lane`，lane=2048）
  ⇒ **3.5× 就是 c4 的全部缺口**（1281 vs 359）。

### 16.3 三个互斥假说：H3 已静态死亡，H1 成为唯一活着的

H1 每个 op 都在等（同步 GM 载入 / MTE2 等待 / 流水排空）；H2 源码 op 被编译成 3~4 条物理指令
（已贴 roofline，只能换算法族）；H3 每个 op 被一条 `PipeBarrier<PIPE_V>` 排空。

**2026-11-25 静态清点（`v940-c2vec/op_kernel/radius.cpp`，2202 行，逐函数计数）**：

| 函数 | 行数 | PipeBarrier | SetFlag/WaitFlag | DataCopy | Gather | CompareScalar |
|---|---|---|---|---|---|---|
| `RadiusGridScan`（建候选主体） | 518 | **11** | 8 / 8 | 10 | 9 | 2 |
| `RadiusCellGroup` | 71 | 8 | 0 / 0 | 0 | 2 | 1 |
| `RadiusCellLoad` | 31 | 3 | 2 / 2 | 2 | 1 | 0 |
| `RadiusCellExact` | 91 | 11 | 1 / 1 | 2 | 1 | 1 |
| `RadiusCellRows` | 37 | 3 | 0 / 0 | 0 | 1 | 2 |
| **全文件累计** | | **50** | 19 / 19 | 17 | 20 | 6 |

- ⇒ **H3 静态上不成立**：11 条 `PipeBarrier` 排不空几百个 op。
- 但每轮循环体里约 **19 个碰 GM 的 op ＋ 11 条屏障**，且**每个 `DataCopy` 后紧跟一对 `SetFlag`/`WaitFlag`
  （同步等待，不是双缓冲）⇒ 整链零重叠**。
- 每核约 **40 个 slab 迭代** ⇒ 40 × 19 ≈ **760 次串行往返** × ~1281 cycle ≈ **97 万 cycle** ≈ c4 全部时间
  ⇒ **H1 成为唯一活着的假说**。

### 16.4 "删剪枝"这条路已被真机判死（`v1004-mix`）

`v1004-mix` = `v940` 逐字 ＋ 三处纯插入（新臂 `RadiusZeroTry` ＋ 三处跨 pipe 屏障），
内核 **145 370 B** / md5 `3F14D113E236D55BB6FE8F5F4FC51D13` / **2 419 行**。
闸 `n>=8192 && (q1-q0)·n>=4e6 && k>=64` ⇒ 只接管 c4/c5，其余六格走 `v940` **逐字原码**。

判题机读数（sid `6b06b18b85ad43bbe07b3481`，2026-11-25 17:59，**8/8 Pass、prec 全 1**）：

| 格 | `v940` | `v1004` | Δµs | Δ% |
|---|---|---|---|---|
| c1 | 8.850 | 9.330 | +0.480 | +5.42% |
| c2 | 7.240 | 7.587 | +0.347 | +4.79% |
| c3 | 69.754 | 69.178 | −0.576 | −0.83% |
| c4 | 584.988 | **597.348** | **+12.360** | +2.11% |
| c5 | 266.638 | **264.312** | **−2.326** | −0.87% |
| c6 | 385.774 | 392.008 | +6.234 | +1.62% |
| c7 | 8.983 | 9.810 | +0.827 | +9.21% |
| c8 | 7.297 | 8.307 | +1.010 | +13.84% |

衍生均分 **31.803 < 33.595（−1.793）**。

**关键分离**：c1/c2/c7/c8 跑的是 `v940` 的**逐字原码**，却一致变慢
**+5.42% / +4.79% / +9.21% / +13.84%（均值 +8.32%）**，而内核只多 **11 307 B = +8.4% 字节**。
按同税率外推 ms 两格：

| 格 | `v940` µs | 同税率应到 µs（外推） | `v1004` 观测 µs | 新臂自身 |
|---|---|---|---|---|
| c4 | 584.988 | 633.6 | 597.348 | **−36.3 µs（−5.7%）** |
| c5 | 266.638 | 288.8 | 264.312 | **−24.5 µs（−8.5%）** |

⇒ **机制兑现了（合计 −61 µs），但净 −1.79。**

### 16.5 未决争议：那 +8.32% 是"代码体积税"还是"窗口波动"

- **正方**：+8.4% 字节 ↔ +8.32% 耗时，两个数撞得太巧；且历史上有"加 0.5~2.5 KB ⇒ µs 四格 +5~12%"
  的多发读数（`AGENTS` §0.7 第 5 条）。
- **反方**：两发内核**逐字节相同**的包之间（`v982` vs `v983`，间隔 18 min），
  c1 −0.010 / c7 +0.067 / c8 +0.087 µs ⇒ 那个窗口是平的；窗口漂移通常让全表同向同幅移动，
  本轮却是 c8 +13.8% 而 c2 +4.8%。
- **反方补强**：`v810-rowdma2-nof2` 删掉 **32.6 KB** 是**零收益** ⇒ 若体积真计价，删字节也该有收益。
  **加税存在 / 退税不存在 = 不对称**，本身也需要解释。
- **裁决实验（尚未执行）**：**重发 `v940` 原包**（同包同源，1 发）。
  读出（c1/c2/c7/c8）≈ 9.3 / 7.59 / 9.81 / 8.31 ⇒ 纯波动，`v1004` 的真实均分应是 33.595+0.8 左右；
  读出 ≈ 8.85 / 7.24 / 8.98 / 7.30 ⇒ 体积税成立。
  **在此之前，一切"零 / 负"读数都缺同窗口基线（违反 `AGENTS` §5.5）。**

### 16.6 ⚠️ 反证：`tbest(c2) = 4.527 µs` 低于我们的空内核地板

- 我们测的地板：`v579-bd1probe`（B=1 单块空内核）= **3.547 µs**；`v578-nullprobe2`（B=48）= **9.250 µs**
  ⇒ `t0(B) = 3.466 + 0.0812·B`，**B=20 时 = 5.090 µs**、块税 **1.543 µs**。
- 而 `tbest(c2) = 4.527 µs < 5.090 µs` ⇒ **对手根本不付我们这笔块税**（或块税远小于我们的）。
- 另一枚读数：`v626-vecfill`（本仓最小的、能 8/8 全跑的内核）=
  `9.343 / 7.293 / 73.643 / 1340.7 / 936.6 / 419.3 / 9.700 / 7.947`；
  今天 c2 = 7.240 ⇒ **c2 只比"什么都不判"快 0.7%**；c8 快 8%、c1 快 5%、c7 快 7%。
- ⇒ 四个微秒格（占总分 106/300 = 35%）基本贴在一个"空内核 ＋ 搬数据"的底上，
  **且我们的"地板"里含着对手不付的成本**。
- **`blockDim` 历史上只扫过 16 / 20 / 24 / 48**（20 最优，48 ⇒ 21.50 µs），**从未测过 1 / 2 / 4 / 8**；
  而 c2/c8 的 `m` 只有 20 ⇒ B=20 时每核 1 条查询，延迟完全摊不掉。`blockDim` 是 host 一行、**零内核字节**。

### 16.7 方法论教训（`v1003` WA 的根因与"空覆盖"）

- `v1003-mix` 判题 **c3 WA（prec 0.5707，110.885 µs）**。根因：新臂的写回 `DataCopy`（MTE3）读的是
  **标量 `SetValue` 写过的 UB**，但**既没有 S→MTE3 屏障、也没有 V→S 屏障**，唯一的 `PipeBarrier<PIPE_ALL>`
  落在写回循环**之后** ⇒ 部分槽位读到陈旧/垃圾值。
- **更贵的是方法论失误**：那发之前的变异测试改的是 `CMPMODE::LE`→`LT`，而**老臂 `RadiusCellExact` 也用 `LE`**
  ⇒ 两个臂同时被改 ⇒ 7/8 黄金失败**完全由老臂解释**，对新臂是**零覆盖**。
  ⇒ **教训一：变异必须命中"新臂独占"的代码。教训二："新臂确实接管了"必须被证明，不能假定。**
- `v1004` 已按此改正（只变异新臂独占的 `Adds(d2,c0,-y0)` 符号 ⇒ 黄金 4/8 DIFF），
  并在 `NOTES.md` §10.2 诚实登记：`_suite_vec` 的 29 个用例里**没有一个**满足 `k>=64 && n>=8192 && m 大`
  ⇒ 新臂的本地 A==B 覆盖 = 0。**新规则：任何带收窄闸的包必须先报"哪几个用例真的走了新分支"。**

### 16.8 本地仿真器 / msopprof 的结论（`build/sim-prof/REPORT.md`）

- 那句"顶队用官方 CANN 仿真器 + msopprof 在本地做性能采集"**出处确实存在**：`wuooo339/JustKernel`
  的 `docs/judge-only.md`，标题「独立仿真与精选官测」。但**转述漏了三条决定性约束**：
  ① 真实仿真仍需 Linux/CANN Worker；② 已验收环境是 Ubuntu 22.04 / WSL2 + CANN 9.0.0 + **Ascend910B4**；
  ③ 原文自写「**CPU 仿真指标不换算成 NPU 耗时或官方分数**」。
  另：原文是"性能采集始终只有 1 **槽**"（并行度=1），详细采集**每类只挑一个最小代表点**。
- **能答一半**：`core*_instr_exe.csv` 每条物理指令一行 ⇒ **能直接数出"一个源码 op 展开成几条物理指令"（判 H2）**；
  但**没有任何 stall/等待 cycle 列**，H1 只能自己从 `trace.json` 推。
- **不能替代发炮**：模型 cycle，且 910B4 ≠ 我们的 910B3 ⇒ A/B 裁决权永远在真机。
- **一条被推翻的旧前提**：`build/env1/.../env_dump.log`（2026-11-18，一台 `npu-smi: command not found` 的 aarch64）里
  `msopprof` 与 `tools/simulator/*/lib/*.so` **都在** ⇒ **"没有 NPU 所以装不了"是错的**。
  本机若装，要补 WSL2 ＋ 整套 toolkit，估 **3~6 h** `[UNVERIFIED]`（无安装实测，纯估时）。
- **更便宜的替代（尚未执行）**：H2/H3 是**编译产物属性、与 shape 无关** ⇒ 在任一有 CANN 的机器上编出 `.o`，
  用 `msobjdump -d` **数物理指令条数**（约 10 分钟、零安装）即可判 H2；同一台机加 `--aic-metrics=TimelineDetail`
  可得**真 cycle**。

### 16.9 待核清单

1. 重发 `v940` 作同窗口基线（裁决 16.5）。
2. `blockDim` 小值扫描 1 / 2 / 4 / 8（16.6）—— host 一行、零字节。
3. `msobjdump -d` 数物理指令（16.8）。
"""


def ctrl_count(text):
    return sum(1 for c in text if ord(c) < 0x20 and c not in '\n\t')


def stats(name, text):
    print('%s: bytes=%d lines=%d CR=%d ctrl=%d sec16=%d'
          % (name,
             len(text.encode('utf-8')),
             text.count('\n'),
             text.count('\r'),
             ctrl_count(text),
             text.count('## §16')))


def main():
    with io.open(FACTS, 'r', encoding='utf-8', newline='') as f:
        old = f.read()
    stats('BEFORE', old)

    if '## §16' in old:
        sys.stderr.write('ERROR: FACTS.md 已存在 "## §16"，拒绝重复追加\n')
        return 2
    if '\r' in old or ctrl_count(old):
        sys.stderr.write('ERROR: 原文已含 CR / 控制字符，先人工处理\n')
        return 3
    if not old.endswith('\n'):
        sys.stderr.write('ERROR: 原文末尾不是换行，拒绝追加（会并进既有末行）\n')
        return 4
    if '\r' in SECTION or ctrl_count(SECTION):
        sys.stderr.write('ERROR: 待追加文本含 CR / 控制字符\n')
        return 5

    new = old + SECTION

    with io.open(FACTS, 'w', encoding='utf-8', newline='') as f:
        f.write(new)

    with io.open(FACTS, 'r', encoding='utf-8', newline='') as f:
        back = f.read()
    if back != new:
        sys.stderr.write('ERROR: 回读不一致\n')
        return 6
    if back[:len(old)] != old:
        sys.stderr.write('ERROR: 既有前缀被改动\n')
        return 7

    stats('AFTER ', back)
    print('APPEND OK: +%d bytes, +%d lines, head-of-append=%r'
          % (len(new.encode('utf-8')) - len(old.encode('utf-8')),
             new.count('\n') - old.count('\n'),
             SECTION[:12]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
