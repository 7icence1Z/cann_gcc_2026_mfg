# -*- coding: utf-8 -*-
"""追加 §7.10.11：第 152 炮的**预登记**（读数怎么解释，尤其"没变快"不能读成"稠密臂无用"）。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '### 7.10.11' not in t

ADD = '''
### 7.10.11 第 152 炮预登记：**"没变快"有两种解释，先分清再下结论**

写下这条是因为刚查到一个**尚未被任何一炮触及**的成本项：

`RadiusPut`（`v354` L197–202）是**逐槽标量 int64 写**，而且每次写都要过 4 次区间比较：

```cpp
if (s >= a0 && s < b0) { o0[s] = vi; }
if (s >= a1 && s < b1) { o1[s] = vj; }
```

外层取出循环也是**逐元素标量读** `ixs.GetValue(t)`（L1143）。
⇒ **c3–c6 的耗时有两个独立的成分**：
1. **扫描成分**（每条查询 × 每块 2048 点 × 3 平面向量）—— 第 152 炮改的就是它（把逐候选标量复核换成向量比较 + 位压缩）；
2. **写盘成分**（`m × K` 个槽 × 2 行 × 标量 GM 写 + 4 次比较）—— **第 152 炮一个字没动**。

于是第 152 炮的读数有四种形态，解释**完全不同**：

| 读数形态 | 结论 | 下一发 |
|---|---|---|
| c3–c6 全部大降（k ≤ 0.2） | 扫描成分主导，稠密臂成立 | 直接扩到 c1/c7，并开始压写盘 |
| c3 降、c4/c5/c6 几乎不动 | **写盘成分随 `m·K` 主导**（c3 的 `m·K` 最小） | **不许读成"稠密臂无用"**；下一发 = 写盘向量化 |
| c3–c6 全部几乎不动 | 稠密臂的固定开销（每查询重建 `ixs` + `PipeBarrier<PIPE_ALL>` + `GatherMask`）盖住了收益 | 下一发 = 去掉每查询重建 / 换 `DataCopyPad` 写出 |
| c3 `WA` | 稠密臂语义错（槽号 / 自剔除 / 截断） | 单点定位，不发性能炮 |

**写盘向量化的可行性已在官方代码里被证明**：官方 `DataCopyPad(outTempGm[off + numOutputPoints], indexXTensor,
{1, selectCnt * sizeof(float), 0, 0, 0})` —— `blockLen` **不是** 32 B 的倍数、目标偏移 **也不是** 对齐的，
照样真机跑通 ⇒ **"逐槽标量写"不是硬约束，可以整段换成 `DataCopyPad`**。
我们的输出是 int64 两行（`o0`/`o1`），换法是：UB 里攒 `int64` 行 → `DataCopyPad` 出去，
**但仍要守住 32 B 写粒度的老账**（`AGENTS.md` §4①：`Duplicate`/向量写按 32 B 落盘，行跨步必须是 8 个 `int32` 的整数倍）。
⇒ 这条改造要**单独立项 + 单独一发**，不许和扫描改造混在一起（否则读数不可归因）。

> 一句话：**第 152 炮只回答"扫描成分改得动吗"。写盘成分是另一笔账，别混着读。**
'''

out = t.rstrip('\n') + '\n' + ADD
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('QUEUE_1120.md -> %d B' % len(out.encode('utf-8')))
