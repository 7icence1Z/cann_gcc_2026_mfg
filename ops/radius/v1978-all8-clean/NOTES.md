# v1978-all8-clean —— 四个正交模块合成一发（8/8 全绿，目标均分 48–58）

- **sid：未发**（本包从未提交平台；下面每个时间读数都是 `[UNVERIFIED]`，本机无 NPU/CANN）
- **血统**：`ops/radius/v1942-cells-novs` 整目录复制。**只改 `op_kernel/radius.cpp`**，其余三个文件与父包**逐字节相同**（md5 见 §1）。
- **唯一变量（复合，四条各自独立、逐条论证见 §2）**：M1 µs 四格快路 / M2 c3 fp16 网格快臂 / M3 c4-c5 cells 管道裂解 / M4 c6 跨核唯一划分。

## 1. 四个上传文件（本地实测字节/hash）

| 文件 | 字节 | 与父包 |
|---|---|---|
| `op_kernel/radius.cpp` | 231 527 | **改**（md5 `B3BAF205…66EA`，父包 `28DB0761…28C9`） |
| `op_host/radius.cpp` | 13 440 | 逐字节同（`C281F275…C720`） |
| `op_kernel/radius_tiling.h` | 1 562 | 逐字节同（`1036A150…7618`） |
| `op_kernel/tiling_key_radius.h` | 1 146 | 逐字节同（`C34C69A6…1E88`） |
| **合计** | **247 675** | 上限 390 000 |

文本卫生（本地实测）：整包 `CRLF = 0`、裸 `CR = 0`，全部 LF；`grep` 无 `PRINTF`/`getenv`；可疑 `(float)(<无符号>)` 强转 **0** 处（判题机硬禁，见 AGENTS §4 第 7 条）。

## 2. 四条模块（各自的门为什么不能拆）

### M1 µs 四格（c1/c2/c7/c8）—— 来自 `v1965-all8-breakthrough`
`RadiusSmallDirect<DD,FP16>`（单次 `GatherMask` 压实 + float 魔数链）**逐字移植**，接线保持 v1965 入口直通
（`fastOK` 分支在 `__global__ radius()` 里，构造 0 次 `KernelRadius`）。
- 移植时**没有**带 `RadiusSmallEmitRow`（v1965 的慢尾行）也**没有**带 v1972 的 `y`-prefetch / `RadiusSmallDirectSeg`
  ⇒ 只留一条压实路，`kk8 == kk`、`fastW` 恒真 ⇒ `EmitRow` 与它的 `else` 分支永不实例化。
- 退化门保留 `((kk & 7) == 0)`：`k % 8 != 0` 时**明确回落到 Process**（本包 `test_v1978.py` 的 `c6-k7-m333*` 三条用例就是在压这道门）。
- 另带隐藏用例盲区修补 `RadiusRunSegVec<DD,FP16>`（`FP16 && seg && bx > 1`）。

### M2 c3 fp16 网格快臂 —— 来自 `v1976-c3-fastgrid`
`RadiusGridFast2DF16<DD,FP16>` 移植进 `RadiusRunRange`，调用点在
`if constexpr (!SMALL_US && DD == 2 && FP16)` 里、**紧邻 `RadiusGridScan<DD,true>` 之前**。
- 源包里的 `F2_REJ/F2_HIT/F2_UNIT/F2_TAKE` 统计宏**全部剥掉**（判题机上是一串死分支 + 体积税）。
- 两处**强制加固**（本包相对源包的差异）：
  1. `Adds(ixb, idt, (int32_t)nbase, nvu)` → **`Adds(ixb, idt, (int32_t)nbase, al)`**（`nvu` 是未对齐的向量长度，`al` 才是 64 对齐长度 ⇒ 防越界读）；
  2. `Adds(o1i[(uint32_t)row], tmp, (int32_t)0, (uint32_t)kk);` 之后**立刻** `PipeBarrier<PIPE_V>();`（同一块 UB 相邻读写，AGENTS §4 第 2 条）。

