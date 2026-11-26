# v1013-cellcmpt3 —— S1 + S2 合成：解交错跨 cell 共享（y 侧 slab 外层、cell 内层）

## 血统

| | 包 | 内核 md5 | 内核字节 | 整包字节 |
|---|---|---|---|---|
| 父 | `ops/radius/v1010-cellcmpt1`（= S1） | `7292FADF7166E3C456AD1F3FF696AFD5` | 136 291 | 155 626 |
| 本 | `ops/radius/v1013-cellcmpt3`（= S1+S2） | `C93A547C0D7A37438D347B7BB9FF8C77` | 136 879（+588） | 151 157 |
| 兄弟 | `ops/radius/v1012-cellcmpt2`（= S2 单独，父 `v940-c2vec`） | `D0FDF1A467C8CE278AD042CDC3D7D9D7` | 136 183 | 150 461 |

- `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 三个文件与父包**逐字节相同**
  （host md5 `0EF3BB2B99F536484B11AAAA63611DA5`）⇒ 唯一变量全在内核，且全在 cells 臂内部。
- **sid：未发**（本机无 NPU/CANN；一切时间数字都是 `[UNVERIFIED]`）。

## 两个变量为什么不能拆（逐条）

1. **改的是同一块代码。** S1 的落点 = `RadiusCellGroup` 的压实段；S2 的落点 = 同一函数的
   "点集 slab 循环 + `packed` 面归属"。S2 把 `packed(d)` 变成 `packed(cell,d)`，而 S1 压实的
   **下标面** `packed(3)` 也必须跟着分区，否则 4 个 cell 的候选会互相覆盖 —— 也就是说
   **S2 的 UB 布局是 S1 的实现前提**，不存在"S2 不改 S1 那段也能成立"的写法。
2. **收益来源相同、必须相乘看到。** 两者都是"削减 permute 条数"：S1 把每次压实
   `3·len → len + DD·ag`；S2 把**解交错次数除以 nc**（每核 `4 格 × 10 slab = 40` 次解交错
   → `10 slab` 次）。判题只给整包读数，拆开发只能读到两发之和，看不到合成效果；而合成包
   与兄弟包 `v1012`（S1 段退回 `v940` 原样）除了这 11 行**逐字节相同**
   ⇒ 这一对本身就是一次干净的 A/B，可反解 S1 的边际贡献，不需要把合成包拆成两个炮。
3. **失败模式耦合。** 若 S2 的 4 格驻留把某处 UB 偏移算错，症状是"整包 `ACL error 507035` /
   WA"，与 S1 的 `Gather` 偏移表错误同一类症状；拆开发会把一次定位拆成两次。

## 唯一变量（具体到行，本包内核 2 273 行）

| 位置 | 旧（v1010） | 新（本包） |
|---|---|---|
| `RadiusCellUB` L1435–1478 | `slab=2048 / packed(d) 4 面 / ys 6 KiB / counts 2 KiB / rows 2 KiB` | `slab=512、xslab=1024、nc=4、packet=256、capacity=1344`；`packed(c,d)` 4 格×4 面；`ysOf(c)`/`countsOf(c)`/`rowsOf(c)` 按格分区；`i32/o0row/o1row` 从 `plane(0)` 死区**迁出**独立分配 |
| `RadiusCellRows`（旧 L1487）→ **`RadiusCellScan` L1514–1546** | 逐 cell 全量重扫：`for cell { for slab { Load+解交错; mask; 记行 } }` | `for slab { Load+解交错一次; for cell { mask; 记行 } }` —— 解交错被 `ncell` 个 cell 共享 |
| `RadiusCellExact` L1557 | 无格参数 | 加 `int c`（槽号）：`packed(c,·)`、`ysOf(c)`、`countsOf(c)`、`rowsOf(c)`；算法逐行不动 |
| `RadiusCellGroup` L1653 | 无格参数 | 加 `int c`；点集循环 `st += u.slab(2048)` → `st += u.xslab(1024)`；其余（盒距离 clamp 式、压缩、填充、刷新条件）逐行不动 |
| `RadiusQueryCells` L1786–1826 | `for cell { ... for epoch { Rows; for first { Group } } }` | 先求**本核格区间两端点**（`ticket` 单调 ⇒ 连续），再按 `u.nc=4` 分批：`for 批 { for epoch { Scan(整批); 溢出检查; for cell { for first { Group } } } }` |

数值常量（唯一真源，本包 `RadiusCellUB`）：
`slab=512`（y 侧解交错块）、`xslab=1024`（点集扫描块）、`nc=4`、`packet=256`、
`capacity=packet+xslab+64=1344`、`rowsPer=2048`。

## UB 偏移账（每改一处重算一遍；`static_assert(184832 <= 192512)`）

| 偏移(B) | 大小(B) | 名称 | 说明 |
|---:|---:|---|---|
| 0 | 4 096 | `stride`（同时是 `stridePairs`） | `xslab` 个 uint32 = 1024×4（**必须按 `xslab`**：点集侧 `Gather` 的 `bulk` 最多 `xslab`） |
| 4 096 | 4 096 | `serial` | `xslab` 个 float（0…1023，8 种子 + 倍长 `Adds`） |
| 8 192 + 4 096·d | 4 096 ×3 | `plane(0..2)` | 每面 `xslab` 个 float；新旧都要 3 面（`DD≤3`） |
| 20 480 | 86 016 | `packed(c,d)` 4×4 | 每格每面 `capacity=1344` float = 5 376 B（源码里写的是 `capacity*4`，即 float 字节数） |
| 106 496 | 5 376 | `dist` | 盒距离 / `RadiusCellExact` 的距离累加器 / S1 的 offset 表 scratch（复用） |
| 111 872 | 5 376 | `term` | 同上 |
| 117 248 | 5 376 | `work`（`hits` 同址） | `serial+st` 点号；`hits` 与它同址（与父包同样的死区复用） |
| 106 496 | 12 288 | `raw` | `3·xslab` float；**load-only**，与 `dist/term`（及 `work` 前 1 536 B）相叠，见下 |
| 122 624 | 6 144 | `halves` | `3·xslab` half；**load-only** |
| 128 768 | 256 | `mask` | `capacity/8 = 168 B` 够用（对齐取 256） |
| 129 024 | 1 536 | `cut(0..5)` | 每格 256 B，`DD=3` 最多 6 条 |
| 130 560 | 16 384 | `rowsOf(c)` 4× | 每格 2 048 个 uint16 = 4 096 B |
| 146 944 | 24 576 | `ysOf(c)` 4× | 每格 `3×512` float = 6 144 B |
| 171 520 | 8 192 | `countsOf(c)` 4× | 每格 512 个 int32 = 2 048 B |
| 179 712 | 1 024 | `i32` | `[v809]` 整行写回 |
| 180 736 | 2 048 | `o0row` | 同上 |
| 182 784 | 2 048 | `o1row` | 同上 |
| **184 832** | | **合计** | **≤ 192 512（余 7 680 B）**；父包 182 272 B ⇒ 净 **+2 560 B** |

**相叠的两处都有明确的生命期证明**：
① `raw`（load-only）与 `dist/term/work`（算术-only）在同一 slab 迭代内不共存：`RadiusCellLoad` 用完 `raw`
之后才写 `dist`；② `halves` 只在 FP16 的 `DataCopy → Cast(raw)` 之间活着；
③ `plane(0)` 的死区**没有了**（`slab` 2048→512 ⇒ 每面 4 KiB），所以 `i32/o0row/o1row` 必须是独立的 5 120 B，
不能像父包那样塞进死区 —— 这是本包 UB 净增的唯一来源。

## 语义等价性论证（为什么输出仍然逐字节相同）

- 每格的行表 `rowsOf(c)` 仍按**点号升序**：外层 slab 递增、内层只做过滤，`GatherMask` 保序
  ⇒ 与父包"逐 cell 全量重扫"得到的行表**逐项相同**。
- 每格候选 `packed(c,·)` 仍按 **slab 升序**追加，刷新条件仍是 `used >= packet || st+len == a.n`
  ⇒ 每个查询看到的候选集合与顺序不变；`RadiusCellExact` 的"扫描序 first-K"契约不受影响。
- 格归属仍由 `ticket = cell·m/nc` 判定；`ticket` 单调不减 ⇒ 本核占有的格是**连续区间**，
  用两端点枚举与父包逐格判定的结果完全相同。
- `Capacity` 安全不变式：进入追加前 `used < packet=256`，单次追加上界 = `xslab=1024`
  ⇒ `end ≤ 1 279`，`used' = (end+7)&~7 ≤ 1 280 ≤ capacity=1 344`（`static_assert` 兜住）。
