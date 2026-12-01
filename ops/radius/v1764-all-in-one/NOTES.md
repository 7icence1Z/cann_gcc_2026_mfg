# v1764-all-in-one —— 全合体：v1761（cells 满容 flush）+ v1762（c3 专属 NB/WSLOT/oIX）+ v1763（µs 四格整行向量落盘）

**状态：`sid：未发`。本包无真机、无判题额度 ⇒ 一切性能一律 `[UNVERIFIED]`，本地门禁只证语义与机制触发次数。**
本包**不新增任何机制**：它把三发已经各自成型、且被证明彼此 100% 正交的改动合到同一个二进制里，
使四项机制（含底座 v1760 的 `10×8` 网格）第一次同时在场，覆盖判题全部 7 格（c1/c2/c3/c4/c5/c7/c8）。

## 0. 一句话

- **底座**：`ops/radius/v1761-c5-1packet`（整目录复制，父包一字节未改）。
- **合入项 A**：`ops/radius/v1762-c3-nb4k-wslot` 的 3 个 hunk —— c3 专属 `NB = 4096` + `isC3Nb4k` 跳过 `oIX` +
  缩窄 `WSLOT`（`+27/−5` 行，全在 `RadiusGridScan` 的常量/布局段）。
- **合入项 B**：`ops/radius/v1763-us4-vecrow` 的 6 个 hunk —— µs 四格单块零除法零标量整行向量落盘
  （`Cast` 前置 shim 声明、`oIX` 造 `ixi`、`d2` 自环投毒、`Duplicate + 2xCast + PipeBarrier<PIPE_ALL>()`，
  `+53/−7` 行，全在 `RadiusGridScan` 的建表段与查询内循环）。
- **双保险**：`canSmallVec` 末尾**显式**追加 `&& (!isC3Nb4k)`（见 §3），不靠两个门的上游数学关系。

## 1. 血统与文件校验

```
v940-c2vec  (基准 33.595)
   └─ v1750-win-combo (sid 6b0919c385ad43bbe08c8a65, 8/8 Pass, 34.03)
        ├─ v1761-c5-1packet   ← 本包底座（整目录复制）
        │     └─ v1764-all-in-one  ← 本包
        ├─ v1762-c3-nb4k-wslot  ← 合入项 A（只取 op_kernel/radius.cpp 的 3 个 hunk）
        └─ v1763-us4-vecrow     ← 合入项 B（只取 op_kernel/radius.cpp 的 6 个 hunk）
```

`v1760-base-10x8` 是 v1761/v1762/v1763 的共同底座（10×8 网格，M1），故本包的四项机制是：

| 代号 | 来源包 | 机制 | 作用格 |
|---|---|---|---|
| **M1** | `v1760-base-10x8` | `RadiusQueryCells` 的 `DD==2 ∧ nc==80` 切分 `16×5 → 10×8`（真机 c4 `550.4 → 539.8 µs`） | c4 |
| **M2** | `v1761-c5-1packet` | `RadiusCellGroup` 动态**满容 `4096`** flush（c5 `2.00 → 1.00` packet，`isLast==true` 点亮 Q=8 整行落盘） | c5 |
| **M3** | `v1762-c3-nb4k-wslot` | c3 专属 `NB = 4096` + 回收 `oIX` 死槽 + `WSLOT` 精确收窄到 `(qs1−qs0)·k` | c3 |
| **M4** | `v1763-us4-vecrow` | µs 四格单块：`ixi` 恒等表 + `GatherMask(ixi)` 零除法 + `Duplicate/2xCast` 整行向量落盘 + `d2` 自环投毒 | c1/c2/c7/c8 |

**覆盖口径（"全部 7 格"）**：M4 覆盖 c1/c2/c7/c8 四格、M3 覆盖 c3、M1 覆盖 c4、M2 覆盖 c5 ⇒
**7 格各有专属热路径改动**；判题第 8 格 **c6 没有专属机制**（`isC3Nb4k` 要 `FP16` 而 c6 是 fp32、`canSmallVec`
要 `n ≤ NB` 且 c6 的 `NB` 仍是 512、`armWorth` 在 `n < 8192` 时恒为负 ⇒ c6 既不进 cells 臂也不进 M3/M4），
这正是本包"7 格"的口径，也是它相对 c6 的**已知不覆盖项**（§7 风险 1）。

