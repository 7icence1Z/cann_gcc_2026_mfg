# -*- coding: utf-8 -*-
"""build/asks 全部标记为永久作废（询问通道关闭）。README 重写，三份材料加抬头横幅。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
ASK = os.path.join(ROOT, 'build', 'asks')

README = """# build/asks —— 两问直询（**已永久作废，只作存档**）

> ## 🛑 作废声明（2026-11-19 00:3x）
> 用户 2026-11-18 23:5x：**「已知所有询问通道和选手交流都关闭」**。
> ⇒ 本目录三份材料（`ASK_1_ptr_endpoints.md` / `ASK_2_semantic_replay.md` / `PASTE_ONE.md`）**一个字都发不出去**。
> ⇒ **不要**再等回放、不要再为"拿不到回放"设计分支、不要把 `PASTE_ONE.md` 当成下一步。
> ⇒ 仪器只剩两样：**提交（每发一个标量）** + **本地 / CPU 分析**（tikicpulib 的 CPU UT）。
> 下面保留的是**当时的判断依据**；它现在的唯一价值是"为什么 `v272` 不值得一发"。

**状态（2026-11-18 18:5x 写，2026-11-19 00:3x 冻结）**

| 项 | 值 |
|---|---|
| 额度 | 11-18 用尽 50/50；11-19 用 2 发（第 93、94 炮），剩 48 |
| 当时的决定 | **不发炮**；`v272-ptrend` **撤销**（理由见下） |
| 两问现状 | **永久发不出去**（通道已关闭）。本目录只作存档 |

## 为什么撤 `v272-ptrend` —— **这一段仍然有效**，它是"别再发 `v272`"的依据

`v272` 把 `N/M` 的来源从张量 shape 换成 `ptr_x/ptr_y` 末项。题面 [`L267`](../../data/statements.md) 要求
`ptr_x[Bx] = N`、`ptr_y[By] = M` ⇒ **只要输入合规，这两个替换在算法上恒等（no-op）**，读数变化既可能是抽签噪声、
也可能是输入不合规，**不可归因**。同字节两发已经读过 `0.7125` / `0.53125`（`Δ = 0.18125`），噪声垫盖住了任何可能的信号。

更要紧的是 `M` 在我们自己的 kernel 里**身兼两职**：

| 位置 | 代码 | 必须用什么 |
|---|---|---|
| `row1` 基址 | [`op_kernel/radius.cpp:288`](../../ops/radius/v218-wrapscan/op_kernel/radius.cpp) `o1 = o0 + m*k` | **永远是输出 shape 的 `m`** |
| 分核查询区间 | [`op_kernel/radius.cpp:309-310`](../../ops/radius/v218-wrapscan/op_kernel/radius.cpp) `q0 = m*bid/bn` | 只有这里可以换成 `ptr` 界 |

若两处一起换，`row1` 会相对 `row0` 错位 `K` 个元素，两行逻辑区间重叠；若只换一处，又是两套 `M` 并用。
再加上 `ptr_x[Bx] > N` 时直接替换会读越界 ⇒ **收到的 WA 无法区分「原来的语义问题」与「探针自己制造的错位」**。

## 原计划的两问（**已失效**，仅存档）

1. **先问端点**（[`ASK_1_ptr_endpoints.md`](ASK_1_ptr_endpoints.md)）：两个布尔，0 成本。
2. **再要回放**（[`ASK_2_semantic_replay.md`](ASK_2_semantic_replay.md)）：一份 8×2 / 3×2 固定输入，只需回传 24 个 int64。
   本可一次裁决 **窗口 / 起点 / `row1` 坐标系 / 填充值 / 槽跨步（是否 `i*K+c`）/ `row0=查询号`** 六维。
3. 可选第二例（`ptr_x` 改一项）裁决 **`by > bx` 时怎么处理**，两候选在 q2 上差 8 个元素。

→ **这些都不会发生了。** 同样的六维只能靠真机提交一发一发换，或者靠 CPU UT 在本地直接看见。
"""

BANNER = """> 🛑 **本文件已永久作废（2026-11-19 00:3x）**：询问通道与选手交流**全部关闭**，这两问发不出去。
> 保留原文只为**存档**（记录我们曾经想确认什么）；**不要**把它当成可执行的下一步，也不要再据此设计分支。
"""

# 1) README 整篇重写
p = os.path.join(ASK, 'README.md')
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(README)
print('README.md 重写 %d B' % len(README.encode('utf-8')))

# 2) 三份材料加横幅
for name in ['ASK_1_ptr_endpoints.md', 'ASK_2_semantic_replay.md', 'PASTE_ONE.md']:
    p = os.path.join(ASK, name)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r' not in t, name
    if '本文件已永久作废' in t:
        print('  %-26s 已有横幅，跳过' % name)
        continue
    lines = t.split('\n')
    assert lines[0].startswith('# '), (name, lines[0][:40])
    out = lines[0] + '\n\n' + BANNER + '\n'.join(lines[1:])
    bad = [c for c in out if ord(c) < 0x20 and c != '\n']
    assert not bad
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('  %-26s +%d B' % (name, len(BANNER.encode('utf-8'))))
