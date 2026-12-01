# v1722-cells-combo —— cells 臂正交组合包（`v1721` 2-cell 融合扫描 + `v1720` `h < k` Q=8 攒批整行落盘）

- **sid：未发**（无真机、无判题额度；本地门禁仅证语义，不证性能）

## 1. 血统与文件校验

- **总基线**：`ops/radius/v940-c2vec`
- **直接复制源**：`ops/radius/v1721-multicell-scan`（整目录复制，原包一字节未改）
- **合入机制源**：`ops/radius/v1720-partrow-q8`（`h < k` 稀疏部分命中 Q=8 攒批向量整行落盘，原包一字节未改）
- **未改动文件（与 `v940-c2vec` 逐字节相同，md5 已核）**：
  - `op_host/radius.cpp`：12,394 B，`md5 0ef3bb2b99f536484b11aaaa63611da5`
  - `op_kernel/radius_tiling.h`：1,562 B，`md5 1036a15004028cf2b3069319c56a7618`
  - `op_kernel/tiling_key_radius.h`：322 B，`md5 617ecda0a215f355f7493123eb2fefc3`
- **唯一代码改动文件**：
  - `op_kernel/radius.cpp`：149,156 B（`v940-c2vec` 基线 134,063 B，`md5 3fdcda816ce866e4e122719d2524f237`，净增 +15,093 B，远低于 390 KB 限制），本包 `md5 3f0c3a474e3c431b269bd4cf5ad38a12`，2,510 行，`CRLF = 0`，无控制字符。

## 2. 合包理由（为什么合并两个正交机制）

`v1720-partrow-q8` 与 `v1721-multicell-scan` 均已作为单变量包完成独立设计与本地语义验证，两者作用在 cells 臂完全正交的两个阶段：

1. **扫描与装桶阶段（`v1721-multicell-scan`）**：针对 c4（`nc=80`，40 核每核 2 个 cell），将同一核内 2 个 cell 的 `a.y` 收集（`RadiusCellRows2`）与 `a.x` 候选扫描（`RadiusCellGroup2`）各从 2 遍合并为 1 遍，砍半 `RadiusCellLoad`（DMA + `Gather` 解交错）与同维 `CompareScalar` 冗余；c5（`nc=40`，每核 1 个 cell）自动走落单单 cell 路径。
2. **精确复核与写回阶段（`v1720-partrow-q8`）**：在 `RadiusCellExact` 内针对判题稀疏档（`h < k`，如 `h ≈ 37 < k = 64`）放宽 Q=8 向量整行写回门至 `canTile && count == 0 && ((int)nh >= kk || isLast)`，同时覆盖 c4（2-cell 融合收尾 `isLast = true`）与 c5（单 cell 末 slab `isLast = true`），消除 `2*wr` 次标量 GM 存与尾部 `2*(k-wr)` 次标量 `-1` 写回。
3. **无冲突共享 UB 与接口**：两者仅在 `RadiusCellUB` 尾段和 `RadiusCellExact` 签名交汇，合并后总 UB `190,464 B <= 192,512 B`，且 `RadiusCellPackOne` 中途 flush 后通过 `RadiusCellLoad` 全量重载 `plane(0..DD-1)`，确保 `plane(1)` 死区复用 100% 零污染。合包可在单发额度内同时测试两项正交增益在 c4/c5 上的叠加效果（亦保留独立单变量包 `v1720`/`v1721` 供拆账对照）。

## 3. 精确改动与行号（`op_kernel/radius.cpp`）

1. **UB 布局整合（L1447–1469）**：
   - 保留 `v1721` 的 `u.counts`：`1024 × int32_t`（`[180224, 184320)`，4,096 B，cell A 用 `[0, 512)`，cell B 用 `[512, 1024)`）。
   - 合入 `v1720` 的 `o0tie` / `o1tie`：各 `512 × int64_t`（4,096 B），落在 `plane(1)` 死区 `[24576, 32768)`（`24*1024` / `28*1024`）。
   - 合入 `v1720` 的 `idtie`（`float`）/ `i32tie`（`int32_t`）/ `cvtie`（`int32_t`）：各 512 元素（2,048 B），紧跟 `u.counts` 之后落在 `[184320, 190464)`（`180*1024` / `182*1024` / `184*1024`，共 6,144 B）。
   - 总 UB 末端：`190,464 B <= 192,512 B`（剩余 2,048 B 空闲尾），带 4 条 `static_assert`（L1466–1469）强制校验边界；全部基址与长度严格 32 B 对齐。
2. **`RadiusCellExact<DD>` 统一签名与 Q=8 攒批逻辑（L1609–1723）**：
   - 统一签名：`RadiusCellExact<DD>(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch, int first, int nq, int used, bool isLast, int packOff = 0, int cntOff = 0)`。
   - 内部统一使用 `u.packed(d)[packOff]`、`u.packed(3)[packOff]` 与 `u.counts.GetValue(cntOff + q)` / `u.counts.SetValue(cntOff + q, ...)`，并完整合入 `v1720` 的 `canTile && count == 0 && ((int)nh >= kk || isLast)` Q=8 攒批组装 + `Cast` + `DataCopyPad` 落盘路径。
