# v1720-partrow-q8 —— `h < k` 稀疏部分命中 Q=8 攒批向量整行落盘（cells 臂）

- **sid：未发**（无真机、无判题额度；本地门禁仅证语义，不证性能）

## 1. 血统与文件校验

- 父包：`ops/radius/v940-c2vec`（整目录复制，父包一字节未改）。
- 未改动文件（与 `v940-c2vec` 逐字节相同，md5 已核）：
  - `op_host/radius.cpp`：12 394 B，`md5 0EF3BB2B99F536484B11AAAA63611DA5`
  - `op_kernel/radius_tiling.h`：1 562 B，`md5 1036A15004028CF2B3069319C56A7618`
  - `op_kernel/tiling_key_radius.h`：322 B，`md5 617ECDA0A215F355F7493123EB2FEFC3`
- 唯一代码改动文件：
  - `op_kernel/radius.cpp`：136 076 B（父包 134 063 B，`md5 3FDCDA816CE866E4E122719D2524F237`），本包 `md5 DF077F87CFA0BDF08581A3014809B0C5`，2 241 行，`\r\n = 0`。

## 2. 唯一变量（具体到文件与行）

只改 `op_kernel/radius.cpp` 的三处（均属同一机制变量：**`h < k` 稀疏部分命中 Q=8 攒批向量整行落盘**，修复 `v1290-qtile8` 在 `h < k` 下 0 触发的死结）：

1. **UB 死区布局（L1454–1468）**：沿用 `v1290-qtile8` 已证死区布局，不扩总 UB 过 `192512 B`（带两条 `static_assert`）：
   - `o0tie` / `o1tie`（`LocalTensor<int64_t>`，各 512 元素 = 4 096 B）落在 `plane(1)` 死区 `[24576, 32768)`（`Exact` 期间 `plane(1)` 不用，不碰 `plane(0)` 与 `plane(2)`）；
   - `idtie`（`float`）、`i32tie`（`int32_t`）、`cvtie`（`int32_t`）各 512 元素 = 2 048 B，落在空闲尾 `[182272, 188416)`（≤ 192 512 B）。
2. **`RadiusCellExact<DD>` 签名与 Q=8 攒批部分命中落盘（L1539–1654）**：
   - 新增末参 `bool isLast`；结构性能力门 `canTile = (kk > 0 && kk <= 64 && (kk & 7) == 0)`。
   - 外层按 `for (int q0 = 0; q0 < nq; q0 += 8)` 分组（末组 `rem < 8` 同样走批，因 `kk & 7 == 0` 保证 `rem * kk` 为 8 的倍数、32 B 对齐）。
   - 组前若 `canTile`：2 条向量 `Duplicate` 将本组 `rem * kk` 槽预填 `-1` / `-1.0f`，插 `PipeBarrier<PIPE_V>()`。
   - 组内对每条未满查询，在原有距离 + `CompareScalar` + `GatherMask` 之后，将触发门由 `nh >= kk` 放宽为 **`canTile && count == 0 && ((int)nh >= kk || isLast)`**：
     - 令 `wr = min((int)nh, kk)`；校验 `p0`/`p1` 32 B 对齐；若 `wr > 0`，校验有序 `ids[wr - 1] >= 0.0f` 并在 `a.ignSame` 时二分查 `i`（命中则 `ok = 0` 回退标量慢路径）。
     - 若 `ok`：当 `wr > 0` 时，取 `wr8 = (wr + 7) & ~7`（恒 `<= kk`），执行 `Duplicate(u.i32tie[qq*kk], (int32_t)i, wr8)` 与 `Adds(u.idtie[qq*kk], ids, 0.0f, wr8)`，`PipeBarrier<PIPE_ALL>()` 后仅对夹缝 `[wr, wr8)`（至多 7 槽）标量补回 `-1` / `-1.0f`；若 `wr == 0` 无需写入（组前已全预填 `-1`）。记录 `(qq, i)` 到 `hitQq/hitI`，置 `u.counts.SetValue(q, kk)` 以跳过 `RadiusCellGroup` 尾部标量补 `-1`，不增 `pending`。
   - 组尾若 `hitCnt > 0`：`PipeBarrier<PIPE_ALL>()` 后用 3 条宽 `Cast`（长度 `tot = rem * kk`，相邻插 `PipeBarrier<PIPE_V>()`）将整组转为 `int64_t`，`PipeBarrier<PIPE_ALL>()` 后对 `h = 0..hitCnt-1` 以 `DataCopyPad` 写出 `kk * 8` B 到 `o0`/`o1`，最后单次 `MTE3_V(0)` 等待。
3. **`RadiusCellGroup` 调用点（L1716–1717）**：传入 `const bool isLast = (st + len == a.n)`。