### 文件校验（`op_host` / `tiling.h` / `tiling_key.h` 与 `v940-c2vec` 逐字节相同）

| 文件 | 字节 | md5 | 与 v940-c2vec |
|---|---|---|---|
| `op_host/radius.cpp` | 12 394 | `0EF3BB2B99F536484B11AAAA63611DA5` | **相同** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` | **相同** |
| `op_kernel/tiling_key_radius.h` | 322 | `617ECDA0A215F355F7493123EB2FEFC3` | **相同** |
| `op_kernel/radius.cpp` | **145 494** | **`3E0E5D46DD00597507A1FD02FEE363ED`** | 唯一改动文件 |

`op_kernel/radius.cpp`：**2 377 行**，`\r` 计数 **0**（LF-only）、控制字符 **0**（除 `\n`）、以 `\n` 结尾、
无 `(float)(<无符号表达式>)` 强转（新代码只有照抄的 `(float)st`，`st` 是 `int`）。

血统链 md5（全部 `CR=0`）：

| 包 | 字节 | 行 | md5 |
|---|---|---|---|
| `v1760-base-10x8` | 137 113 | 2 263 | `0A8F9F6EF7866C1B425D87534EB1229A` |
| `v1761-c5-1packet`（底座） | 140 239 | 2 302 | `F99D9714674E08C7BCF270F069114CD4` |
| `v1762-c3-nb4k-wslot`（合入 A 源） | 139 359 | 2 285 | `3D144889F2E830ADF76F7C986A9B17BA` |
| `v1763-us4-vecrow`（合入 B 源） | 139 312 | 2 309 | `3CAE43B9DD5C37334F936B2D50B31FEA` |
| **`v1764-all-in-one`** | **145 494** | **2 377** | **`3E0E5D46DD00597507A1FD02FEE363ED`** |

## 2. 合并方法（可复现、逐字节可核）

脚本：`build/v1764_merge/merge_v1764.py`（新建；不碰任何既有脚本）。

1. 用 `git -c core.autocrlf=false diff --no-index -U3` 取 `v1760→v1762` 的 3 个 hunk 与 `v1760→v1763` 的 6 个 hunk；
2. 每个 hunk 的「旧块」在目标文件里必须**恰好命中 1 次**才做字面替换（不模糊匹配、不猜偏移）；
3. 脚本内置四条自检，全部 PASS 才落盘：
   - `h2` 打到 `v1760` 上 **逐字节等于 `v1762`**；
   - `h3` 打到 `v1760` 上 **逐字节等于 `v1763`**；
   - 两种施加顺序（`h2→h3` 与 `h3→h2`）**逐字节相同** ⇒ A/B 全正交；
   - 合并结果前 1 713 行 == `v1760+h2+h3`，尾部 589 行 == `v1761` 自 L1714 起（v1761 的 cells 臂改动原样保留）。

`git diff --no-index` 读数：vs v1761 `+87/−12`、vs v1762 `+117/−25`、vs v1763 `+93/−25`。

**与 v1761 的差异只有两处、且零重叠**：M3 的常量/布局段（`NB` / `oIX` / `WSLOT`）+ M4 的建表段与查询内循环。
v1763 的 `canSmallVec`/`ixi` 插入点（`#if !NRC_GM_PLANE` 之前）与 v1762 的三个 hunk 相距 ≥90 行，
v1763 最后一个 hunk（查询内循环）在 v1762 全部 hunk 之后 —— 这是 §2 第 3 条自检的实测结论，不是估计。

## 3. 正交性论证 + `canSmallVec` 双保险（本包唯一的"新代码"）

**为什么 100% 正交（逐条可查）**：

- **触发域不相交**：`isC3Nb4k` 要求 `DD==2 ∧ FP16 ∧ a.k ≥ 64 ∧ (qs1−qs0)·a.k ≤ 4096`；
  `canSmallVec` 要求 `n ≤ NB ∧ !segGate ∧ wOK ∧ 0 < kk ≤ 64 ∧ (kk&7)==0`。
  判题 c3 的 `n ≈ 16 384+` 而 `NB = 4096`（`isC3Nb4k` 档）⇒ `n ≤ NB` 恒假；且 c3 的 `(qs1−qs0)·a.k` 远大于 4096
  ⇒ 反过来 `canSmallVec` 档（`n ≤ NB`、单批小 shape）也不满足 `isC3Nb4k` 的门 ⇒ **两者不可能同时为真**。
