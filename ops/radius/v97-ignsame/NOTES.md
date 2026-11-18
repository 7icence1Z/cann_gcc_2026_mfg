# v97-ignsame —— 全量窗 + **按 attr 剔除全局 `j == i`**（单变量：只加剔除）

## 为什么这一发排第一

题面 `data/statements.md` 的三行逐字契约：

- 第 254 行：「剔除条件 = **x 的全局序号等于查询全局序号 i**（同一 batch 内即 `j = i - ptr_x[b]`；多 batch 时批内 j 不等于批内 i）」
- 第 279 行：`ignore_same_index` = 「**跳过 `j == i` 的索引对**」
- 第 257 行：`out[1, s] = 参考索引 j`（全局）

而本仓此前所有包都**没有**正确做过这一条：v22 干脆 `ignSame = false`（不剔），v23 的判据写成
`(j - xb) == i` 且 `xb = segOff ≠ 0`（等于在剔 `j == i + xb`，**差一个偏移**）——这正是 v23 给出
**精确 0.50000**（row0 全对、row1 全错）的机制。

## 改动（相对 v22，只有两行）

```cpp
args_.seg = false;                          // 全量窗：平台已证 golden 不用 ptr_x 定窗口
args_.ignSame = (td.ignoreSame != 0u);      // 按属性剔除（不再硬写 false）
```

`seg = false` ⇒ `xb = 0, yb = 0` ⇒ 既有判据 `(j - xb) == (i - yb)` 自动退化成**全局 `j == i`**，
不需要动扫描循环。

## 用例 1 为什么零风险

平台已把用例 1 的 `ignore_same_index` 钉死为 **false**：v21/v22 的 `seg = (td.ignoreSame != 0u)`
在用例 1 上 Pass ⇒ 该分支没进 ⇒ ign=0 ⇒ 本包的 `ignSame` 恒 false ⇒ 与 v22 逐位相同。
（v18 的"无条件切批"WA 0.9585 是这条推理的另一半。）

## 预期与读法（预先登记）

| 平台结果 | 含义 | 下一发 |
|---|---|---|
| 用例 2 → **1.0**（Pass） | 契约读法成立；同一发会继续跑用例 3–8 | 直接看 3–8 是否一次全过 |
| 用例 2 ≈ 0.5–0.57 | 剔除不是 case 2 的缺口 ⇒ 转 v99（`d2==0` 守卫）/ v98（批内号） | v99 |
| 用例 1 WA | 不可能（ign=0 ⇒ 逐位等同 v22）；若出现说明 ign≠0，需重读 | — |

## 本地门禁（务必带 FULLSKIP，否则驱动会把 `a.seg` 写成 `c.ign` 覆盖全量窗）

```
RADIUS_SEG=1 RADIUS_BXMODE=0 RADIUS_FULLSKIP=1 RADIUS_POLICY=full
→ 519 用例 0 处不一致；题面样例 PASS
```

> 更正：此前台账把"28 处"当成参考固有偏差，实测 v96/v97/v91/v23 在**未加 FULLSKIP** 时都是 **60**
> （v98 是 28 且全是 row0），28 只是"驱动 seg 与包语义不一致"的产物，不是不可约的参考偏差。
