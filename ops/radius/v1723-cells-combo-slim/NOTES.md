# v1723-cells-combo-slim —— `v1722-cells-combo` 编译精简包（`RadiusCellExact` 展开 36 → 6，判题 8 格运行时零差异）

- **sid：未发**（无真机、无判题额度；本地门禁仅证语义，不证性能）

## 1. 血统与文件校验

- **总基线**：`ops/radius/v940-c2vec`
- **直接复制源**：`ops/radius/v1722-cells-combo`（整目录复制，既有包 `v940`/`v1720`/`v1721`/`v1722` 一字节未改）
- **未改动文件（与 `v940-c2vec` 逐字节相同，md5 已核）**：
  - `op_host/radius.cpp`：12,394 B，`md5 0ef3bb2b99f536484b11aaaa63611da5`
  - `op_kernel/radius_tiling.h`：1,562 B，`md5 1036a15004028cf2b3069319c56a7618`
  - `op_kernel/tiling_key_radius.h`：322 B，`md5 617ecda0a215f355f7493123eb2fefc3`
- **唯一代码改动文件**：
  - `op_kernel/radius.cpp`：146,969 B（较 `v1722` 149,156 B 净减 −2,187 B；较 `v940-c2vec` 134,063 B 净增 +12,906 B，远低于 390 KB 限制），本包 `md5 9f143ee963795c9f1614aa16dcb13067`，2,464 行，`CRLF = 0`，控制字符 = 0，无 `(float)(<unsigned>)` 强转。

## 2. 唯一改动目的（编译精简，解决 `v1722` 远端编译过慢/超时）

`v1722-cells-combo` 在 `RadiusQueryCells<DD, FP16>` 的 4 组 `(DD, FP16)` 模板实例化中，每组展开了 5 处 `RadiusCellGroup`（各含 1 处 `RadiusCellExact`）与 1 处 `RadiusCellGroup2`（含 2 处 `RadiusCellPackOne` + 2 处收尾 `RadiusCellExact`），合计 **9 × 4 = 36 份 `RadiusCellExact` 内联展开**，导致远端 AscendC 编译时间大幅膨胀甚至超时。本包实施三处等价编译精简，将全核 `RadiusCellExact` 静态展开数从 **36 份降至 6 份**（`<2, false>` 为 3 份，其余 3 组模板各仅 1 份），同时保持判题 8 格（尤其是 c4/c5）运行时路径与指令序列 100% 不变。

## 3. 三处精确精简与行号（`op_kernel/radius.cpp`）

1. **去掉 3/4 死模板实例化（L1542–1605、L1798–1928、L2003–2016）**：
   - 将 `RadiusCellRows2`（L1542）、`RadiusCellLoadYs`（L1798）、`RadiusCellPackOne`（L1811）、`RadiusCellGroup2`（L1875）全部从 `template<int DD, bool FP16>` 改为普通非模板函数，固定 `DD = 2, FP16 = false`，内部直接调用 `RadiusCellLoad<2, false>`、`RadiusLoadPoint<2, false>`、`RadiusCellExact<2>`。
   - 在 `RadiusQueryCells<DD, FP16>`（L2003）中使用普通 `if (!FP16 && DD == 2)` 保护 2-cell 融合配对逻辑（无 C++17 `if constexpr` 语法依赖，编译器在其余 3 组实例化中直接常量折叠死分支）。
2. **合并 `RadiusCellGroup2` 与 `RadiusCellPackOne` 内重复调用点（L1811–1928）**：
   - `RadiusCellGroup2`（L1875–1928）用数组保存两格状态（`lo[2][3]`、`hi[2][3]`、`sizes[2]`、`firsts[2]`、`packOffs[2]`、`cntOffs[2]`、`alive[2]`、`used[2]`）：
     - 在 slab 主循环内用 `for (int c = 0; c < 2; ++c)` 合并为 **1 处** `RadiusCellPackOne` 调用（`needReloadForOther = (c == 0) ? alive[1] : 0`）；
     - 扫完 `a.x` 后用 `for (int c = 0; c < 2; ++c)` 合并为 **1 处** `RadiusCellExact<2>(..., true, packOffs[c], cntOffs[c])` 收尾调用；
     - 尾部 `-1` 补齐合并为 **1 处** `for (int c = 0; c < 2; ++c)` 循环。
   - `RadiusCellPackOne`（L1811–1870）将原本重复的两段 clamp 盒距 + `Adds` + `CompareScalar` 计算合并为 `for (int pass = 0; pass < 2; ++pass)` 循环，消除重复向量 IR。
