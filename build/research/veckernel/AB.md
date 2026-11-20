# v326 向量门控路径 —— 本地 A/B 规格（build/research/veckernel/AB.md）

> 本文件只描述**怎么对拍**，不含实现。kernel 在 `ops/radius/v326-vecgate/`，由 lead 持有。
> 本地模型 = [`vec_shim2.h`](vec_shim2.h)（`build/vec_shim.h` 的拷贝，**只改 `WholeReduceMax` 的 dst 落点**，
> 逐行差异见 [`_shim_diff.txt`](_shim_diff.txt)）；复现程序 = [`repro_wholereducemax.cpp`](repro_wholereducemax.cpp)，
> 输出存于 [`repro_out.txt`](repro_out.txt)。

---

## 0. 一句话

对同一份输入跑**三份实现**——`oracle`（朴素 O(m·n) 逐查询逐点）、`A = vecgate 0`（v325 标量原路径）、
`B = vecgate 1`（向量门控路径）——要求 `memcmp(A,B) == 0` **且** `memcmp(oracle,A) == 0`。
判据是**逐字节相等**，不是"分数/时间"。任何一格不等即 FAIL，**不许**用"差 1 个元素大概是边界"糊过去。

## 1. 开关怎么放（A/B 的最小侵入形态）

- tiling 结构体末尾追加 `uint32_t vecgate`（**只追加**，前缀与 v325 逐字节同 ⇒ 老包行为不变）。
- kernel 里 `args_.vecgate = (td.vecgate != 0u)`，`RadiusCoreArgs` 里给 `bool vecgate = false;`（默认关，
  本地 harness 不写它就退化成 v325 ⇒ 现有 `tools/radius_hostsim.py` 的 519 条用例全部保持原读数）。
- 分发点必须在 `Process()` 里、**[CORE-END] 之后**（`[CORE]` 段被 hostsim 单独抽出编译，里面不许出现
  `LocalTensor`/`TPipe`/`TBuf` 任何标识符）。
- 形态：

```
if (!fp16 && args_.vecgate && !args_.seg && args_.n >= 512) {
    const bool vok = d3 ? RadiusVecGateRun<3>(args_, s0, s1) : RadiusVecGateRun<2>(args_, s0, s1);
    if (vok) { return; }
    // 返回 false ⇒ 不 return，继续往下走 v325 标量路径**原地重算**
}
```

- **回退必须安全**：`RadiusScanQuery` 对每个查询都从 `cnt = 0` 重扫并把 `[cnt, k)` 全填 `(-1,-1)`，
  ⇒ 它对同一份输入是**幂等**的：向量路径先写了一半再回退，最终状态 = 纯标量结果。
  这一条是 A/B 的第 5 条硬断言（见 §3）。

## 2. 对拍矩阵（建议直接照抄，约 1.1k 组）

| 维度 | 取值 | 为什么 |
|---|---|---|
| `n` | **511 / 512** / 513 / 1024 / 1025 / 4096 / 8192 | 512 是门控边界：`511` 必须**一格都不进向量路径**（反向断言），512 起进 |
| `d` | 2 / 3 | `Gather` 的三列 base = 0/4/8 字节；`d=3` 才有第三列 |
| `k` | 1 / 4 / 64 | `k=1` 让"收满即停"最早触发；64 覆盖 `k>=64` 那一档 |
| `r` | 0 / 0.3 / 1.0 / 1e30 | `r=0` 走 `r<=0` 整段 `(-1,-1)`；1e30 ⇒ `r2=inf`（全命中）；0.3/1.0 正常 |
| `ignSame` | 0 / 1 | `ign` 版把 `y[i]` 设成 `x[i]` ⇒ 有一个**必然被剔除**的 0 距离点 |
| `m` | 1 / 7 / 8 / 9 / 12 / 17 | 覆盖"查询组宽 8"的取整边界（1、7、8、9）与多组（12、17） |
| 命中密度 | 稀疏 <10 命中 / 中 / 近乎全命中 | **必须按实测命中数分类上报**（不许自己宣称）；稀疏档才是门控真起作用的地方 |
| `qblk` | 0 / 2 / 4 / 8 | host 会真的下发 qblk，A 侧必须覆盖它（v325 已证 qblk 与逐查询扫描逐字节同，这里顺带复核） |

补充两组**专项**（各 40–60 组，成本很低但杀伤力最大）：

- **贴边/等号**：把点精确放在 `d2 == r2` 上（`x = (r, 0, 0)`，`r ∈ {0.5, 1, 2}` ⇒ `0.25/1/4` 在 float 里精确），
  以及 `nextafter(r, +inf)` 的"刚好出界"点。**`<=` 与 `<` 在这一格才分得开**
  （v117b 就是 `clamp(r²-d²,0,1) > 0` 把 `d²==r²` 判掉了）。