- **UB 布局不相交**：`isC3Nb4k` 时 `cur` 跳过 `oIX`（省 `NB*4 = 16 384 B`）；`canSmallVec` 时 `ixi` 复用 `oIX`
  这个**已被预留**的 16 KB 槽 ⇒ 一个"不要这个槽"、一个"用这个槽"，同一档内只能发生一件事。
- **屏障/常量不相交**：M3 只动 3 个常量与 1 个 `if`；M4 只动建表段与内循环；`PipeBarrier` 数量互不影响。

**双保险（本包相对两个源包的唯一新增代码）**：`op_kernel/radius.cpp` L1118–L1126

```cpp
const bool canSmallVec = (n <= NB) && (!segGate) && wOK && (kk > 0) && (kk <= 64) && ((kk & 7) == 0)
                         && (!isC3Nb4k);
```

即使上游数学关系哪天被改动（例如 `n` 的定义、`NB` 的门、或 `oIX` 的预留条件变了），
`isC3Nb4k` 档也**永远不会**走 `ixi` 路线 ⇒ 结构上保证「`oIX` 未被预留 ⇒ `ixi` 未被使用」，
而不是只把这条不变量留在注释里。这一段是**纯防御**，不改变任何一格的触发次数（§6 的 `--probe` 计数与源包逐项相同）。

## 4. UB 预算与安全边界（合并后逐条复核）

- **c3（M3 档）**：`ubEnd = 139 968 B`；`+ oW0/oW1 = 2 × 2880 × 8 = 46 080 B` ⇒ `wEnd = 186 048 B`
  `≤ 188 KB (192 512 B)` ⇒ `wOK = true`，整段攒批 `DataCopyPad` 落盘保住（与 v1762 的算术逐位相同）。
- **`!isC3Nb4k` 档**：`oIX` 偏移与 v1760/v1761 **逐字节相同** ⇒ µs 四格与 c4/c5/c6 的 UB 布局零位移。
- **M4 不新增张量**：`ixi` 是 `oIX` 死槽的 `LocalTensor` 视图（0 新增 UB）；`qbuf` 是 `oTT + 256` 的 64 lane 视图，
  落在原 `oTT`（`NB*4` B）内部；`sk.u0/sk.u1` 是已有的两行攒批缓冲。
- **M4 的写对齐**：`wr8 = (wr+7) & ~7` ⇒ 行首 `q*kk`（`kk` 是 8 的倍数）+ 长度 `wr8` 都是 32 B 整数倍；
  `sk.u0/u1` 本身 64 B 对齐（`oW0/oW1` 由 `(ubEnd+63)&~63` 给出）。
- **不新增任何 DMA**：唯一的 `DataCopyPad` 仍在 `RadiusCellExact` 与 chunk 落盘处，形态与父包逐字相同。
- **AICore 禁 `unsigned↔浮点` 强转**：新代码里唯一浮点转换是照抄的 `(float)st`（`st` 为 `int`），已核。

## 5. 预登记判据（继承三包，本包不新增性能判据）

本包是**合体包**，判据按"M1+M2+M3+M4 同向、互不抵消"取**交集**，任一格 WA/RE 立即作废（不看性能）：

| 格 | 兑现线 | 来自 |
|---|---|---|
| c1 | `< 8.1 µs` | v1763 |
| c7 | `< 8.4 µs` | v1763 |
| c5 | `≤ 210 µs`（且 c4 `≤ 550 µs`） | v1761 |
| c3 | 相对 v1760 `−2%` 以上（v881 的 −4.2% 在 c3 单格复现） | v1762 |
| c4 | `≤ 550 µs`（`10×8` 的 −1.9%，且不得被 M2 抬高） | v1760/v1761 |
| c6 | 不变差（无专属机制；`packet+slab = 4096` 已贴顶，最脆） | 风险项 |
| c2/c8 | 窗口计：`±0.18 µs` 内视为不变；只看 c1/c7 是否兑现 | AGENTS §0.6 |

**最重要的单条**：`v1760→v1761→v1764` 三步必须**逐格 µs** 比（不许与几天前的台账比，AGENTS §2 第 3 条）。

