# v991-probe-cellbar2x

**仪器探针（幂等放大器）**：要的是 c4 的 Δµs，用来切开建候选相位 355.8 µs 里的「向量算术」。
与 `v990-probe-cellload2x` 配对使用（装载 vs 算术两段斜率联立）。

## 唯一变量

`op_kernel/radius.cpp` L1642–L1655（`RadiusCellGroup` 的盒距离桶）整段包进 `for (rep<2)`：

```
+        for (int rep=0; rep<2; ++rep) {
         for (int d=0; d<DD; ++d) {
             auto v = d ? u.term : u.dist;
             Maxs(v,u.plane(d),lo[d],al);   ...   Mins/Sub/Mul[/Mul,Add]
         }
         Adds(u.work,u.serial,(float)st,al);
         CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
+        }
```

DD=2 时桶内 = **11 条满宽（al≈2048）向量 op + 6 道 `PIPE_V`**；`GatherMask` ×3 **不在桶内**
（它们会追加进 `u.packed(d)`，重复即污染语义，故刻意排除）。

**幂等性**：桶内所有写入（`u.dist`/`u.term`/`u.work`/`u.mask`）都只是 `u.plane(d)`、`u.serial`、
`lo/hi`、`st`、`a.r2` 的函数，而**这些量桶内一个都不写** ⇒ 第二遍把每个目标重算成逐位相同的值，
输出**逐字节不变**（5 门全绿）。

## 这不是已闭方向

- `v886-probe-chain2x` 放大的是一样形状，但放大的是 **`RadiusCellExact` 的每查询算术**（al≈288、
  512 次/核）；本包放大的是**建候选相位的盒距离**（al≈2048、20 次/核）——**量级与宽度都不同**
  （288 lane → 86 cycle/op；2048 lane → ? ），后者才是 355.8 µs 的主体。
- `v839-clampbox` 是**删** op（13→9），只给出边际价 371 cycle/op；本包是**加** op，给的是平均价里
  能归到算术上的那一份 ⇒ 两者相减就是「相位的非算术预算」（装载 + `GatherMask` + 标量环）。

## 预登记判据

c4 基线 **584.988 µs**。放大段 = 20 个 Group slab-iteration × 11 op = 220 op。
斜率换算：`P_C = Δµs × 1.8e9 / 220`（`PIPE_V` 按 `v886` 的成对实测（86 = roofline(op)+≈0）不计价）。

| Δc4 | P_C（cycle/算术op） | 判定 |
|---|---|---|
| **≥ +22%**（≥ 129 µs） | ≥ 1050 | 每个满宽 op 的真实价是 roofline（359）的 3 倍以上 ⇒ **相位贴顶，H2**：钱的唯一出路是「少发 op」= 换族 |
| **+6% ~ +9%**（35~53 µs） | 290~430 | 算术**就在 roofline 上** ⇒ 3.5× 完全不在算术里 ⇒ 钱在装载或 `GatherMask`（看 v990） |
| **≤ +4%**（≤ 23 µs） | ≤ 190 | 算术几乎免费（V 流水已被别的依赖遮住）⇒ 相位是延迟型 ⇒ **H1 方向** |
| −2% ~ +2% | ~0 | 物理上不可能（220 条真执行的满宽 op），出现即说明放大没进热路径或窗口坏了 |

其余七格：**c1/c2/c7/c8 应 ±2% 不动**；c5 若同臂会**同向放大**；c3/c6 视 `armWorth` —— 只做旁证。

## 落盘指纹

- 血统：`v940-c2vec`，内核 md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B
- 本包内核 md5 `A704D04BE610D674435402D6DD8B842D`，**134 238 B（+175 B）**
- 生成：`build/probe-residual/mk990_991.py`；**未发**
- 体积注记：旧参照上限 134 104 B 本包超 134 B；编译悬崖 ≈390 KB ⇒ 余量 256 KB。
- 门禁：`_suite_vec` 29/29、`_suite_cells` 8/8、`_suite_seg` 13/13、`golden_cmp` 8/8 逐字节相同、
  `_prefire_check` 0 err / 0 warn、`lint_aicore_cast` 0 处 —— **只证语义，不证性能。**
