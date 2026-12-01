# v1721-multicell-scan —— 每核 2-cell 融合单遍扫描

- **sid**：未发
- **血统基线**：`ops/radius/v940-c2vec`
  - `op_host/radius.cpp`：md5 `0ef3bb2b99f536484b11aaaa63611da5`（与基线逐字节相同）
  - `op_kernel/radius_tiling.h`：md5 `1036a15004028cf2b3069319c56a7618`（与基线逐字节相同）
  - `op_kernel/tiling_key_radius.h`：md5 `617ecda0a215f355f7493123eb2fefc3`（与基线逐字节相同）
  - `op_kernel/radius.cpp`：基线 md5 `3fdcda816ce866e4e122719d2524f237`（134,063 B）→ 本包 md5 `3444bd9010e77906d934e86f3ca98756`（147,118 B，+13,055 B，远低于 390 KB 限制）

---

## 1. 唯一变量（精确到文件与行）

仅修改 `ops/radius/v1721-multicell-scan/op_kernel/radius.cpp`，实现 **每核 2-cell 融合单遍扫描**（c4 每核分配 2 个 cell 时，将 `a.y` 收集与 `a.x` 候选扫描各从 2 遍合并为 1 遍，保持每格 `al ≈ 640` 不变；c5 每核 1 格及非 cells 臂路径一字节语义不变）：

1. **UB 布局微调（L1447–1457）**：
   - `u.counts` 从 `512` int32 扩至 `1024` int32（4,096 B）：cell A 使用 `[0, 512)`，cell B 使用 `[512, 1024)`。
   - UB 末端偏移由 `182,272 B` 变为 `184,320 B`（`<= 192,512 B`，仍余 `8,192 B` 空闲尾；同步更新 `static_assert`）。
   - `u.rows` 保持 `8192 × uint16_t`：cell A 用 `[0, 4096)`，cell B 用 `[4096, 8192)`。
   - `u.packed(0..3)` 保持 `4096 × float`：cell A 用 `[0, 2048)`（`packOff = 0`），cell B 用 `[2048, 4096)`（`packOff = 2048`，字节偏移 `8192 B` 严格 32 B 对齐）。
2. **`RadiusCellExact<DD>` 向后兼容扩展（L1596–1686）**：
   - 新增默认参数 `int packOff = 0, int cntOff = 0`，读写 `u.packed(d)[packOff]` 与 `u.counts[cntOff + q]`；原有单 cell 调用点零改动。
3. **融合 `RadiusCellRows2<DD, FP16>`（L1527–1594）**：
   - 每个 2048 点 slab 只调用 1 次 `RadiusCellLoad<DD, FP16>(u, a.y, epoch+st, len)`，先收集 cell A 到 `u.rows[0..4096)`，再对 cell B 复用 `binB[d] == binA[d]` 维度的 `u.cut(2*d)/u.cut(2*d+1)`（仅对变化维度重做 `CompareScalar`），收集到 `u.rows[4096..8192)`；`DD == 2` 时用 `>> 3` 替代 `/(4*DD)`。
   - 任一格超过 4096 行则返回 `false`，外层 fail-closed 回退逐 cell 调原 `RadiusCellRows`。
4. **融合 `RadiusCellGroup2<DD, FP16>` + `RadiusCellPackOne<DD, FP16>` + `RadiusCellLoadYs<DD, FP16>`（L1759–1917）**：
   - 准入条件：`0 < sizeA <= 512 && 0 < sizeB <= 512`（不满足时直接复用已收集的 `u.rows` 各自回退原 `RadiusCellGroup`）。
   - 预处理分别计算 cell A/B 的包围盒并清零 `u.counts[0..sizeA)` / `u.counts[512..512+sizeB)`，同时将 cell A 坐标载入 `u.ys`（`loadedYs = 0`），避免无中途 flush 时重复读取 cell A 的 `a.y`。
   - 每个 `a.x` slab 只调用 1 次 `RadiusCellLoad<DD, FP16>(u, a.x, st, len)`，分别对存活的 cell A / cell B 调 `RadiusCellPackOne`：
     - **防别名**：因 `u.work` 与 `u.hits` 共用 `136*1024`，探测 `count` 时将 `u.work` 压实到已死缓冲 `u.dist`（`104*1024`），不污染 `u.work` 与 `u.plane(0..DD-1)`。
     - **防半区越界 & 防 `plane(0)` 复用污染**：若 `used + need > 2048`（`need = ((int)count + 7) & ~7`），先按需加载该 cell 的 `u.ys` 并调用 `RadiusCellExact` 清空 `used`；因 `RadiusCellExact` 的行写回缓冲复用了 `u.plane(0)` 前 5 KB，flush 后若本 cell 仍存活或另一 cell（cell B）仍存活，重新 `RadiusCellLoad` 当前 slab（若本 cell 仍存活再重算该 cell 的 `mask`/`u.work`），100% 保证 `u.plane(0..DD-1)` 数据干净。
   - 扫完所有 slab 后对剩余 `usedA > 0` / `usedB > 0` 分别 `RadiusCellExact` 并补填未满槽 `(-1, -1)`。
