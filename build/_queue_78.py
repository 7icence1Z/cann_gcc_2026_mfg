# -*- coding: utf-8 -*-
"""给 QUEUE_1120.md 追加 §7.8：RadiusGridScan 的真实结构 + QM 杠杆。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8').read()
assert '\r' not in t
before = len(t.encode('utf-8'))

ADD = """
### 7.8 `RadiusGridScan` 的真实结构（2026-11-20 04:45 逐行读定）

**它不是空间网格，是「整段稠密向量扫」。** 名字里的 `grid` 是历史遗留（v332 的桶网格），v340 的实际结构在 `op_kernel/radius.cpp:941` 起：

1. `L1074` / `L1077` 建**一次**索引表（`ixs` 是 `int32_t`，给 `GatherMask`；`ix` 是 `uint32_t`，给 `Gather`），位置在轮循环**外面** ⇒ **没有「逐轮重建网格」这件事**（我先前的说法作废）。
2. `L1083` `for (qbase = qs0; qbase < qs1; qbase += QM)`：每轮只驻留 **QM = 512** 个查询的 `qy0 / qy1 / qy2 / qct / qfl`。
3. `L1098` `for (nbase = 0; nbase < n && remain > 0; nbase += NB)`：**每轮都把全部点重新读一遍**（`remain` 是逐查询 done 位的早退）。

⇒ **MTE2 流量 = ⌈m_c / QM⌉ × n × DD×4 B**，其中 `m_c` = 本核分到的查询数。
⇒ **QM 放大是这个包上线后的第一个廉价杠杆**：每多驻留一个查询只要 **16 B**（DD=2：`qy0/qy1/qct/qfl` 各 4 B；DD=3 再多 4 B）。
   - v340 的 UB DD=2 实测 **145152 B**（上限 198656 B，73%）；`QM` 512→2048 只多 **24 KB** ⇒ 约 86%，放得下，但**会重排 UB 布局**（按纪律必须与同夜基线逐格比）。
   - 真实收益取决于 `m_c`：**`m_c ≤ 512` 时收益为零**（本来一轮就扫完）。所以**先看第 147 炮的读数形态再决定，不许盲调**。
   - `m_c ≈ m / 核数`；而 c4 / c5 的 `m` 至今仍是 `[不确定]`（见 `AGENTS.md` 未决项清单）。

**这条同时解释了 5 倍从哪来**：v332 是「每候选 5 cycles 标量散列」，v340 是「一条向量指令覆盖 `NB` 个点」（0.047 cycles/元素）。**换掉的不是扫描遍数，是每条指令的吞吐。**
"""

t = t.rstrip('\n') + '\n' + ADD
assert '\r' not in t
io.open(P, 'wb').write(t.encode('utf-8'))
after = len(t.encode('utf-8'))
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('before %d after %d delta %+d ctrl %d' % (before, after, after - before, len(ctrl)))
