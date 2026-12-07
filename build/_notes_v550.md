# v550-seghalf —— **fp16 也进 seg 向量支**

> **状态：未发**（sid = **未发**）。本包**没有任何真机读数**；下面三道门禁与两发负控制**全部是本机 shim 结果**。
> 本文件只写本包自己的 sid（未发）。

血统：`v545-segvec2`（`op_kernel/radius.cpp` md5 **`D3572838E065E3C99C24FD2BDCF05798`**，155 962 B / 2 462 行），
它本身是真机 **8/8 Pass、均分 21.86**、未发。本包 = 它 + 下面这一处改动。

---

## §1 血统与自校验

| 项 | 值 |
|---|---|
| 基线内核 md5 | **`D3572838E065E3C99C24FD2BDCF05798`**（155 962 B / 2 462 行） |
| 本包内核 md5 | **`__MD5__`**（__BYTES__ B / __NLINES__ 行） |
| 生成脚本 | [`build/_mk_v550.py`](../../../build/_mk_v550.py)：8 处锚点各 `assert count == 1`，可整包重放 |
| 文档模板 | [`build/_notes_v550.md`](../../../build/_notes_v550.md) |
| 四个上传文件 | 只改 `op_kernel/radius.cpp`；`radius_tiling.h` / `tiling_key_radius.h` / `op_host/radius.cpp` **逐字节同基线**（已逐个核 md5） |

## §2 唯一变量

`RadiusScanQuery` 里 seg 扫描的**向量臂从「fp32 专用」放开成「fp32 + fp16」**。具体四处：

1. `vecOK` 去掉 `(!FP16)` —— 本包唯一一行条件变化；
2. `RadiusSegRange` 模板化为 `<int DD, bool FP16>`，fp16 时用「半精度原面 `DataCopy` + `Cast`」代替 fp32 的 `DataCopyPad`；
3. fp16 多一块 UB（`SEGV_ORAW16` = 45376，6144 B ⇒ 末尾 51520 B < 64 KB），**既有 8 个槽位地址一个没动**；
4. 向量臂连到 **两个入口**：旧的 `v313` 三区（fp32 分支逐字节不变）+ 新增的 `bhead` 两段。

行号（`read` 工具口径，共 __NLINES__ 行）：

| 位置 | 行 |
|---|---|
| `constexpr uint32_t SEGV_ORAW16` | **L__LRAW16__** |
| `template <int DD, bool FP16>` + `RadiusSegRange` 签名（新增 `LocalTensor<half> rawH`） | **L__LSEGRANGE__** 起 |
| fp16 载入 + `Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD))` | **L__LCAST__** |
| `LocalTensor<half> vrawH(TPosition::VECCALC, SEGV_ORAW16, …)` | **L__LVRAWH__** |
| `const bool vecPath = vecOK && (v313 \|\| (FP16 && bhead));` → `if (vecPath) {` | **L__LGATE__** |
| `if (v313) {` / 新增的 `bhead` 两段 | **L446** / **L__LBHEAD__**–L484 |

### §2.1 ⚠ 必须正面报的一条：**c7 不在本包的覆盖面上（它不是 seg 格）**

任务书的前提是「c7/c8 都被 fp16 挡在向量支外，收益按 `tbest×2` 计是 c7 +17.7、c8 +15」。
本包只能兼顾**其中一格**，证据链如下（全部出自本仓代码与普查文档）：

| 格 | fp16 | 多批 | `seg` | 实际路由 | fp16 在向量臂上？ |
|---|---|---|---|---|---|
| c2 | 否 | bx=2, by=2 | 真 | gate322 假 ⇒ `probe=1, bhead=0` ⇒ `v313` 三区 | 已是向量（fp32，v545 已改） |
| c8 | **是** | bx=2, by=2 | 真 | gate322 **真** ⇒ `probe=0, bhead=1` ⇒ `RadiusScanQuery` 的 else 分支（**纯标量两段**） | **本包修的就是它** |
| c7 | 是 | bx=by=1 | **假** | `RadiusRunRange` 的 L2104 门 ⇒ `RadiusGridScan<,true>` / `RadiusVecGateScanHalf` | **本来就在向量臂上** |

