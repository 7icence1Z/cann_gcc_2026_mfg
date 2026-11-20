# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
add = '''
---

## 2026-11-20 01:00 现状刷新（本节覆盖上面的队列，上面的表只作历史）

| 炮 | 包 | 读数 | 结论 |
|---|---|---|---|
| 137 | `v326-vecgate` | 8/8 `Pass`，8 格 µs 与 136 炮逐格相同 | **向量段没进真机构建**：判据 `!defined(__aicore__)` 恒假（CANN 把 `__aicore__` 定义成宏） |
| 138 | `v326b-vecgate2` | **`Runtime Error`**（用例 1），整表作废 | **判据修复成功**（`[CORE-BEGIN]` 之外的 `#define` 生效），向量段首次真机执行；RE 原因本地不可见 |
| 139（待发） | `v327-vecgate3` | 预登记见包内 §8.3 | 把 6 个 RE 候选逐个做成"猜错也不致命"：索引表退回 `SetValue`、gate 用**双假设 OR**（计数型/位型 mask × `2r`/`8r` 落点）、`VEC_QB` 32→16、每块 `Duplicate(1e30)`、块序改回升序 |

**节奏**：第 138 炮 00:47:40 vs 137 炮 00:37:05 = **10.6 min**，违反过夜 ≥30 min 的硬规矩（已记进 FIRE §4.108）。
⇒ 第 139 炮最早 **01:17:40**；此后每发 ≥30 min。

**新的优化版图（按"动的是哪一格"分，不再按分数排）**

| 机制 | 覆盖格 | 状态 |
|---|---|---|
| fp32 向量门控（`v327-vecgate3`） | c1 c4 c6 | 已做好、门禁 PASS，等真机读数 |
| fp16 向量门控（`v328-vecgate-fp16`，子代理 `f2-fp16gate` 在做） | c3 c5 c7 | 进行中；用户判据：c1/c7 在榜上是同一档 ⇒ c7 必须用 c1 同一套机器 |
| seg 三段门控（`build/research/vecseg/DESIGN.md`） | c2 c8 | 设计完成，未实现；`n>9536` 需 chunked |
| 写侧 DMA 块化（`v329-dmawrite`，子代理已交付，门禁 PASS） | c1 c7 c3–c6 | 交付；写侧不是 100 ms 格的主因，**不单独占一发**，与下一个"扫描单价"包合并 |
| µs 格固定开销（`v330-launch`，子代理已交付） | c1 c7 | **实测仅 0.336%**（扫描占 99.6%）⇒ 判为无效，不占发 |
| fp16 解码去分支（`v327-halfdecode`，子代理已交付） | c3 c5 c7 c8 | 只在输入含 fp16 **次正规**时才有收益，且上界 ~1.15×；零风险卫生改动，**不单独占发** |
| 8 点掩码展开（`v328-bitmask`，子代理已交付） | 只对 c1 c7 | 指令量 +23%/+36%，6/8 格是 no-op；**不单独占发** |

**并行子代理（都不许发炮、不许 git）**：
`f1-reaudit` 审 v327 向量段的真机非法访存风险 + 出二分梯子；
`f2-fp16gate` 做 fp16 向量门控包；
`f3-hypmatrix` 在本地模拟器上证明"门是超集 ⇒ 输出不变"在 {mask 语义 × 落点语义} 的每种组合下都成立（排除 WA 类风险，只剩 RE 需真机）。
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md 字节 =', len(t.encode('utf-8')))