5. **外层 `RadiusQueryCells` 配对循环（L1982–2031）**：
   - 先收集本核所有负责的 cell 到 `ownCells[80]`，按 `(ownCells[idx], ownCells[idx+1])` 成对走融合路径；若 `nOwn` 为奇数（如 c5 `nc=40` 每核 1 格），落单 cell 直接走原单 cell 路径。

---

## 2. 为什么不是已封方向

- **不是造表向量化 / blockDim / 屏障原语 / 写端攒批 / FMA / fp16 打包 / 块级 AABB 预筛 / 一维 F2 桶 / 标量 qgrid**（AGENTS.md §0.5）。
- **与 `v735`（`nc=40 vs 80`）正交**：`v735` 通过将 `nc` 从 40 提到 80 收窄单格包围盒（降低 `Exact` 的候选数 `al`），代价是每核 cell 数从 1 变成 2，`RadiusCellLoad` 扫 `a.y` 与 `a.x` 翻倍；本包在保持 `nc=80` 与每格 `al` 完全不变的前提下，把同一核内 2 个 cell 的 DMA/解交错扫描合并为单遍，直接砍半 `RadiusCellLoad` 冗余。
- **与 `v1032-cellgroup` 不同**：`v1032` 试图将单核全部 cell 一次性装进共享缓冲，在 `bn=1` 下溢回退；本包固定成对融合（每次仅 2 个 cell），每个 cell 独享 `rows[4096]`、`packed[2048]`、`counts[512]`，对任意 `nOwn` 均可成对工作且全程 fail-closed。

---

## 3. 预期增益与预登记判据 `[UNVERIFIED]`

- **预期增益 `[UNVERIFIED]`**：
  - **c4**（`nc=80`，40 核每核 2 个 cell）：`RadiusCellRows` 扫 `a.y` 遍数 2→1，`RadiusCellGroup` 扫 `a.x` 遍数 2→1（无中途 flush 时），`RadiusCellLoad`（DMA + `Gather` 解交错 + 屏障）及相邻 cell 同维 `CompareScalar` 减半；依据 `v735` 实测（`nc=40` vs `nc=80` 扫 1 遍 vs 2 遍的扫描项差）与 `FACTS.md` 块②/块⑤拆账，预期 c4 缩短约 **30–70 µs（−5% ~ −12%）**`[UNVERIFIED]`。
  - **c5**（`nc=40`，40 核每核 1 个 cell，`nOwn == 1`）：直接走落单单 cell 路径，预期变化 **≈0%**（仅代码体积 +13 KB 带来的潜在微弱 icache 扰动）`[UNVERIFIED]`。
  - **c1/c2/c3/c6/c7/c8**：不进入 2-cell 融合路径（c1/c2/c3/c6/c7/c8 不进 `RadiusQueryCells` 或单格），预期变化 **≈0%** `[UNVERIFIED]`。
- **预登记判据（发炮后核对）**：
  - **通过**：8/8 Pass；与同夜基线 `v940-c2vec` 同窗对照，c4 绝对时间下降 **≥ 20 µs（≥ 3.4%）** 且 c5/c3/µs 四格无结构性回归（≤ 窗口噪声）。
  - **反证 / 止损**：若 8/8 Pass 但 c4 提速 **< 15 µs**（说明 `RadiusCellPackOne` 新增的探测 `GatherMask` 或中途 flush 重加载抵消了 `RadiusCellLoad` 减半收益），或 c5/其它格出现不可解释的 > 2% 回归，则记录数据后关闭 2-cell 探测式融合方向。

---

## 4. 本地语义与静态自检

- **边界与静态检查**：
  - 3 个未改文件与 `v940-c2vec` MD5 逐字节一致；`op_kernel/radius.cpp` 与 `NOTES.md` 均严格 LF（`CRLF == 0`）、无控制字符。
  - 无 `(float)(<unsigned>)` 强转；`packOff = 0 / 2048` 与 `used = (end+7)&~7` 严格 32 B 对齐；相邻 UB 读写均插 `PipeBarrier<PIPE_V>()` / `PipeBarrier<PIPE_ALL>()`；仅使用 `v940-c2vec` 已真机验证的 AscendC API（无 C++ lambda）。
- **本地语义门禁（仅证语义，不作为性能证据）**：
  - `python -B build/_suite_vec.py v1721-multicell-scan`：**29/29 PASS**（0 不一致）
  - `python -B build/_suite_cells.py v1721-multicell-scan`：**8/8 PASS**（0 不一致）
  - `python -B build/v1032_pc.py v1721-multicell-scan 40`：**8/8 PASS**（判题机拓扑 `bn=40`，0 不一致；注：按 AGENTS.md §4(d-2)，其中 `cells-c4like-dense64` 实为超稠密档而非判题 `h=37/k=64` 稀疏档，仅用于覆盖中途 `used + need > 2048` flush+reload 分支的语义正确性）