- `bx=by=1` 的是 **c1/c3/c4/c5/c6/c7 六格**；多批只有 c2、c8
  （形状普查见 `build/research/specialize/REPORT.md` §2.1；tj 版口径 `bx=2, by=2` 见 `build/devlab/notes/PORTAL_STATE.md`）。
- c7 是 `!seg` ⇒ 自 `v361-fp16grid` 起就走 `RadiusGridScan<,true>` ⇒ **本包对 c7 的收益恒为 0**：
  不是「少一点」，是**这条路上根本没有 c7**。
- 因此本包的收益上限 ≈ c8 一格。按任务书自己的口径（`tbest×2` ⇒ c8 +15 分、÷8 摊到均分）是 **均分 +1.9**，
  而不是 +4（+4 那笔账里有 c7 的 +17.7）。

### §2.2 ⚠ 反向风险：同一条路上已经有**一个已实测的变慢先例**

v545 就是把 c2（fp32）改成同一条向量三区的那一炮，真机读数：**c2 从约 20.5 µs 变到 27.168 µs**（唯一的负项）。
病根：c2 是 `m=20 / blockDim=20` ⇒ **每核只有 1 条查询**，而向量臂的固定开销（造表、每段调用的车道启动与判据）
一条也摊不掉。**c8 同样是 `m=20`、`blockDim=20`**，且它的 `t/tbest`（2.95×）比 c2 还小 ⇒ 同一份固定开销在它身上占比更高。

⇒ 本包存在与 c2 **完全同型**的变慢风险。这个风险本机**测不出来**（shim 不计时，且本项目明确规定「仿真只能证语义，
不许当性能证据」），而判题机 µs 格的单发分辨率只有 ±3 µs（同字节两发实测）到 ±7 µs（门户状态页的最新口径）。

## §3 为什么这个形态不用猜签名

本包**没有引入任何本仓没跑过的 API**：

| 用到的 | 逐字先例（同一份文件内） |
|---|---|
| `DataCopy(LocalTensor<half>, GlobalTensor<half>, uint32_t)` | `RadiusGridScan<,true>` L985 / L1407（真机 8/8 Pass 多次） |
| `Cast(LocalTensor<float>, LocalTensor<half>&, RoundMode::CAST_NONE, int32_t)` | `RadiusGridScan<,true>` L986 / L1410（`v511-f2cast` 先例） |
| `LocalTensor<half>` 建在 `TPosition::VECCALC` 上 | L939 `rawH` |
| `GlobalTensor<half>::SetGlobalBuffer(__gm__ half*)`（一参版） | L956-957 |
| `SetFlag/WaitFlag<HardEvent::MTE2_V>(0)` | 全包 30+ 处 |

反面对照（不猜）：`Cast` 只有 half↔float 两个重载，**没有 float↔int32** ⇒ 本包不做「把 float 表转成 int32」那种事
（那属于另一个包的变量，与本包正交）。

## §4 语义等价性（为什么必须逐字节相同）

1. **数值**：`RadiusHalf2Float(h)` 与 `Cast(… CAST_NONE)` 都是「半精度→单精度的无损扩展」（同一个 T 存库格式）；
   之后加减乘全部在 float 上、运算顺序逐项相同（`(a0²+a1²)[+a2²]`）⇒ `d2` 逐位相同 ⇒ 判据与排序都不变。
2. **块格**：两个 dtype 都按 `SEGV_NB = 1024` 切块，起点 `nb0 = lo/1024*1024` 对齐到**全局**块界（不按 lo 切）；
   fp16 引擎上 32 B = 16 个 half，`DD*16` 与 fp32 的 `DD*8` 都是 32 的倍数 ⇒ GM 起始元素的 32 B 合规性与 fp32 一致。
3. **落点**：字节偏移表 `ix[t] = t*DD*4` 是对 **`Cast` 之后的 float 交错面** 建的（每点仍是 `DD*4` 字节）
   ⇒ 表、`Gather`、`GatherMask`、取出时 `/(DD*4)` 回原 **一个字都不用改**。
4. **区域顺序**：`bhead` 两段与标量 `p0end/p1end` 同序、同界、共用同一个 `cnt`/`cap`；
   `RadiusSegRange` 的块内命中序 = `GatherMask` 升序 + 块升序 ⇒ 与标量升序扫描同序（v545 的三区已证这一点）。
