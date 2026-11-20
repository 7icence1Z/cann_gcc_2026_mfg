# -*- coding: utf-8 -*-
"""追加 FIRE_1119.md §4.75（E 项排除：跨核重复写 / 区间重叠）。"""
import io

P = r'build/overnight/FIRE_1119.md'
ADD = """
---

## §4.75 —— 11-19 12:0x **E 项排除：跨核重复写 / 区间重叠**（本地零成本定案）

「同一 `out` 槽被两次执行写」在单次启动下**不可能**，因为 `q0 = m·bid/bn` 的区间天然互斥且恰好铺满。
所以 E 只剩一种形态：**内核被以两个不同的块数各启动一遍**（MIX 下 AIC+AIV）。五条全部在代码层钉死：

| # | 事实 | 出处 |
|---|---|---|
| ① | **单次启动**：TU 级 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` ⇒ 不会被按 MIX 唤醒 AI Core | `v292:351`、`v293:367`、`v294` |
| ② | **分区互斥且铺满**：穷举 `m ∈ [1,300] × bn ∈ [1,400]` = **120,000 格**，每格 `Σ_bid 1{bid 覆盖 i} == 1` 全部成立，**0 例外** | 本地算术证明 |
| ③ | **写域两两不相交**：穷举 `(m,bn,k) ∈ 60×80×{1,2,4,8,32}`，任意两核的 `[q0·k, q1·k)` 不相交，**0 例外** | 本地算术证明 |
| ④ | **唯一驱动循环** `for (i = a.q0; i < a.q1; ++i)`；`slot = i·k`；`v292` kernel 共 **16 处写点**逐处核对，全部是 `o0[slot+c]` / `o1[slot+c]`、`c < k` ⇒ 没有一处用与 `i` 无关的下标 | `v292 kernel:132,153-210` |
| ⑤ | **`SetBlockDim(min(num_cores_aiv, m))`** ⇒ `bn ≤ m` ⇒ 每核至少 1 条查询（空区间由 `q0>=q1` 早退兜住） | `v292 op_host:70-76` |

**结论**：E 在代码层**不可能发生**。唯一残余形态是「平台把同一 kernel 跑两遍」，但它是确定性的、两遍写同样值 ⇒ **无害**。

**连带两条**：
1. `row1` 那三档读数（`v287 0.325` / `v288 隐含 ≈0.76` / `v292 0.45`）**不能**用「重复写」解释 —— 这条出口关闭。
2. 顺手复核了 `v293` 的 pad 分支：它也是 `o0[slot+c]` ⇒ `v293` 的 `0.08125` 与写位置无关，崩塌仍归到「扫描基址 `py`」。
"""


def main():
    with io.open(P, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    assert '\r' not in text, 'CR 残留'
    assert '§4.75' not in text, '§4.75 已存在'
    tail = '' if text.endswith('\n') else '\n'
    text = text + tail + ADD
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符 %r' % bad[:5]
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    data = open(P, 'rb').read()
    print('lines=%d bytes=%d CR=%d' % (text.count('\n'), len(data), data.count(b'\r')))


if __name__ == '__main__':
    main()