## 6. 门禁（本地全部实跑；只证语义/机制，不证性能）

| 门 | 命令 | 结果 |
|---|---|---|
| 向量臂回归 | `_suite_vec.py v1764-all-in-one` | **PASS 29/29**（A==B 逐用例 True） |
| cells 臂回归 | `_suite_cells.py v1764-all-in-one` | **PASS 8/8** |
| seg 回归 | `_suite_seg.py v1764-all-in-one` | **PASS 13/13**（seg 支路 A/B 同码，属同义反复，只钉基准） |
| 跨包逐字节黄金对拍 | `_golden_cmp.py v940-c2vec v1764-all-in-one` | **PASS 8/8 逐字节相同**（kernel crc32 `E718E4ED`） |
| 判题拓扑 cells 对拍 | `v1032_pc.py v1764-all-in-one 40` | **PASS 8/8** |
| host 语法 | `hostwin/host_syntax_check.py v1764-all-in-one` | **PASS**（B 态：开关行没找到，跳过） |
| 发炮前静态体检 | `_prefire_check.py ops\radius\v1764-all-in-one --parent=ops\radius\v1760-base-10x8` | **PASS，0 err / 0 warn**（差分 144 行） |
| 稀疏档 + 插桩 | `v1720_sparse_gate.py v1764-all-in-one --ref=v940-c2vec --bn=40 --probe` | **PASS 5/5** |

**`--probe` 关键读数（`bn = 40` 判题拓扑，本包 → 判据）**：

| 用例 | `cells_cores` | `Σnq` | `grp` / `exact` | `tile_hits` | `scalar_fb` |
|---|---|---|---|---|---|
| `c5-sparse-f16-k64` | 40/40 | 5 100/5 100 (= m) | 40 / **40** | **5 100/5 100** | **0** |
| `c4-sparse-h37-k64` | 40/40 | 6 000/6 000 (= m) | 80 / 80 | **6 000/6 000** | 0 |
| `c4-sparse-ign-k64` | 40/40 | 6 000/6 000 | 80 / 80 | 2 990（`ignSame` 只投毒自环，非整行） | 3 010 |
| `c4-sparse-zero-mix` | 40/40 | 4 096/4 096 | 80 / 80 | 4 096 | 0 |
| `c4-dense-k64` | 40/40 | 4 096/4 096 | 80 / 80 | 4 096 | 0 |

⇒ **c5 `exact = 40`（1.00/格）且 `tile_hits = 5100/5100`、c4 `tile_hits = 6000/6000`** —— 任务书要求的两条判据全中；
且 5/5 `A==B`、`B == v940-c2vec B` **逐字节相同** ⇒ 加大窗口 + c3 档 NB + 整行向量落盘**都没有**改变 first-K 扫描序。

⚠️ 本地 shim 无 UB 越界 / 对齐 / 排序模型 ⇒ 以上全绿**不等于**真机不炸；UB 安全边界见 §4 逐条。

## 7. 风险与不覆盖项（给下一棒）

1. **c6 是唯一没有专属机制的格**：它是 fp32、`k < 64` ⇒ `NB` 仍是 512（`v381-nb512` 的 −20.9% 保留），
   `armWorth` 在 `n < 8192` 时恒为负 ⇒ 不进 cells 臂。**M2 的满容 flush 门在 c6 的代码路径上存在但触发面不变**
   （c6 每核 `packet + slab = 4096` float 已贴顶），是本包最可能先崩的一格。
2. **c3（M3）与 µs 四格（M4）的收益互相独立**：若 c3 没兑现，先查 `isC3Nb4k` 门是否在判题 c3 上真成立
   （`(qs1−qs0)·k ≤ 4096`），不要怀疑 M1/M2/M4。
3. **本地门禁 `bn=1` 偏置**：§6 的 8 门里只有 `v1032_pc` 与 `v1720_sparse_gate` 跑 `bn=40`；其余是全 `bn=1` 的语义门。
   `c1/c7` 的 `canSmallVec` 在判题 `m = 75` 下每核只有 ~3.75 条查询，属门禁覆盖外（AGENTS §9 第 ⑳ 条）。
4. **本包未发炮**，`sid：未发`。任何"实测/已验证"字样都只指本地 shim 语义对拍。
