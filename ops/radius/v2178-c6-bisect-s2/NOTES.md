# v2178-c6-bisect-s2 —— c6 的 507015 二分：阶段 1-2 vs 阶段 3-4

## 1. 血统与指纹

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2173-c6-bisect`（kernel md5 `4fdbbaff301f32d0e4f8e105ebc8af7f`） |
| 判读血统 | `v2175-c6-bisect-s6`（T56 `6b0f40b385ad43bbe04ff52e`，c6 仍 RE）→ `v2176-c6-bisect-s4`（T57 `6b0f47f585ad43bbe0628911`，c6 仍 RE） |
| 本包 kernel | **327 568 B**，md5 **`5af91f94c378f96272637a8faeac96fc`**，5860 行 |
| `op_host/radius.cpp` | `fb8dd3c10cf28c162c97ebcad409ef87`（逐字节同 v2173） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618`（同上） |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde`（同上） |
| 四文件合计 | **356 968 B**（< 390 000）；`\r`=0、控制字符=0、无 `PRINTF`/`getenv` |

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` **L4407**：

```cpp
    syncAll();                                   // #2      ← 阶段 2 结束（两张直方图刚写完）
    // ……（5 行说明注释）
    if (kW) { return true; }                     //   ← L4407 本包唯一新增语句
    // ===== 阶段 3：直方图归约 …
```

相对 v2173 的 kernel diff 是**单个 hunk、只增 6 行、不删一行**（含注释）。

> 注：任务书说「`sync#1` at Stage 2 end」，但本文件里 `sync#1` 在 L4273（**阶段 1 结束**），
> 阶段 2 结束是 **`sync#2` L4401**。按任务书的目的（"separating Stages 1–2 from Stages 3–4
> in ONE shot"），闸放在 **L4401 之后**才是对半切；放在 `sync#1` 之后会变成
> {阶段 1} vs {阶段 2-4}，切得不均。

## 3. 为什么不是已封方向

T56 排除阶段 6、T57 排除阶段 5 ⇒ 507015 严格落在 **阶段 1-4**（`sync#3` L4703 之前）。
本包把这一段对半切开。

## 4. 预登记判据

| c6 读数 | 结论 | 下一步 |
|---|---|---|
| 仍 `Runtime Error (ACL error 507015)` | 507015 在**阶段 1-2**：阶段 1 的 bbox 八段扫描（`RadiusCsrLoadPts` + `ReduceMin/Max` + `DataCopyPad(u.raw→gB)`）与阶段 2 的两张直方图（`RadiusCsrCidPlanesF` / 标量 `RadiusCsrCid` + `SetValue/GetValue` 累加 + `DataCopyPad(gPH/gQH)`） | 只查这两段；重点 = `c4f==false` 的标量 `RadiusCsrCid`（L4388-4392）与 `RadiusCsrLoadPts` 在 `len<16` 尾段的行为 |
| 变 `WA`（或 Pass） | 507015 在**阶段 3-4**：`shHist` 40 行转置归约（`DataCopyPad(u.hblk, gPH[c0], {40, sB, gapB,…})`）、`RadiusCsrPrefixVec`、`cOff/cMy/cTot` 写回、阶段 4 的装池 scatter（`pSX/pSY/pSJ` / `pQX/pQY/pQJ` 写进 `o0`/`o1` 平面） | 只查这两段；重点 = `shHist` 的 2D 跨步 `DataCopyPad`（c4/c5 也跑 shHist ⇒ 需看 c6 的分片宽度 `sLen`）与阶段 4 的 `o1` 平面预算 |

**辅助判据（读数有效性）**：c1-c5 必须全 Pass 且落在 T57 窗口
（c1 `7.097±0.05` / c4 `419.035±2` / c5 `194.157±2` µs）；`!kW` 档逐字节未变 ⇒ 任何退化都是窗口漂移。

## 5. 本轮已排除的 Stage 1-4 嫌疑（静态算死，供 T58 之后省时间）

1. **`o1` 平面预算自洽**（L4135-4156 / L4182-4196）：
   - `qsMin = nqA` 被 [v2166] **写死**（L4146）⇒ `qInO0 == 4` 恒成立 ⇒ `qx/qy/qj/cn InO1`
     四个开关**全假** ⇒ 阶段 4 的查询平面与 `gCN` **永远不会落进 o1**；
   - 只有 `hInO1`（H 组）可能进 o1，且 `a1 = hB` 必须在 `a1 + 32 <= gO` 内通过
     ⇒ o1 侧写入被 `hB` 卡死；`hB = 1280 + 2·40·C·4` **已包含** `phOff(1280) + 2·histB`
     ⇒ 与 o0 侧 `a0` 的记账口径一致（`hO1c ? 0 : hB`）；
   - `o1A == false`（`4 ∤ m·k`）⇒ `hN == 1` ⇒ `hInO1` 恒假 ⇒ **o1 在阶段 1-4 一个字节都不写**。
2. **`gCN` 位置**：`cnInO1 = (DD==2) && (qInO0 < 4)` = **恒假**（同上）⇒ `gCN` 恒在 o0。
3. **`hB` 与 `gO` 同量级**：c6 的 `gO = m·k·8 ≥ 524 288`，`hB ≤ 328 960` ⇒ 单平面装得下。
4. **`sramp/off8/spA/spB` 的 DD==2 别名**（L3483-3487）只在**阶段 5** 使用，已被 T57 排除。

## 6. 预期增益

**0**（判定性探针；`kW` 档变快/变慢都不算速度数据点）。

## 7. 本地验证

四文件字节/md5/`\r`=0/控制字符=0 已核；相对 v2173 单 hunk 只增 6 行；
`!kW` 路径逐字节未动。本机无 NPU/CANN ⇒ **不能编译、不能实测**；
`kW` 档的 UB 越界与 32 B 写粒度本地 shim 不建模 ⇒ **本地绿 ≠ 真机不炸**。

## 8. 提交状态

**未发**。