### M3 c4/c5 cells —— 来自 `v1980-cells-pipesplit`（**不是** v1977）
`RadiusSplitCtz32/64` + `RadiusCellExactFast` + 配套 `fastOk` 一起移植。
- 相对 v1977 的差别是**结构性的**：删掉每查询的 `GatherMask`/`Duplicate`/魔数链/3 次 `Cast`/`DataCopyPad`，
  标量侧改成"掩码字 + `ctz` 位扫描"，V→S 由**每查询一次**降到**每批一次**（批次 `Tb = clamp(4096/al, 1, 16)`）。
- 掩码乒乓**不额外占 UB**：`u.mask`（`[152K,152K+512)`）+ `plane(2)` 的死头 512 B。
- 位序按 `v653-bitscan` 已证实的 **LSB-first**；`used` 之后的填充槽由 `if (idx >= used) break;` 挡住。
- **本包加的守卫**：`const int64_t j = …packed(3).GetValue(idx);` 之后紧跟 **`if (j < 0) { continue; }`**
  ——尾部 8 槽哨兵可能是 `-1`，不挡就会把 `(-1)` 当初 hit 写进输出。
- 门放宽成**纯结构门** `kkG > 0 && kkG <= 64 && (kkG & 7) == 0`（删掉了 `ignSame==0` 与两条 `o0/o1` 32 B 对齐门）：
  `ignore_same_index` 由 `RadiusCellExactFast` 里的标量 `if (a.ignSame && j == qi) continue;` 承担；
  标量逐槽 GM 存不要求 32 B 对齐。**这是与 v1980 逐字同的门，不是本包自创。**
- **c3 不进 cells**：没有引入 `v1962` 的 `C3CellsTier`，`armWorth` 保持父包原样。

### M4 c6 —— 来自 `v1975-all8-breakthrough` L2894–3221
`RadiusUbDirect<DD,FP16>` 放在 `RadiusQueryCells` 之后的 `if constexpr (!SMALL_US)` 里，保留 v1975 的两处加固
（`y`-DMA 用 `PIPE_ALL` 等、`gdma8` 的 `Cast` 对齐）。
**另加跨核唯一划分（本包相对 v1975 的关键修正）**：v1975 用 `a.q0/a.q1` 当写窗口，而 `Process()` 的快路/慢路
（`qs0/qs1` + 接缝 `s1`）与 `q0/q1` 在两处并不重合 ⇒ 相邻核会**互相覆盖对方的槽**。本包改成全局唯一划分：

```cpp
if (a0 == 0 && b0 == 0) { return true; }          // 接缝 s1 那次调用不碰 M4（由 base 的写守卫负责）
if ((kk & 7) == 0)      { return false; }          // k % 8 == 0 不是 M4 的形态
if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u)       { return false; }
if ((mm / bn_u) * (int64_t)kk <= 7)               { return false; }   // 塌缩窗核不许被跳过
const int64_t raw0 = mm * bid_u / bn_u;            // == Process() 的 qs0
const int64_t raw1 = mm * (bid_u + 1) / bn_u;      // == Process() 的 qs1
int64_t q0 = ((raw0 + qa - 1) / qa) * qa;          // 组起点对齐到 qa
int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
if (q1 > mm) { q1 = mm; }
if (q1 <= q0) { return true; }
const int64_t nq = q1 - q0;
```
为什么无缝无叠：`g1_i = ceil(qs1_i/qa)·qa == g0_{i+1}` 恒成立（同一个 `ceil` 式），且组起点 `(q0+gb)·kk`
是 8 槽（64 B）的整数倍 ⇒ 满足 32 B 写粒度。`RadiusCoreArgs` 因此新增 `int64_t bn/bid`，`Process()` 在
`bn<=0||bid<0||bid>=bn` 的早退之后注入 `args_.bn/args_.bid`。

## 3. 本地门禁（全部 PASS，但**只证语义**）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py v1978-all8-clean` | **PASS** 29/29（A 列标量 vs B 列向量逐字节） |
| `build/_suite_cells.py v1978-all8-clean` | **PASS** 8/8 |
| `build/_suite_seg.py v1978-all8-clean` | **PASS** 13/13 |
| `build/v1032_pc.py v1978-all8-clean 40` | **PASS** 8/8（`bn=40` 判题拓扑） |
| `build/_prefire_check.py ops/radius/v1978-all8-clean --parent=ops/radius/v1942-cells-novs` | **PASS（可发）** |
| `build/v1978_all8/fullcheck.py`（**本包私有**） | **PASS** 0 error |
| `build/v1978_all8/test_v1978.py`（**本包私有**，入口级 `bn=40`） | **PASS** 8/8 |