- 分批（本核格数 > 4）时每批各自重扫一遍点集：只是回到"未共享"的 lane 数，语义不变。

## 预期增益 + 预登记判据（全部 `[UNVERIFIED]`）

依据 `build/pb2/DIAG.md` §2 的单价（permute ≈ 1.19 cycle/lane）与 `v1010` 用过的
`−158 000 cycle ≈ −88 µs`（⇒ 折算时钟 ≈ 1.8 GHz）：

- 父包（S1）预登记 c4 `585 → ≈ 497 µs`。
- 本包再删 **122 880 permute lane/核**（`4 格 × 10 slab × 2 048 × 2 面 = 163 840` → `10 slab × 2 048 × 2 = 40 960`）
  ⇒ **−146 000 cycle/核 ≈ −81 µs**；扣掉"`xslab` 1024 ⇒ 点集迭代数与 DMA 次数各 ×2"的固定项
  （估 +20 次迭代/格 × 约 300 cycle ≈ +6 µs/核）⇒ 净 **−75 µs**。

| 读数 | 预期 | 反证条件（一回来即判） |
|---|---|---|
| **c4** | 497 → **≈ 423 µs**（区间 415–450） | ≥ 490 ⇒ "解交错占建候选 78%"被推翻，**停线**；≥ 497 ⇒ S2 净负，整包作废 |
| **c5**（DD=3、`n` 更大） | 同向 −10~12% | 不动 ⇒ 每核格数不是 4（`nc` 是按 `n` 选 40/80 的），共享假设不成立 |
| c1/c2/c3/c6/c7/c8（不经 cells 臂） | **±0.5 µs 不动** | 动了 ⇒ UB 布局移位影响了别的臂，作废重做 |