**语义等价性核对**：
- `RadiusQueryCells` 进臂闸已限定 `a.n <= (1 << 24)`，`id` 严格在 IEEE-754 `float` 精确整数范围内，`CAST_ROUND` 与 `(int)ids` 逐位等价。
- `wr == 0 && isLast` 时整行写出 `(-1, -1)`，与原路径 `counts=0` 后在 `RadiusCellGroup` 尾部标量填 `-1` 逐字节一致。
- `Adds(u.idtie[qq*kk], ids, 0.0f, wr8)` 读取 `ids`（`u.hits`，4 096 float）前 `wr8 <= kk <= 64` 槽，绝不越界。
- 同组内批量路径与标量慢路径分别写各自独立的 `i * a.k` 输出行，UB tile 仅对 `hitQq[0..hitCnt-1]` 落盘，互不干扰。

## 3. 为什么不是已封方向

- `AGENTS.md` §0.5 第 4 条关闭的是「QMc 收窄窗口」「靠空槽比例吃收益」「只换一种批量 `DataCopy`」；§0.7 第 9(d) 条关闭的 `v838` 是逐命中 6 条 op 拼装 `(i, id)`。
- 本包在 `v1290-qtile8` 已证逐字节等价的 Q=8 死区 tile 基础上，解除其 `nh >= kk` 门在判题稀疏档（`h ≈ 37 < k = 64`）下的 **0 触发死结**（`AGENTS.md` §9 第 20 条第二例）：直接把「单 packet 内全部命中（`count == 0 && isLast`）」的整行（含有效命中 `[0, wr)` 与尾部空槽 `[wr, kk)`）一次性向量化组装并经 `DataCopyPad` 落盘，同时消除 `RadiusCellExact` 的 `2*wr` 次标量 GM 存与 `RadiusCellGroup` 尾部的 `2*(kk - wr)` 次标量 `-1` 写回。

## 4. 预期增益 `[UNVERIFIED]` 与预登记判据

- **预期增益 `[UNVERIFIED]`**：
  - 依据：在判题机稀疏 cells 档（c4/c5，`h ≈ 37 < k = 64`，多数查询在最后一个/唯一 packet 内 `count == 0 && isLast`），每条命中批量路径的查询省去 `wr` 次 `ids.GetValue`、`2*wr` 次标量 GM 存及尾部 `2*(k-wr)` 次标量 `-1` 写回，并把 `Cast` 与 `MTE3_V` 按 Q=8 摊销。按 `FACTS.md` §23 判题机写回口径（逐命中标量存约占 c4 的 2.9%+，加上尾部补 `-1` 与循环控制），预期 c4/c5 实测耗时下降约 **3%–8% `[UNVERIFIED]`**（均分约 **+0.1 ~ +0.3 `[UNVERIFIED]`**；具体兑现率取决于判题机 `isLast` 时 `count == 0` 的单 packet 命中比例及 8 行一组的 `Duplicate`/屏障净开销）。
  - 本改动**不触及** µs 四格（c1/c2/c7/c8）及 c3/c6 的 grid 臂（零执行覆盖）。
- **预登记判据**：
  - **语义门禁**：`_suite_vec` 29/29、`_suite_cells` 8/8、`v1032_pc bn=40` 8/8 全绿（已达成，见第 5 节）。
  - **发炮前覆核**：须在稀疏 `h < k`（如 `h ≈ 37, k = 64`）的 `bn=40` 仿真中确认 `hitCnt` 真触发（不可再犯 `v1290` 在 `cells-c4like-dense64` 上把超稠密 `h >> k` 误当判题密度的错）。
  - **真机正向判据**：8/8 Pass 且同窗口下 c4/c5 逐格 µs 净降 ≥ 3%（且 c1/c2/c3/c6/c7/c8 无回归）。
  - **反证条件**：若真机 c4/c5 无改善或变慢，说明 ① 判题机 cells 臂大量查询跨多 packet（`isLast` 时 `count > 0`），或 ② 组前 2×`Duplicate` + 夹缝 `PIPE_ALL` 屏障开销抵消了标量写回收益。

## 5. 本地门禁（CPU 桩，只证语义，不证性能）

- `python -B build/_suite_vec.py v1720-partrow-q8`：**PASS (29/29)**
- `python -B build/_suite_cells.py v1720-partrow-q8`：**PASS (8/8)**
- `python -B build/v1032_pc.py v1720-partrow-q8 40`：**PASS (8/8)**（⚠️ 注：`v1032_pc.py` 中的 `cells-c4like-dense64` 实为 `h >> k` 超稠密档，不可当作判题稀疏密度证据）
- 边界自检与编码检查：`\r\n = 0`，无控制字符，`v940-c2vec` 与其余既有文件零改动。