- **多核写归属**：把 `m` 切成 2 段，各自带自己的 `row0/row1` 写守卫区间（模拟 2 个核），
  要求"并集"与单核 oracle 逐字节相同、且**守卫外没有被写过**（缓冲区预填 `0` 后检查）。

## 3. 除逐字节相等外，还必须断言的 5 件事

1. **边界否定断言**：`n = 511` 时向量入口的计数器必须为 `0`（不是"输出相等就行"——
   相等可能只是因为它碰巧也对）。同理 `d=2/3`、`k` 的每一格都要能说出"它走的是哪条路"。
2. **三档命中密度都真的取到**：每格用 oracle 统计 `hits = #{i,j: d2<=r2, !(ign&&j==i)}`，
   按 `hits < 10` / `10 <= hits < 0.5·min(k,n)` / 其余分桶，桶计数全部 > 0 才算覆盖到。
3. **门是超集**（随时可加的一次性自检）：第一块里对每个点算精确 `d2`，凡标量判据命中者
   必须有 `tt > 0`（`tt = clamp(r2s - d2, 0, 1)`）。不满足 ⇒ 立即返回 `false` 回退。
   `r2s = r2 * 1.01f + 1e-30f`，1% 松量远大于 fp32 的相对误差量级，这条是"永远不会漏"的机器化证明。
4. **收满即停**：`k=1` + 密集命中格，向量侧写出的槽数必须是 `m`（每查询 1 个），
   且第 2 个命中点**没有被写进**下一槽（用哨兵 `-2` 预填缓冲验证）。
5. **回退幂等**：人为让向量路径在**第一组查询写完之后**返回 `false`（编译期宏 / 调试开关），
   要求最终输出仍与纯标量逐字节相同。这一条验证"半成品 + 标量重算 = 纯标量"。

## 4. 本地模型**不能**证明的四件事（发炮前必须知道）

| # | 未证语义 | 本地模型现状 | 真机风险 | 兜底 |
|---|---|---|---|---|
| 1 | 32 B 写粒度：`Duplicate`/向量写按 32 B 落盘，不按 `calCount` 截断 | 桩是逐元素的，**完全没有对齐规则** | 基址非 32 B 对齐 / 计数非 8 的倍数 ⇒ `ACL 507035` vector core exception（上届炸过 4 次） | 所有 `Duplicate`/`Gather` 的 dst 基址取 32 B 对齐、计数取 8 的倍数；尾块要么整块填哨兵（`VEC_FAR = 1e30`）而不是只填 `[n, np)` |
| 2 | `DataCopy` 尾块**越读** GM | 桩按 `count` 精确读 | 尾块 `nf8 = round_up(mm*DD, 8)` 最多多读 28 B | 依赖"Ascend 张量按 32 B 分配"（v133 同款假设）；无法本地证 |
| 3 | `WholeReduceMax` 多 repeat 的**落点** | ✅ 已按 `2*r`/`2*r+1` 建模（[`vec_shim2.h`](vec_shim2.h) + §5 证据） | 若真机是别的排布 ⇒ 门控读错 ⇒ **漏命中（少写槽）** | 门控读法做成"值槽或索引槽任一 > 0 即开块"：值槽正数、索引槽是 0 或极小的正数（位型 0..63 当 float 读 ≈ 1e-44），**两种排布下都只会多开块、不会少开**；多开只花时间，正确性由逐点精确复核兜住 |
| 4 | `Gather` 的 `srcOffset`/`srcBaseAddr` 单位 | 字节域（4 处仓内实证，见 §5） | 若是元素域 ⇒ 解交错整片错位 ⇒ 少写槽 | 首块做**自检**：解交错后取 3 个点与 GM 标量直读逐位比对，不等就返回 `false` 回退（成本可忽略，一次性） |

> 另：`SetValue/GetValue`（标量）与之后的 `DataCopy`/向量读之间需要
> `SetFlag/WaitFlag<HardEvent::S_MTE3>`（GM 方向）或 `S_V`/`V_S`（UB 内方向），
> 仓内实证：`refs/others/code/op_kernel/pinv_cube_residual.h:86-89`、
> `refs/others/1_submission_1060506pinv/code/op_kernel/pinv_dsl_common.h:1118-1124`。
> 少一对 flag 本地**永远全绿**，真机会读到旧值 ⇒ 这类必须靠"照抄 refs 的 flag 三明治"而不是靠对拍。

## 5. 已确认的 API 语义（含 file:line，供 kernel 侧引用）

**① `WholeReduceMax` + `ORDER_VALUE_INDEX` + `dstRepStride=1` ⇒ 每 repeat 占 2 个元素**

```
值 = dst[2*r*dstRepStride + 0]      索引 = dst[2*r*dstRepStride + 1]（**uint32 位型**，要 ReinterpretCast<uint32_t>() 读）
```

