# v470-uball —— 把 v392 的 `RadiusUballScan` 重新挂到现血统上（唯一“已证明但没并包”的 +0.88）

> **血统**：`ops/radius/v467-c3row0vec`（**当前纪录 23.47**），内核 md5 `DBA9BEE71B05E3D242FEE848CB0C8163`。
> 由 `build/mk470.py` 生成：`RadiusUballScan` 函数**逐字节**从 `ops/radius/v392-uballfast` 拷入
> （括号匹配抽取，206 行，一个字都不重打），唯一变量 = `RadiusRunRange` 里新增 2 行派发。
> **sid：未发。**

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` 的 `RadiusRunRange<DD,FP16>`：

```
   if (a.n >= 256) {
+      if (RadiusUballScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }   // fp32 臂
       if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```
fp16 臂同样一行（`<DD, true>`）。函数体本身是**已有真机 8/8 证据**的旧代码搬过来的。

## 2. 为什么是它（台账挖掘的直接结论）

`build/research/mining/REPORT.md` §4 把 218 炮逐格排了序，唯一的「已证明、可归因、却从没并包」的
真台阶是 **第 178 炮 `v392-uballfast` 的 c2 = 12.520 µs（−22 %，折算 +0.88 均分）**。
它的机制从没 rebase 到 v421/v431/v464/v467 这条血统上（那条血统的 c2 一路是 14–16 µs）。
`RadiusUballScan` 只在 `n <= NB(2048)` 时接管，而 c2 的 `n` 落在该区间 ⇒ 其余 7 格构造性 no-op。

## 3. 预期增益 `[UNVERIFIED]`

- 目标格 c2：14.9 → ~12.5 µs ⇒ 该格衍生分 +0.9~+1.0 ⇒ **均分 +0.10~+0.13**……
  **等等，先看这条**：第 178 炮那一发是「相对它自己的基线」读到的 −22 %，而 c2 在 v467 上已是 15.040 µs
  （历史最好 12.520 是老血统的读数）。若机制可搬运，c2 应回到 ~12.5 ⇒ c2 衍生分 25.76 → 29.4，
  **均分 +0.46**；叠上函数体自带的 UB 常驻可能让 c1/c7（`n<=2048` 不成立）零影响。
- **判据**：8 格全 Pass 且 c2 ≤ 13.5 µs ⇒ 机制成立、保留；c2 ≥ 14.5 µs ⇒ 搬运失败（老血统的收益来自
  当时别的因素），本线关闭；任何 WA/RE ⇒ 老函数与现血统的写端契约不兼容（重点怀疑 `RadiusPut` 在
  v464 之后被 burst 写端替换过），立即回滚。

## 4. 风险

1. 老函数用的是 v392 时代的 UB 槽（`oIX`/`oRAW`/`oQ*`）。v464 之后**只追加**了 `oW0/oW1`（在 `wEnd` 之后）
   ⇒ 老槽偏移应当没变，但**这一点没有本地仪器能证明**（`_suite_vec` 只看语义，不看偏移预算）。
2. `GrdChunk<DD>::NB` / `GRID_QMAX` 等编译期常量在两代里应当同值。
3. v465/v467 改过 `RadiusGridScan` 内部的写端；`RadiusUballScan` 走的是它自己的 `RadiusPut` ⇒
   两套写端并存，槽位归属仍按 `Process()` 的区间划分，理论上无冲突。

## 5. 本地门禁

`python -X utf8 -B build\_suite_vec.py v470-uball` —— 结果见下方（A 列无 `RADIUS_HAVE_VEC`、
B 列向量臂，29 例逐字节对拍）。填表在发炮前完成。

| 门禁 | 结果 |
|---|---|
| `_suite_vec.py` | 待填 |
