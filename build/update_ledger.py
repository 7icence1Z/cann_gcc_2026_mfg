# -*- coding: utf-8 -*-
import io

p = r"ops\radius\LEDGER.md"
s = io.open(p, encoding="utf-8").read()
old = "| v11 | v07 + 批号查找 `<=` 改 `<`（numpy `searchsorted(side='left')` 语义，边界 query 归前一批） | 待判 | | | 见下 |"
new = "| v11 | v07 + 批号查找 `<=` 改 `<`（numpy `searchsorted(side='left')` 语义，边界 query 归前一批） | 49.163 µs | 0.9972916666666667 | 13 | 仍然分毫不差 ⇒ 批号侧也不是残差来源 |"
assert old in s, 'v11 row'
s = s.replace(old, new, 1)

s += """
## v11 之后的定论（17:47）

五次提交、四类完全独立的改动，`precision_ratio` 全部等于 **0.9972916666666667**（分母 4800 ⇒ 13 个元素）：

| 变体 | 类别 | 结果 |
|---|---|---|
| v08 | fp32 乘加融合（volatile 强制舍入） | 13，一位不差 |
| v09 | fp16 用例逐运算舍入（RNE，与 numpy 对拍 10000 样本 0 不一致） | 13，一位不差 |
| v10 | 判据 `<=` → 严格 `<`（精确等距对） | 13，一位不差 |
| v11 | 批号查找用 `searchsorted(side='left')` 语义 | 13，一位不差 |

⇒ 这 13 个元素**对「距离判据」和「批归属」都不敏感**，只能是纯粹的**输出结构**差异。
下一步（按可能性排序）：

1. **行 0 的填法**：golden 对未填满的槽位可能写 `(i, -1)` 而不是 `(-1, -1)`。这条与全部已测维度正交，
   只需改 fill 循环，是下一个最该试的单点改动；
2. **命中表顺序**：golden 若把「本批点」与「后续批点」分两段拼接，全局仍是升序，但一旦它原地排序就不同；
3. **K 截断差一**：某 query 恰好填满 K 时 golden 多写一个槽位。

## 910B4 复核（用户补充：机器是 910B4 而非 910B1）

* 本 kernel 全程 **AIV_ONLY + 标量**（`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`），不用 cube/Mmad
  ⇒ 910B4 与 910B1 的 AIC 数量/频率差异不影响正确性；
* `blockDim` 写死 8 并用 `GetBlockNum()` 取块数，8 ≤ 任意 B 系列的 AIV 数 ⇒ 不会被裁块；
* `workspace_bytes = 0`（`GetWorkspaceSizes(1)[0] = 0`）在 AIV_ONLY 下安全（eigh 已验框架不会 clearWorkspace）；
* 输出是 8 字节标量 GM 写，不触发 32 B 落盘粒度红线（改成 `DataCopy` 才会触发）；
* 结论：910B4 对本包**没有正确性风险**，只影响绝对耗时读数；榜单 tbest 与我的读数来自同一机池，可直接比。
"""
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ledger updated")