- 文档：`dstRepStride` 单位为"两个元素的字节数"（float ⇒ 8 B/repeat）
- 仓内真机实证（四处独立，比文档更硬）：
  - `refs/others/code/op_kernel/pinv_stable.h:1146-1147` — `red.GetValue(chunk*2)` / `red.GetValue(chunk*2+1)`
  - `refs/others/code/op_kernel/pinv_stable.h:1130-1132` — 多 repeat 之后尾块从 `red[chunks*2]` 接着写
  - `refs/others/code/op_kernel/pinv_pipeline.h:347` — `summary = 0x5555 & ((1<<(chunks*2))-1)`，只取偶数 lane 的值
  - `refs/others/code/op_kernel/pinv_pipeline.h:348-349` — `chunk = bits/2`，索引字段本身以 2 元素为步
- 复现：`repro_wholereducemax.cpp` 的 `[B]` 段 —— 只在 `r=3, lane 7` 注入尖峰，
  新落点读到 `gg[6]=5.0`、`gg[7]=bits(7)`；旧落点 `gg[24]` 恒 `-1` ⇒ **整块被关掉、命中丢失**。

**② `Gather` 的 `srcOffset` 与 `srcBaseAddr` 都是字节域**（相对 src 的 UB 基址）

- `refs/others/code/op_kernel/linalg_pinv.cpp:63` — `indices.SetValue(i, i * pitch * sizeof(float));`
- `refs/others/code/op_kernel/linalg_pinv.cpp:67` — `Gather(norms, matrix, indices, column * sizeof(float), n);`
- `refs/others/code/op_kernel/pinv_pipeline.h:340,343` — `Muls(offsets, offsets, int32_t(pitch*4), ...)` 后
  `Gather(v, a, indices, (p*pitch+p)*4, remaining)`
- 元素下标 = `(base + offset) / sizeof(T)` ⇒ 第 2 个分量基址 `+4`（float），第 3 个分量 `+8`。

**③ `Cast` 的 fp16↔fp32 舍入模式名**：`AscendC::RoundMode::CAST_NONE`

- `refs/others/code/op_kernel/pinv_dsl_half_pipeline.h:16-17` —— 两个方向都用 `CAST_NONE`：
  `hp_float`: `Cast(d_float, a_half, RoundMode::CAST_NONE, n)`；
  `hp_half` : `Cast(d_half, a_float, RoundMode::CAST_NONE, n)`
- 其它可用值（同仓出现）：`CAST_RINT`（四舍六入五取偶）、`CAST_FLOOR`、`CAST_RINT` 用于 float→int。
  `refs/others/code/op_kernel/pinv_dsl_common.h:2701,2703` 也有 `CAST_NONE`/`CAST_RINT` 的分支。

**④ `SetValue`/`GetValue` 之后的同步**

- 之后要 `DataCopy`（UB→GM，MTE3）：需要 `SetFlag<HardEvent::S_MTE3>(0); WaitFlag<HardEvent::S_MTE3>(0);`
  - `refs/others/code/op_kernel/pinv_cube_residual.h:86-89`（`SetValue` → `S_MTE3` → `DataCopyPad`）
  - `refs/others/1_submission_1060506pinv/code/op_kernel/pinv_dsl_common.h:1118-1124`（`V_MTE3` + `S_MTE3` + `MTE3_V` 三明治）
- 之后要在**标量侧读向量结果**（`tt`/`gg`）：`V_S`；之后向量要覆盖标量刚写过的 UB：`S_V`
  - `refs/others/code/op_kernel/linalg_pinv.cpp:26-27` 把它封装成 `VS()` / `SV()` 两个宏，全仓通用
- 漏了这些 flag：本地桩**永远全绿**（桩里 `SetFlag/WaitFlag` 是空函数），真机是静默的脏读。

## 6. 怎么跑

```
# 模型自检（复现 WholeReduceMax 落点）
g++ -O2 -std=c++17 -o build/research/veckernel/repro_wholereducemax.exe ^
    build/research/veckernel/repro_wholereducemax.cpp
build/research/veckernel/repro_wholereducemax.exe

# 例：A/B 驱动的编译形态（[CORE] + [VEC] 两段抽出来拼一个 TU）
#   prelude(cstdint/cstdio/vector/random) + vec_shim2.h + [CORE]段 + [VEC]段 + driver(main)
#   g++ -O2 -std=c++17 -I build/research/veckernel -o ab.exe ab_gen.cpp && ./ab.exe
```

## 7. 判 FAIL 时先看哪里

1. **少写槽**（向量写出 `<=` 标量的槽数）⇒ 先怀疑 ④ 门控读法（`2*r` vs `8*r`）与 ③ 的 32 B 对齐；
2. **整片错位**（`j` 全错但数量对）⇒ 先怀疑 ④ `Gather` 的字节域假设；
3. **只在 `d2 == r2` 的贴边格差 1 个点** ⇒ `<=` 被写成 `<`（`Maxs(0)` + `> 0` 的组合天然把等号判成"关"）；
4. **只在 `n` 不是 1024 倍数的格差** ⇒ 尾块哨兵（`VEC_FAR`）没整块填、或 `j >= n` 的守卫漏了。