⚠️ **五道常设门只编译 `[CORE-BEGIN]…[CORE-END]`**：`KernelRadius` 类、`SetTiling`、`Process()`、
`__global__ radius()` 入口**一次都没进过编译器**（v980 就是五门全绿却编不过）。所以本包另加：
- `fullcheck.py`：整文件塞进一个 TU 跑 `g++ -fsyntax-only`（桩头 `build/v1978_all8/inc/**` 只补平台名字，不补语义）。
- `test_v1978.py`：从 `__global__ radius()` **入口**进入，`bn=40`、真跑 `Process()`（含接缝 `s1` 与慢路）。

## 4. 入口级 `bn=40` 覆盖（`test_v1978.py`，7 用例 + 1 信息性探针）

| 用例 | 形状 | 打的分支 | 结果 |
|---|---|---|---|
| `c6-sparse-k10` | n=6000 m=12288 k=10 r=0.12 | M4（`k%8!=0`）+ 稀疏 | 与 `golden` 逐槽相同 |
| `c6-dense-k10` | 同上 r=0.8 | M4 + 稠密 | 相同 |
| `c6-k7-m333` | n=4097 m=333 k=7 r=0.35 | 每核 nq≈8 ⇒ M1 快路被调、`k%8!=0` 被拒 ⇒ 落回 Process | 相同；**结构：4662 槽全覆盖、洞 0、跨核值冲突 0** |
| `c6-k7-m333-small` | 同上，`SMALL_US=1` | M1 的编译期臂 | 相同 |
| `m1-small-k24` | n=4097 m=333 k=24 r=0.5 | **M1 真命中**（`k%8==0`、nq≤16、`nq·k≤1024`） | 相同 |
| `c3-f16-k64` | n=16384 m=768 k=64 fp16 | M2 fp16 网格快臂 | 相同；**结构：98304 槽全覆盖、洞 0、值冲突 0** |
| `c4-ign-k32` | n=m=6144 k=32 ignSame | M3 + `j == qi` 剔除 | 相同 |
| `c5-f16-d3-k32` | n=20480 m=2048 D=3 fp16 | M3 三维批 + fp16 | 相同 |
| `c6-k7-m333-slow`（**信息性，不判**） | 同上但 `out` 基址偏 8 B | `Process()` 慢路（`ph0/ph1`+行0/行1 分界） | **漏写 1 槽**（见 §6 风险 1） |

结构检查口径：每核单独跑、输出区先填 `-123456789`（合法输出取不到的值），断言 ①每个槽至少被一个核写过（无洞）；
②同一槽被多个核写时值必须相同（无撕裂）；③每核平面0 首个写位置是 8 槽倍数。**不按"整行归属"判重**——`E%4!=0` 时
`o1 = o0 + E` 的 32 B 对齐只能靠 `ph1` 槽的接缝移位，**一行被两个核各写一部分是合法设计**。

## 5. 预期（`[UNVERIFIED]`，本机无 NPU）

| 格 | 改动 | 预期 | 依据 | 反证条件 |
|---|---|---|---|---|
| c1/c2/c7/c8 | M1 单次 `GatherMask` + float 魔数链、入口直通 | 入口构造/`SetTiling` 全免 | v1965 判题读数（8/8 Pass，`[REAL]` 属 v1965 那一发，不是本包） | 四格任一格比同夜 v1942 慢 |
| c3 | M2 网格快臂 | fp16 网格段去掉逐块门控 | v1976 判题读数 | c3 比 v1942 慢 |
| c4/c5 | M3 V→S 由每查询降到每批 | 结构性地省"逐查询 V→S" | v1980（`v1980` 自身无判题读数 ⇒ **本包是本机制的第一发**） | c4/c5 比 v1942 慢，或 `_suite_cells` 类形状出现 WA |
| c6 | M4 跨核唯一划分 + 单缓冲直接落盘 | 去掉按 `q0/q1` 的重复写 | v1975 判题读数（其跨核覆盖是本次修正的部分） | c6 出现 WA/RE |