3. **消除 `RadiusQueryCells` 中 4 处多余的回退 `RadiusCellGroup` 调用（L2002–2027）**：
   - 利用入口 L1934 已保证的 `a.m <= 65536`（单轮 `epoch = 0, length = (int)a.m`），在 `if (!FP16 && DD == 2)` 的 `while (idx + 1 < nOwn)` 中若 `RadiusCellRows2` 失败或 `sizeA`/`sizeB` 超出 `(0, 512]`，直接 `break` 交由下方唯一 1 处 `for (; idx < nOwn; ++idx)` 单 cell 循环（仅 1 处 `RadiusCellRows` + 1 处 `RadiusCellGroup`）接管剩余 cell。

## 4. 与 `v1722-cells-combo` 在判题 8 格上的运行时等价性

- **c4**（fp32、`DD=2`、`nc=80`、`bn=40`，每核 `nOwn=2`）：`!FP16 && DD == 2` 为真，`while (idx + 1 < nOwn)` 跑完唯一 1 对 `(cA, cB)` 后 `idx == 2 == nOwn` 退出，执行与 `v1722` 完全相同的 `RadiusCellRows2` + `RadiusCellGroup2` + `RadiusCellExact<2>`（含 `v1720` Q=8 稀疏整行落盘）路径。
- **c5**（fp16、`DD=3`、`nc=40`、`bn=40`，每核 `nOwn=1`）：`!FP16 && DD == 2` 编译期折叠为假，直接走唯一 1 处单 cell `RadiusCellRows<3, true>` + `RadiusCellGroup<3, true>` + `RadiusCellExact<3>`（含 `v1720` Q=8 路径），与 `v1722` 运行时零差异。
- **c1/c2/c3/c6/c7/c8**：不进入 cells 2-cell 路径，与 `v1722` 运行时零差异（且代码总展开量与 icache 占用显著低于 `v1722`）。

## 5. 为什么不是已封方向 / 预期增益 `[UNVERIFIED]` 与预登记判据

- 延续 `v1722-cells-combo`（`v1721` 2-cell 融合扫描 + `v1720` Q=8 稀疏整行落盘），不属于 `AGENTS.md` §0.5 已闭线。
- **预期增益 `[UNVERIFIED]`**：运行时预期与 `v1722-cells-combo` 相同（c4 下降约 **8%–18% / 45–105 µs**，c5 下降约 **3%–8% / 8–22 µs**，均分约 **+0.2 ~ +0.5** `[UNVERIFIED]`），同时远端编译时间显著缩短、消除编译超时风险。
- **预登记判据（发炮后与同夜基线 `v940-c2vec` 同窗对照）**：
  - **通过**：远端编译成功且 8/8 Pass；c4 净降 **≥ 30 µs（≥ 5%）** 且 c5 净降 **≥ 2%**（或单项达标且另一项无负回归），µs 四格与 c3/c6 无结构性回归。
  - **反证 / 止损**：若 8/8 Pass 但 c4 降幅 `< 20 µs` 或 c5 负回归 `> 2%`，则拆测单变量包 `v1720-partrow-q8` 与 `v1721-multicell-scan` 定位抵消来源。

## 6. 本地语义门禁与静态自检（仅证语义，不证性能）

- `python -B build/_suite_vec.py v1723-cells-combo-slim`：**PASS (29/29)**（0 不一致）
- `python -B build/_suite_cells.py v1723-cells-combo-slim`：**PASS (8/8)**（0 不一致）
- `python -B build/v1032_pc.py v1723-cells-combo-slim 40`：**PASS (8/8)**（判题机拓扑 `bn=40`，0 不一致；⚠️ 按 `AGENTS.md` §4(d-2)，`cells-c4like-dense64` 实为 `h >> k` 超稠密档，用于覆盖 `used + need > 2048` 中途 `isLast=false` flush + `RadiusCellLoad` 重载及 `pass=1` 重算路径语义，不可当作判题稀疏密度证据）
- 静态与边界检查：3 个未改文件与 `v940-c2vec` MD5 逐字节一致；`op_kernel/radius.cpp` 与 `NOTES.md` 均严格 LF（`CRLF == 0`）、控制字符 = 0；无 `(float)(<unsigned>)` 强转；既有包（`v940`/`v1720`/`v1721`/`v1722`）零改动。
