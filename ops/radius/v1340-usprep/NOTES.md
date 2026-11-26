# v1340-usprep —— prep 段 MTE2 前移（点数据搬运提到标量造表之前）

**未发**（本包从未提交平台；下面所有时间/收益均为 `[UNVERIFIED]`）。

## 0. 血统

- 父包：`ops/radius/v940-c2vec/op_kernel/radius.cpp`
  父 md5 `3FDCDA816CE866E4E122719D2524F237`（134 063 B）。
- 本包只改 **1 个文件**：`op_kernel/radius.cpp`（`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、
  `op_kernel/tiling_key_radius.h` 与父包**逐字节相同**）。
- 三个 host/kernel 头文件 md5：`0EF3BB2B99F536484B11AAAA63611DA5`（op_host）、
  `1036A15004028CF2B3069319C56A7618`（radius_tiling.h）、`617ECDA0A215F355F7493123EB2FEFC3`（tiling_key）。

## 1. 唯一变量（具体到行）

`RadiusGridScan<DD,FP16>`（父包 L941 起）里两处：

1. **新增**「prep 段提前发出点数据 `DataCopy`」块，插在 `const uint32_t ntab = …` 之后、
   `ix64.SetValue` 造表循环**之前**（父包 L1068/L1070 之间）。
   搬运的基址 `gx[a.n0*DD]`、长度 `((valid*DD)+7)&~7`（fp16 为 `+15`）、目标 `raw`/`rawH`
   与首迭代**逐参数相同**（因为 `for(rot)` 的第一次迭代恒为 `rot==0 ∧ nbase==a.n0`，父包 L1159/L1161）。
2. **改写**块内搬运（父包 L1179–L1194）：加 `const bool pre = (rot == 0 && nbase == preNb);`，
   两个 `DataCopy` 各包一层 `if (!pre) { … }`。`SetFlag/WaitFlag<MTE2_V>` 与 fp16 的 `Cast` **一律不动**。

净增 **+27 行**（含注释），无新 API、无新 UB 槽、无新编译期分支、无 `unsigned↔float` 强转、
不改 `blockDim`/tiling 结构/`workspace`。

## 2. 为什么不是已闭方向

- 不是「压造表」：造表 0.798 µs 一个字都不改（§22.9 的 4/4 RE 与 `v982`/`v1031` 结论原样保留）。
- 不是「换 tiling 通道」：`v469-tilread` / `v554-til-dma` 已实测关闭，本包不碰 `GET_TILING_DATA`。
- 不是「流水/屏障」：一条屏障都不增删（`PipeBarrier<PIPE_ALL>` 数量与位置不变）。
- 是「**搬运与标量重叠**」——这一族在本仓**从未单独测过**：`v621-dmax2` 只测了「多发一次搬运要多花 0.21 µs」，
  本包测的是同一段搬运**挪到标量活之前**之后它还剩多少。

## 3. 预期增益 `[UNVERIFIED]`

账（`build/cb01/usprep/NOTES.md` §2 有完整推导）：只把 378 cycle 的搬运藏到 1436 cycle 的造表后面
⇒ 每次 `RadiusGridScan` 省 **0.21 µs**。

| 格 | 基线 µs | 预期 µs | 预期分 | 分差 |
|---|---|---|---|---|
| c1 | 8.850 | 8.640 | 43.7 | +1.1 |
| c2 | 7.240 | 7.030 | 48.0 | +1.7 |
| c7 | 8.983 | 8.773 | 43.6 | +1.0 |
| c8 | 7.297 | 7.087 | 49.2 | +1.7 |

⇒ 预期均分 **+0.68**（`tbest` 用 `5.130/4.527/5.197/4.660`；两端各算一遍分再相减）。

## 4. 预登记判据（写死，不许事后改）

- **兑现**：c1 ≤ 8.70 µs（≥ −0.15 µs）且 c7 ≤ 8.83 µs，**且 8/8 Pass、precision 全 1**。
- **部分兑现**：只有 c1 动、c7 不动 ⇒ 记为「只对 fp32 有效」，查 `Cast` 是否把 fp16 侧抵消。
- **作废**：8 格里任一格 µs **变慢 ≥ 0.10**，或任一格 WA/RE ⇒ 本机制作废，回滚。
- 由于 c2 的重复性只有 ±0.18 µs，**c2/c8 单格读数不作为判据**，只看 c1/c7（±0.05）。

## 5. 本地覆盖（本机无 NPU/CANN ⇒ 以下只证语义，不作性能证据）

- `_suite_vec.py` 29 用例、`_suite_cells.py` 8 用例、`_suite_seg.py` 13 用例、`build_golden_cmp.py` 8 格 golden。
- `build/v1032_pc.py v1340-usprep 40`（判题拓扑 `bn=40`）：每核 `ok=0/1` 计数 + `Σnq==m`。
- 新分支在本地 fixture 里的**真跑次数**见 `build/cb01/usprep/NOTES.md` §6。

## 6. `[UNVERIFIED]`

1. 「MTE2 与标量队列可并行」⇒ 378 cycle 真能被造表盖掉。**若观测到 c1 只降 < 0.08 µs，则本条作废。**
2. 「前移后首迭代的 `SetFlag<MTE2_V>` 仍能等到这次搬运」——依赖 `WaitFlag` 对"所有在它之前发出的 MTE2"
   生效。**若 8 格里出现 y 值错位式 WA（或 x 载入错位），则本条作废。**
3. 「`remain==0` 时白做的那次搬运不越界」——基址/长度与首迭代同参数 ⇒ 与基线同界。