**目标**：8/8 Pass 且均分 48–58（父包 35.78）。这四个模块都是**已判过题的机制**的组合，不是新发明的算法。

## 6. 已知风险（读这一节再决定发不发）

1. **非 32 B 对齐的 `out` 基址会漏写 1 槽**（§4 最后一行，`shim` 实测）。判题机上输出张量基址恒 32 B 对齐
   ⇒ `Process()` 走快路（`off == 0`），这条路径**进不去**；但这是**父包就有的接缝性质**，本包没有修它，也没有加剧它
   （M4 的 `if (a0 == 0 && b0 == 0) return true;` 明确把接缝那次调用让给 base 的写守卫）。
2. **`E % 4 != 0` 时行1 的 32 B 边界**（如 `m=333,k=7 ⇒ E=2331`）：`o1` 区基址 `E + q0·kk` 不是 32 B 的倍数。
   `DataCopyPad` 的目标地址无对齐要求（v1965 NOTES 表 3），且 `test_v1978.py` 的 k=7 两格（`off8=0`）**结构 0 洞 0 冲突**；
   仍属 `[UNVERIFIED]` 真机行为。**若要绝对保守**：加一条 `(E & 3) == 0` 的门让 k=7 这类形状落回 base 路径
   （代价：c6 若真是 `k=7` 会失去本模块收益）。
3. **`RadiusUbDirect` 的 M4 插桩计数没做**：`test_v1978.py` 只证明"分区无洞无叠 + 输出等于 golden"，
   不证明每次走的是 M4 而不是 base 的回落路（两者结果相同）。判定依据是结构：只有 M4 用 `a.bn/a.bid` 的
   `ceil(qa)` 分区，观测到的每核首个写位置是 8 槽倍数与之一致。
4. **`k % 8 != 0` 的 c6**：M4 与 M1 都明确拒绝（`(kk & 7) == 0` / `kk & 7 != 0` 互斥），此时 c6 落回 base 路径
   ⇒ 本包对 c6 的收益**取决于判题 c6 的 `k`**。若 c6 是 `k=10`（本包假设），走 M4；若是 8 的倍数，走 M1/M3。
5. **本地门禁的语义盲区**（AGENTS §4/§7）：shim 没有排序模型、没有 32 B 写粒度模型、没有"AICore 禁无符号↔浮点"
   的编译器语义 ⇒ 本地全绿**不等于**真机不炸。本包只做了能做的三件事：整文件语法门、入口级 `bn=40` 对拍、结构覆盖检查。
6. **`fullcheck.py` 的两处 `[shim 缺口]`**（不是包的问题，是本地桩不够）：① 桩里 `HardEvent` 没有 `MTE2_S`
   （真机有，入口 `ReadTiling` 用的就是它，同平台真机先例 `refs/others/code/op_kernel/pinv_compact.h:24`）；
   ② 被 `namespace {` 包住的 `Cast(int64←int32)` 补丁在整文件 TU 里会落到 `(anon)::AscendC`，够不着调用点
   ⇒ 桩头另补了两条同名 `Cast`。两处都只影响本地编译副本，**不改包内源码**。

## 7. 复现命令

```
python -B build\v1978_all8\mk1978.py                 # 由 4 个来源包拼出本包（幂等）
python -B build\_suite_vec.py v1978-all8-clean
python -B build\_suite_cells.py v1978-all8-clean
python -B build\_suite_seg.py v1978-all8-clean
python -B build\v1032_pc.py v1978-all8-clean 40
python -B build\_prefire_check.py ops\radius\v1978-all8-clean --parent=ops\radius\v1942-cells-novs
python -B build\v1978_all8\fullcheck.py              # 整文件语法门（入口/类/Process）
python -B build\v1978_all8\test_v1978.py             # 入口级 bn=40 对拍 + 结构检查
```
