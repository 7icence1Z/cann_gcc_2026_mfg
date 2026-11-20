# -*- coding: utf-8 -*-
"""按用户判定：v263-kmeter 作废（采样类探针无法分离 K 与活率）；
   在 worstcase REPORT 与 AGENTS 候选表里登记。"""
import io

# ---------- 1) v263 NOTES：顶部加作废块 ----------
P = 'ops/radius/v263-kmeter/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
HEAD = '# v263-kmeter —— 只标记"每个查询的首槽"：直接读出 `K`，并验收"槽跨步 = `K`"这个公共前提\n'
assert t.startswith(HEAD), t[:80]
VOID = '''> ## ⛔ 本包**已作废，不要发**（2026-11-18 15:0x，用户判决 + 下面这条反例）
>
> 本炮的读数同时依赖 **`K`** 和 **首槽活率 `f₁`**：`p = f₁·m/(2·m·K) = f₁/(2K)` —— **两个未知量一个方程**。
> 反例：`K = 2, f₁ = 42.5%` 与 `K = 4, f₁ = 85%` **都读 `0.10625`**。
> ⇒ 价格：`K` 不是 2 的幂、或首槽不是均匀 85% 活（第 36 炮已证 `[0,3m/8)` 内是 93%），读数就会错档而**看不出来**。
> ⇒ 结论：**任何"每查询采 C 个槽"的探针都只有形状 `p = f_C·C/(2K)`，`f_C` 与 `K` 天生纠缠，采样法测不了 `K`。**
>
> **`K` 更直接的验收方式**（不花额度）：host 里用输出实宽反推——`v210-statement/op_host/radius.cpp:71` 已有
> `out.GetDim(1) == m * neighbors` 的形状校验；把它做成"K 以形状为准"的自洽实现，比打采样炮硬。
> 本节以下内容保留为**设计记录**，不构成可发射的预测。

'''
t = t.replace(HEAD, HEAD + '\n' + VOID, 1)
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print(P, '->', len(t.encode('utf-8')), 'B')

# ---------- 2) worstcase REPORT：候选表加 ⛔ + 新增 §7 ----------
R = 'build/worstcase/REPORT.md'
r = io.open(R, encoding='utf-8', newline='').read()
OLDR = '''| **`K` 计**（只标记每查询首槽 `c == 0`） | `p = 0.425/K`：直接读出 `K`；读数不在网格上 ⇒ **P1 破** ⇒ 7 发尺子全部作废 | [`v263-kmeter`](../../ops/radius/v263-kmeter/NOTES.md)（门禁 PASS，待发） |'''
NEWR = '''| ~~**`K` 计**（只标记每查询首槽 `c == 0`）~~ | **⛔ 已作废**：读数 `p = f₁/(2K)`，`f₁`（首槽活率）与 `K` 纠缠；`K=2,f₁=42.5%` 与 `K=4,f₁=85%` 同为 `0.10625` ⇒ 采样法测不了 `K`（见 §7） | [`v263-kmeter`](../../ops/radius/v263-kmeter/NOTES.md)（作废，**不发**） |'''
assert r.count(OLDR) == 1
r = r.replace(OLDR, NEWR)
OLDR2 = '''| **复现炮**（原样重发 `v260`） | 尺子自身重复读数误差；`0.175` vs `0.1625` 直接裁决 H-A/H-B | [`v262-q2rep`](../../ops/radius/v262-q2rep/NOTES.md)（门禁 PASS，待发） |'''
NEWR2 = '''| **复现炮**（原样重发 `v260`） | 读数变 `0.1625` ⇒ **同包波动已达 4 槽**，直接证明我们用来分开 H-A/H-B 的幅度就是噪声；读数仍 `0.175` ⇒ **只能说明两次一致，给不出噪声上界，也不裁决死槽位置** | [`v262-q2rep`](../../ops/radius/v262-q2rep/NOTES.md)（门禁 PASS，**仅在仍要用锚点读数决策时才值得花一次**） |'''
assert r.count(OLDR2) == 1
r = r.replace(OLDR2, NEWR2)
r = r.rstrip('\n') + '''

## §7 为什么采样类探针测不出 `K`（登记下来，别再犯）

任何"每查询采 `C` 个固定位置的槽、写 `row0 = i`、其余写 `-3`"的探针都有

```
p = f_C * C / (2K)        f_C = 被采样 C 槽的活率，K = 判题 max_num_neighbors
```

两个未知量、一个方程 ⇒ **`K` 与 `f_C` 天生纠缠**。我原先写 `p = 0.425/K` 是偷偷把 `f_C` 设成了全局活率 `0.85`，
而第 36 炮已经证明 `[0,3m/8)` 内的活率是 `0.93` 而不是 `0.85`。反例：`K=2` 配 `f_C=42.5%` 与 `K=4` 配 `f_C=85%` 读数完全相同。

⇒ **要么用一条"活率已知且由独立机制保证"的窗口**（那等于又打一发尺子），**要么完全不走分数**：
`K` 应改从**输出形状**自洽地取（`K = out.shape[1] / M`，host 侧可读，见 `v210` 的行 71 校验），
此时"我们的槽跨步是否等于判题的 `K`"由构造保证，不再需要打得出来。
'''
assert not [c for c in r if ord(c) < 0x20 and c not in '\n\t']
io.open(R, 'w', encoding='utf-8', newline='\n').write(r)
print(R, '->', len(r.encode('utf-8')), 'B')
