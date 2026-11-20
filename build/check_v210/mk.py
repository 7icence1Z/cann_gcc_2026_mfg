# -*- coding: utf-8 -*-
import io, os

T = """# v210-statement 复核（lead，2026-11-17 21:05）

## 0. 结论（一句话）

**v210-statement 是另起一版"照题面"的独立实现，语义与已审计的 v202-faithful 完全等价；
但它过不了我们自己的提交门禁（S4/S6 双 FAIL），且它要检验的假设今天已经用 v173 打过了
（用例 1 = 0.95854，掉 199 个元素）⇒ 不建议占一发。**

## 1. 它是什么（逐行读的，不是听汇报）

- 文件：`op_kernel/radius.cpp`(134 行)、`op_host/radius.cpp`(131 行)、
  `op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`；4 个上传文件全部 LF（`\\r\\n` = 0）。
- 它与我们 172 个包**不是同一个代码族**：tiling 结构体是另一套字段
  （`referenceCount/queryCount/dimension/neighbors/referenceBatches/queryBatches/excludeDiagonal/queriesPerGroup/radius`），
  没有 `RadiusCoreArgs`、没有 `seg`、没有 `bx/by/isFp16`。
- 语义逐条（对照 `data/STATEMENT_MAP.md`）：

| 题面条款 | v210 实现 | 判定 |
|---|---|---|
| 查询按 i 升序 | `for (q = first; q < last;)` + 块内 `q` 递增 | 符合 |
| 批号由 ptr_y 定位 | `FirstBatch(py, queryBatches, first)` 二分 + `++batch` 单调 | 符合 |
| 禁跨 batch（闭窗） | `left = px[batch]; right = px[batch + 1];` | 符合 |
| `d2 <= r*r` 含等号 | `volatile` 分步算 `dx*dx`、`+dy*dy`、`+dz*dz`，全部 `<=` | 符合 |
| 剔除全局 `j == i` | `skip = excludeDiagonal ? q : -1; if (j != skip && ...)` | 符合 |
| first-K 扫描序截断 | `for (j = left; j < right && count < k; ++j)` | 符合 |
| 定槽位 `i*K` | `offset = q * k` | 符合 |
| `out[0,s]=i`、`out[1,s]=j` 全局号 | `out[offset+c]=q`；`referenceRow = out + queryCount*k`，`referenceRow[offset+c]=j` | 符合 |
| 未命中 `(-1,-1)` | `for (; count < k; ++count)` 两行都写 -1 | 符合 |
| `r = 0` 整段空 | `if (td.radius > 0.0f && ...) { left/right } else 0,0` | 符合 |
| 空 batch | 空 y 批 `stop <= q ⇒ ++batch`；空 x 批 `left == right ⇒ 不扫` | 符合 |
| 4 个文件 / workspace=0 | 4 文件齐备；`workspace[0] = 0` | 符合 |

⇒ **语义 = 闭窗 + 全局剔除 + 扫描序 first-K + `(-1,-1)` 填充 + `r>0` 门控 = v202-faithful 的同一格。**

## 2. 门禁实测

`python tools/pre_submit.py ops/radius/v210-statement --base ops/radius/v115-suffixlocal`

```
OK   [S1] pack_gate PASS（--strict-warn）
OK   [S2] 8 文件齐备，合计 13163 B
OK   [S3] 相对 v115 变化 4 个文件
FAIL [S4] 找不到 CORE 段标记 ⇒ hostsim 编不出 IO exe
FAIL [S6] kernel 与语义矩阵里任何一格都不逐元素全等 ⇒ 语义无法归因
RESULT: FAIL 不许提交
```

`找不到 CORE 段标记` 不是笔误：v210 的 `Scan()` 直接吃 `__gm__ const T*` 和 AscendC 类型，
**不可能**在 PC 上用 g++ 抽出来编译 ⇒ 它**永远**过不了 S4/S6，除非改写成我们那套
`RadiusCoreArgs` + `[CORE-BEGIN]/[CORE-END]` 约定——那就等于把 v202 重写一遍。
按 `AGENTS.md` 纪律 10（一个改动混多件事不许发）与教训 3（无本地对拍的读数不算证据），
**这一炮发出去，用例 2 的读数也无法归因**（没有任何本地等价物可以解释它）。

## 3. 平台侧新增风险（4 条，都有计数证据）

| # | 风险 | 证据 |
|---|---|---|
| R1 | `DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>` | 173 个包里**只有 v210 用**（其余 172 个都没有）⇒ 这条 API 在我们这套工具链上**从未编译过**；编译失败 = 整包 0 |
| R2 | host `InferShape` 主动 `SetDimNum/SetDim`，且 `ValidOutput` 失败时返回 `GRAPH_FAILED` | 173 个包里**只有 v210 设置维度**，其余 172 个（含全部 42 炮）都是空实现且输出能正确分配 ⇒ 框架按用例 spec 预分配 ▶ 这一改只增加"图构建期失败"的面 |
| R3 | `NeighborLimit` 在 InferShape 阶段读 `GetInt(1)`，取不到就退 32；若此时 attrs 不可见而真实 K≠32 ⇒ `SetDim(1, m*32)` 与预分配的 `(2, m*K)` 冲突 | 同 R2；自己造出来的失败面 |
| R4 | TilingFunc 里一串硬校验 `d != 2 && d != 3`、`y.GetDim(1) != d`、`out.GetDim(1) != m*neighbors`、`rx < 2`、dtype 比对 ⇒ 任一不满足即 `GRAPH_FAILED` | 已 Pass 的 42 炮**一条都没这些门** |

（另：`volatile` 分步 + 没有 4 点展开 + 结尾整 cache 刷盘，速度上大概率比 v115 的 36.6 µs 慢；
但在 Pass 之前速度不是矛盾。）

## 4. 为什么它这一炮"不值得"（不是"不好"，是"重复"）

- 同一格语义今天已经用 **v173-closedattrg** 打过：用例 1 = **0.95854**
  （掉 `0.95854 × 4800 = 4601` 个元素 = **199 槽**，奇数 ⇒ 不可能是"整查询被清空"，
  只能是有批满足 `px[b] < px[b+1] < N`，闭窗把 `[px[b+1], N)` 的命中切掉了）。
- v202-faithful 又已由 `audit202` 逐条审计（`build/audit202/REPORT.md`，23 条对拍、0 偏差），S6 PASS。
  ⇒ "题面闭窗"这个假设**已被两路独立证据否掉**，第三次打只会得到同一个 ≈0.9585。
- 而"闭窗"**必然**在用例 1 失败（已证用例 1 `bx >= 2 && by >= 2`）⇒ 它连用例 2 的门都进不去，
  **对 8/8 的贡献是 0**。

## 5. 建议

1. **不把 v210 排进今晚队列**（除非明确要求"留一发纯题面存档"）。
2. 若一定要留档：先做三件低风险修剪再发——① 删 `DataCacheCleanAndInvalid`；② `InferShape` 改回空实现；
   ③ 去掉 R4 的硬校验（保留 OpDef 默认值），使平台面回到 172 个已证包的水平。**语义一行不动。**
3. 若要的是"照题面的变体到底行不行"这个**结论**：结论在 §4，今天的 v173 就是答案；再发不增加信息。
"""

p = os.path.join("build", "check_v210", "CHECK.md")
with io.open(p, "w", encoding="utf-8", newline="\n") as f:
    f.write(T)
b = open(p, "rb").read()
print("written", len(b), "B  crlf=", b.count(b"\r\n"))