## 本地门禁（四道 + 一道专项，均 `[VERIFIED-LOCAL]`，只证语义不证性能）

| 门 | 命令 | 结果 |
|---|---|---|
| cells 臂套件 | `python -B build\_suite_cells.py v1013-cellcmpt3` | **PASS 8/8** |
| vec 套件 | `python -B build\_suite_vec.py v1013-cellcmpt3` | **PASS 29/29** |
| golden 跨包对拍 | `python -B build\_golden_cmp.py v940-c2vec v1013-cellcmpt3` | **PASS 8/8 逐字节相同** |
| 预火焰（差分） | `python -B build\_prefire_check.py ops\radius\v1013-cellcmpt3 --parent=ops\radius\v1010-cellcmpt1` | **0 err / 0 warn** |
| AICore 强转 lint | `python -B build\freesmall-tabfloat\lint_aicore_cast.py ops\radius\v1013-cellcmpt3` | **OK（0 err）** |

## ⚠️ 覆盖声明（必读：新分支有没有被真跑过）

新代码**全部**在 `RadiusQueryCells` 及其三个下游函数内，只有走 cells 臂的用例会执行。
本机 8 个 cells 用例（`_suite_cells.py`）的形状：

`cells-c4like-k64` / `c4like-dense64` / `c4like-k8` / `c4like-k128` / `c4like-d3-k32` /
`c5like-f16-k64` / `c5like-f16-d2` / `ign-k16`，覆盖 `n=16384…61440`、`m=5100…20000`、
`k=8/16/32/64/128`、`DD=2/3`、fp32/fp16、稀疏(`r=6.0`)/稠密(`r=2.0`)、`ignore_same_index` 开。
它们全部满足 `armWorth > 0`、`m ≥ 512`、`n ≥ 1024`、`k % 8 == 0` 等入口闸。

**"真跑了"的判据（变异测试，不是靠断言）**：`build/s2impl/cover_mut.py` 把内核复制到
`build/s2impl/mut/`，注**一行**破坏再跑同一套 8 个用例 —— 新分支若被真跑，破坏它必使 A/B 分叉
（套件必须 FAIL）；若是死码则仍 PASS。实测：

| 变异 | 捕获 |
|---|---|
| M1 `RadiusCellScan` 里 `rows := st` | **7/8 FAIL** |
| M2 分批步长 `u.nc → 2*u.nc` | **7/8 FAIL** |
| M3 在 S2 代码起点前 `__builtin_trap()` | **7/8 崩溃** |
| M4 在 `RadiusQueryCells` 入口 `__builtin_trap()` | **8/8 崩溃** |

M3/M4 的差集 ⇒ **`cells-c4like-k8` 进了函数但在既有入口闸（L1743–L1786，两个包逐字节相同）里
`return false`**，退回标量链、对 S2 零覆盖。⇒ 本包的覆盖是 **7/8**，覆盖 `DD=2/3`、fp32/fp16、
`k=16/32/64/128`、稀疏/稠密、`ign` 开/关。细节见 `build/s2impl/COVERAGE.md`。

`_suite_vec.py` 的 29 个用例（`m ≤ 97`）`armWorth` 为负，**一次都不进 cells 臂**，对新分支零覆盖（与父包相同）。

## 残余风险（本机无法排除）

1. **`xslab` 2048→1024 让点集侧迭代数 ×2、DMA 次数 ×2。** 若真机每迭代固定价（DMA 发起 + `PIPE_ALL`）
   明显大于 300 cycle，这一项会吃掉可观比例的收益。这是本包**最可能被一枪打死**的读数
   （见 `COVERAGE.md` 末节）。
2. **`slab` 2048→512** 使 y 侧 DMA 次数 ×4（每核 10 → 40 次，每次 4 KiB）。同样落在固定价上。
3. `packed` 每格只有 1 344 个槽（父包 4 096）：稠密 fixture 下刷新次数变多，
   `RadiusCellExact` 的调用次数上升（lane 总数不变，但每包固定开销 × 次数）。
   本地 `cells-c4like-dense64` 已过，未在真机测过。
4. `rowsPer = 2048`（父包 8 192）：若某个 cell 的查询数 > 2 048（严重倾斜的数据分布），
   本包**fail-closed** 退回逐查询标量链（正确但慢）。判题是本均匀随机点集，`m ≤ 65536`、`nc=80`
   ⇒ 期望 ≈ 819 行/格，余量 2.5×。
5. UB 净增 2 560 B（`i32/o0row/o1row` 迁出死区）—— 与 AGENTS.md §0.7 第 5 条"加代码即税"同向，
   但本包在 µs 四格上不加任何执行指令（那三块只有 cells 臂用）。