3. **全部 `RadiusCellExact` 调用点 `isLast` 与死区安全核对**：
   - 单 cell `RadiusCellGroup`（L1785–1789）：`const bool isLast = (st + len == a.n);`，调用 `RadiusCellExact<DD>(a, u, epoch, first, nq, used, isLast, 0, 0)`。
   - 2-cell 中途溢出 flush `RadiusCellPackOne`（L1846）：**严格传 `isLast = false`**（当前 slab 尚未装入且后续可能仍有剩余 slab）；flush 后若本 cell 仍存活或 `needReloadForOther` 为真，均执行 `RadiusCellLoad<DD, FP16>(u, a.x, st, len)` 整块重载 `plane(0..DD-1)`（L1849 / L1854），保证 `plane(0)` 与 `plane(1)` 死区零污染。
   - 2-cell 扫完所有 `a.n` 点后的收尾 flush `RadiusCellGroup2`：cell A（L1938）传 `isLast = true, packOff = 0, cntOff = 0`；cell B（L1945）传 `isLast = true, packOff = 2048, cntOff = 512`。
4. **继承自 `v1721` 的 2-cell 融合扫描结构**：
   - `RadiusCellRows2<DD, FP16>`（L1542–1606）、`RadiusCellLoadYs`（L1799–1808）、`RadiusCellPackOne`（L1813–1885）、`RadiusCellGroup2`（L1890–1955）、`RadiusQueryCells` 成对调度循环（L2020–2071）。

## 4. 为什么不是已封方向

- 两个子机制均不属于 `AGENTS.md` §0.5 已闭线（非造表向量化 / blockDim / 屏障原语 / `v838` 逐命中 6-op 拼装 / FMA / fp16 打包 / 块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid），具体论证分别见 `ops/radius/v1720-partrow-q8/NOTES.md` §3 与 `ops/radius/v1721-multicell-scan/NOTES.md` §2。

## 5. 预期增益 `[UNVERIFIED]` 与预登记判据

- **预期增益 `[UNVERIFIED]`**：
  - **c4**（`nc=80`，40 核每核 2 个 cell，`h ≈ 37 < k = 64`）：叠加 `v1721` 扫描遍数 2→1（预期 −5% ~ −12%）与 `v1720` Q=8 稀疏整行落盘（预期 −3% ~ −8%），综合预期 c4 耗时下降约 **8%–18%（约 45–105 µs）`[UNVERIFIED]`**。
  - **c5**（`nc=40`，40 核每核 1 个 cell，`h < k`）：落单单 cell 路径叠加 `v1720` Q=8 稀疏整行落盘，预期 c5 耗时下降约 **3%–8%（约 8–22 µs）`[UNVERIFIED]`**。
  - **c1/c2/c3/c6/c7/c8**：不进入本组合改动路径，预期变化 **≈0% `[UNVERIFIED]`**（仅 `+15 KB` 代码体积的潜在微弱 icache 扰动）。
  - 综合均分预期增益约 **+0.2 ~ +0.5 `[UNVERIFIED]`**（具体兑现率取决于判题机 `isLast` 单 packet 命中比例与 `RadiusCellPackOne` 探测开销）。
- **预登记判据（发炮后与同夜基线 `v940-c2vec` 同窗对照）**：
  - **通过**：8/8 Pass；c4 绝对时间净降 **≥ 30 µs（≥ 5%）** 且 c5 净降 **≥ 2%**（或单一项达标且另一项无负向回归），µs 四格与 c3/c6 无结构性回归。
  - **反证 / 止损**：若 8/8 Pass 但 c4 降幅 `< 20 µs` 或 c5 出现 `> 2%` 负回归，则回退拆测单变量包 `v1720-partrow-q8` 与 `v1721-multicell-scan` 定位抵消来源（`Duplicate`/屏障开销 vs `PackOne` 探测开销）。

## 6. 本地语义门禁与静态自检（仅证语义，不证性能）

- `python -B build/_suite_vec.py v1722-cells-combo`：**PASS (29/29)**（0 不一致）
- `python -B build/_suite_cells.py v1722-cells-combo`：**PASS (8/8)**（0 不一致）
- `python -B build/v1032_pc.py v1722-cells-combo 40`：**PASS (8/8)**（判题机拓扑 `bn=40`，0 不一致；⚠️ 按 `AGENTS.md` §4(d-2)，其中 `cells-c4like-dense64` 实为 `h >> k` 超稠密档，用于覆盖 `used + need > 2048` 中途 `isLast=false` flush + `RadiusCellLoad` 重载路径语义，不可当作判题稀疏密度证据）
- 静态与边界检查：3 个未改文件与 `v940-c2vec` MD5 逐字节一致；`op_kernel/radius.cpp` 与 `NOTES.md` 均严格 LF（`CRLF == 0`）、无控制字符；无 `(float)(<unsigned>)` 强转；`v940`/`v1720`/`v1721` 及所有既有文件零改动。