5. **越界查询**（`b >= bx`）：上游已把 `xbe` 钳到 `n` ⇒ 两段变成 `[xb,n)` + `[0,n)`，与标量**同样重复扫一遍**
   （语义超集，不是替换）。这条路径由 `bhead-f16-by4-*` 两格专门覆盖。
6. **空批**（`xb >= xbe`）：`RadiusSegRange` 开头 `if (hi <= lo || cnt >= cap) return;` ⇒ 与标量同为空读。

## §5 三道门禁 + 两发负控制（本机，全部已跑）

| 门 | 命令 | 结果 |
|---|---|---|
| seg 语义双列对拍（`probe=1`，v313 入口） | `python -X utf8 -B build\_suite_seg.py v550-seghalf` | __G_SEG__ |
| **seg 语义双列对拍（`bhead=1`，判题 c8 的真实入口）** | `python -X utf8 -B build\_suite_segb.py v550-seghalf` | __G_SEGB__ |
| 全包向量臂对拍（bx=by=1 全形状） | `python -X utf8 -B build\_suite_vec.py v550-seghalf` | __G_VEC__ |
| 包结构闭包校验 | `python -X utf8 -B build\_segchk_pkg.py ops/radius/v550-seghalf` | __G_PKG__ |
| **负控制**（证明上面的绿**有分辨率**） | `python -X utf8 -B build\_neg_v550.py` | __G_NEG__ |

两条诚实边界：
- 全部是**本机 shim**（`shim2dt.h` 的真语义实现），只证**语义**，**不证工具链 legality**。
  本仓已有先例：`v510` 在 shim 上 29/29 PASS，真机报 `unsigned→float` 编译错。⇒ 发炮前仍必须有一次真机 `rc=0`。
- 基线的 `_suite_seg.py` 对 fp16 是**空跑**（fp16 被 `vecOK` 挡在外面，`gmsk B=0`，`A==B` 没有信息量）。
  本包之后 `gmsk B` 才 > 0 ⇒ **这一列就是「新支真的执行了」的机器证据**。

## §6 预期收益（全部 `[UNVERIFIED]`）

| 情形 | c8 `t/tbest` | 按任务书口径 |
|---|---|---|
| 乐观（真拿到 `tbest×2`） | 2.95× → **2.0×** | 该格约 +15 分 ⇒ **均分 +1.9** |
| 悲观（与 c2 同型，−25% 相对变慢） | 2.95× → **3.9×** | 该格为负 ⇒ **均分约 −0.5 ~ −1** |
| 无变化（固定开销吃掉全部省下） | 2.95× 不变 | 0 |

判据只能是**一发真机读 c8 方向**；本项目现行门禁是「只发预期均分 > +0.5 的包」，而本包的预期值横跨正负。

## §7 能不能只凭本机证据发

**不能。** 本包只证了语义；它要赢的是一个 ×µs 级、期望收益 < 5 µs 的格子，而**同一条路的机制在 c2 上已被实测为负**。
它不是「稳赚的优化」，而是「一次能裁决 c8 到底吃不吃向量化的诊断实验」。

---

## §8 两发负控制的具体做法（可重放）

`build/_neg_v550.py` 各注入一处、各跑完两套对拍台、跑完**必按锚点重建**并核对 md5/字节数：

| 注入 | 期望 | 实测 |
|---|---|---|
| N1：取出回原 `sl[r]/(DD*4)` → `… + 1` | **所有** seg 向量支（fp32+fp16）错位 ⇒ 两套台子都红 | `_suite_seg` 8/8 红、`_suite_segb` 19/26 处红 ✓ |
| N2：fp16 载入长度 `nfh` 折半 | **只有** fp16 支失效；fp32 必须仍绿（唯一变量纪律） | `_suite_seg` 只红 fp16 那 1 格；`_suite_segb` 只红 5 个 fp16 格 × 2 入口 = 10 处，fp32 两个入口仍绿 ✓ |

两发之后重跑 `build/_mk_v550.py` 复原，md5 回到 `__MD5__`、字节数回到 __BYTES__。

## §9 读数

**未发。sid = 未发。**
