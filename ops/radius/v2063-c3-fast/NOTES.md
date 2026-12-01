# v2063-c3-fast —— c3 的「每命中 2 次 int64 标量存」换成「每 (查询,块) 1 个位掩码 + 段末向量装配」

- **Parent**: `ops/radius/v2058-t8-halo2d-ycast`（在榜包；本包 = 它整目录复制后只改一处，见 §2）
  - parent 4-file `387,317 B`，`op_kernel/radius.cpp` md5 `a892bcc3b4`，`op_host/radius.cpp` md5 `7183ffb1ed`
- **本包 4-file**: `392,721 B`（< 390 KiB = `399,360 B`，余量 `6,639 B`），CRLF=0，`workspace=0`
- **本包 MD5**:
  - `op_host/radius.cpp`: `7183ffb1ed`（**与 parent 逐字节相同**）
  - `op_kernel/radius.cpp`: `3ee3a0f958`（`369,158 B`，parent 是 `363,754 B`，+`5,404 B`）
  - `op_kernel/radius_tiling.h`: `1036a15004`（与 parent 同）
  - `op_kernel/tiling_key_radius.h`: `afada4ae46`（与 parent 同）
- **正式读数：无**（sid **未发**）。本文件里出现的任何 µs / 分数只能是 `[UNVERIFIED]` 外推。

---

## 1. 为什么 c3 只能走这条路（诊断，全部有出处）

**① c3 进不了 `RadiusGlobalCSR<2,true>`，`RadiusTile4Scan<2,true>` 是它唯一的向量臂。**

`op_host/radius.cpp` L64–65 定 `wide_axis` / `SMALL_US`，L67–91 定 `USE_CSR`。c3 的形状
（`D=2, FP16, k<=32, 单批, n ∈ [16385,20480), m ∈ [512,1023)`）满足 `SMALL_US=0`；而 `USE_CSR=1` 的门里有
`a.m >= 1024` 与 `a.k >= 32` 两条 —— c3 的 `m <= 1023` 且（FACTS §66.1 第 1 条：全 8 格 `k <= 32`）`k ∈ {8,16,24,32}`
里三档 `k < 32` ⇒ **编译期就选不到 CSR 实例**。于是落到 `RadiusRunRange` 的 fp16 臂：
`RadiusGridScan<2,true>` 先试、失败后 `RadiusTile4Scan<2,true>`（kernel L3947–3962）。
`RadiusQueryCells` 在 c3 上被负 `armWorth` 挡掉（不是判据问题，是它自己的收益模型判负）。

**② c3 的 #1 结构瓶颈 = 命中点的逐条标量化（不是算术、不是 DMA）。**

`build/c3_hunt/REPORT.md`（devlab 48 AIV `[REAL]` 读数）：c3 整格 `71.146 µs`，其中入口地板 ≈`19.6`、
扫描占 `77.3%`；**逐命中标量化 = `27.7 µs`（m=800）/ `42.0 µs`（m=1210），≈`81 cycle/命中`，
占扫描的 `50~60%`**。机制在 `RadiusTile4Scan` 的命中分支里：每个命中点要做
`sel2.GetValue()` 取下标（V→S）×1、两次 int64 `SetValue` 写 `oW0/oW1` 的行槽、外加 `qct/qfl` 两次标量记状态。
`v580`（只删掉其中一次 `row0` 标量存）在真机上就 `−8.7%` ⇒ 这个桶的价是真的、且是"每次命中"计价的。
⇒ **逃逸方向只能是「命中点批量产出」**：把 `2 × int64 标量存/命中` 换成 `1 × 位掩码/（查询,块）+ 段末向量装配`。

**③ 为什么这不是已封方向。** AGENTS §0.5 第 5 条封的是「per-query GM DMA of hits」（`v378`）、
「`Cast` + bulk `Copy` 取出」（那也是逐命中标量取下标之后再搬）；封的**不是** "把命中先在 UB 里攒成定长池、
段末一次性向量化装配成行"。后者在 `RadiusSmallDirect` 上已被判题机验证过（`v1930-us4-novs`：`tmp0/tmp1` 预填 `-1`
+ 双 `GatherMask` + 定长写回，`c7 8.270 / c8 6.973` 新低）⇒ 本包是把同一条已验证的形态搬到 `RadiusTile4Scan`。

---

## 2. 唯一变量（具体到文件与行）

**文件**：`op_kernel/radius.cpp`，**函数**：`RadiusTile4Scan<DD, FP16, HT>`（L1464 起），
把「每命中 2 次 int64 标量存」换成：

1. **池**（L1568–1611 UB 布局）：每查询 `PST = 32 × nblk` 个 `int32` lane，按点块切成定长 32 的块
   （L1828 `poolc` = `oPOOL + (q·PST + nbi·32)`）；每个点块只装本块接住的前 `end = kk − 已收` 条（L1839）。
2. **位掩码**（L1856–1862）：每（查询,块）一个 `uint32`，`pos` 个低位为 1（`pos ≤ 32` ⇒ 一个字够），
   写进 `jm[q·(MST/4) + nbi]`。这一步取代了原先的 `qct/qfl` 两处标量记状态。
3. **段末装配**（L1895–1918）：每查询
   `Duplicate(jseq,-1,PST)` → `GatherMask(jseq, poolq, jmq, srcMode=true, PST, {1,1,0,0}, rsv)`
   → `Cast(int64 ← int32, kk)` ⇒ 直接就是 `oW1` 的 j 行；i 列同理（`Duplicate(jseq, qi, PST)` 后同一次 `GatherMask`）。
   每步之间一道 `PipeBarrier<PIPE_V>()`，标量→向量跨 pipe 用 `SetFlag/WaitFlag<V_S>`。
4. **省掉的标量工作**：`RadiusBandHit` 不再持有 `qct/qfl`，`RadiusPut2` 的两次 int64 `SetValue` 整段消失；
   逐命中只剩「读 1 个下标 + 池里 1 次 `SetValue`」（`poolc.SetValue`）——**int64 标量存 0 次**。
5. **满 K 早退仍是父包语义**（L1697 `int32_t cntA[32]` 栈数组、L1773 建批跳过、L1846 `--remain`、L1878 `break`）：
   `cnq <= qchunk <= 32` ⇒ 32 个 int32 的栈数组就够，不占 UB。

**正确性不变量**（三条，全部由门禁逐字节验证，见 §4）：
① 池内顺序 = 扫描顺序 = first-K 顺序（同批内按块号升序、块内按 lane 升序，装配按块号升序 `GatherMask` 串起来）；
② 每块最多收 `kk ≤ 32` 条 ⇒ 32-lane 池槽不会截断到"让后面的块顶上来"（这就是 L1526 `if (kk > 32) return false;`
   的来源，见 §5）；③ 没点亮的 lane 不进 `jseq`，`Duplicate` 的 `-1` 就是题面空槽契约。

---

## 3. UB 预算（每段起点 64 B 对齐；c3 档实算）

| 区 | 字节 | 说明 |
|---|---|---|
| pmsk / ix / raw / rawH | 1024 / 8192 / 16384 / 8192 | 与 parent 同 |
| c0 / c1 | 8192 + 8192 | 与 parent 同 |
| c0h / c1h | 4096 + 4096 | 与 parent 同（fp16 粗筛平面） |
| d2b / ttb | 16384 + 16384 | `[v2063]` 由 `4·NB` 减半成 `2·NB`（fp16 链只用 half 视图 `d2h/tth`） |
| sel | 8192 | `[v2063]` 由 `2·NB*2` 减半成 `2·NB`（`tbMax ≤ 2` ⇒ 2 槽够用） |
| mk4 / qy0 / qy1 | 576 + 128 + 128 | `[v2063]` mk4 由 1152 减半 |
| **ubEnd** | **108,416** | c3 档（`NB=2048, DD=2, FP16`） |
| seq（`jseq`+`iseq`） | `2·PST·4 = 2,560` | `PST = 32·nblk` |
| jmask | `qchunk·MST ≤ 32·64 = 2,048` | `MST = align32(4·nblk)` |
| pool | `qchunk·PST·4 ≤ 32·1280 = 40,960` | 按剩余 UB 反解 `qchunk` |
| w0 / w1 | 各 `WSLOT4·8 = 16,384` | 与 parent 同 |
| **wEnd** | **186,752** | ≤ `188·1024 = 192,512` ✓（余 `5,760 B`） |

`tailCap`/`pcq`（L1577–1584）按 `n` 反解池宽，`n` 变大时自动收窄：
`n = 20,480 ⇒ nblk=10 ⇒ qchunk=32`（kk=8/16/24/32 都是 32）；`n = 65,536 ⇒ qchunk=10`；
`n = 131,072 ⇒ qchunk=4`；`n ≥ 262,144 ⇒ qchunk<4 ⇒ return false`（落 `RadiusGridScan`）。
**判题 c3 的 `n < 20,480` ⇒ 永远单段、单次装配，池宽顶满 32。**

---

## 4. 本地门禁（只证语义；真机一个数都没有）

1. `python -B build/_prefire_check.py ops/radius/v2063-c3-fast` ⇒ **`0 err / 0 warn` / PASS**，4-file `392,721 B`，CRLF=0。
2. `python -X utf8 -B build/v2063_c3fast/gate_v2063.py` ⇒ **`RESULT: PASS`**
   - 两个包各 26 用例、**40 线程真同步**（`RadiusRunRange<2,true,false,false>`），**A 列 = 工厂标量链、B 列 = 向量臂，逐字节相同**；
   - `ok=40/40`、`nqsum == m`、`unwritten=0/0`、`viol=0` 每例都过；
   - 新增 8 个 **c3 真实形状**用例（`n ∈ {18,432,20,480}`、`m ∈ {800,1,023}`、`k ∈ {8,16,24,32}`、`r ∈ {0.050,0.063,0.126,0.800,1.99,2.00}`，含 `lat` 并列档）
     全部 `A==B:True` 且 `H16 cmp > 0 cores=40/40`（fp16 粗筛真跑）；
   - **与 parent 的 52 个 dump 逐字节比对：不一致 0 个** ⇒ 不止自洽，与基线同输出。
3. **池探针**（`C3DBG=1`，`g_c3dbg[44..46]`）证明新路径真的执行（这是"门禁绿了但分支没跑"的反证）：

| 用例 | parent | 本包 |
|---|---|---|
| `c3-k8-h37-n18432` | `cores=0/40 inserts=0` | **`cores=40/40 inserts=12,000 maxpos=8`** |
| `c3-k16-h58-n18432` | `0/40 0` | `40/40 6,400 maxpos=8` |
| `c3-k24-fill-n20480` | `0/40 0` | `40/40 12,800 maxpos=15` |
| `c3-k32-fill-n20480` | `0/40 0` | `40/40 24,552 maxpos=24` |
| `c3-k32-dense-n18432` | `0/40 0` | `40/40 32,736 maxpos=32` |
| 3 个 `lat` 档 | `0/40 0` | `40/40 8,192 / 16,384 / 32,768` |

`inserts` = Σ 各核池内收条数，与参考实现的命中数一致（A==B 已证）；`maxpos=32` 说明**池槽按 32 封顶真的用到过**。
4. `build/_suite_vec.py v2063-c3-fast`：**A 列编过，B 列因仓库级既有缺陷编不过**（`MrgSortSrcList`/`MrgSort` 未声明，
   它只在 `test_c3_fp16.py` 注入的 `SORT_STUB` 下才存在）。同一缺陷在 **parent 上也一样报**
   （`_tu_v2058…_B.cpp:4634/4635`）⇒ 这个脚本对 fp16 包**没有鉴别力**，不作为本包判据。

---

## 5. 已知的形态收窄与它的代价（写下来，不藏）

- **L1526 `if (kk > 32) { return false; }`**：池槽定长 32 lane，块内第 33 条起会被本块截断、让后面的块顶上来 ⇒
  first-K 顺序会错 ⇒ 必须关门。后果：`kk > 32` 的 **D=2 fp16 非分段** 形状（旧文档以为的"c3 k=64/128"、
  c4 档）此后由 `RadiusGridScan<2,true>` 接（**输出仍逐字节相同**，见 §4 的 52 个 dump）。
  **判题影响：零** —— FACTS §66.1 第 1 条：全 8 格 `k <= 32`；c4 由 cells 臂接管、本来不经过这里。
- **门禁期望值重登记**：parent 的门禁把 9 个 `k >= 64` 的 fp16 用例标成"必须每核 `g_h16_cmp > 0`"，
  本包在那些用例上改走 `RadiusGridScan`（不调 half `CompareScalar`）⇒ `build/v2063_c3fast/gate_v2063.py`
  只对**本包**把这 9 个期望改成 0（parent 那一列仍按原样跑、并仍 `26/26 PASS`，保持对照的严格性）。
  fp16 粗筛机制的真覆盖改由 §4 的 8 个 `k ∈ {8,16,24,32}` 用例承担。
- **`tbMax` 由 `min(4, 4096/al)` 收紧成 `min(2, tbc)`**：这是 `sel` 槽只留 2 份（UB 省 8 KB）的**直接后果**，
  不是独立变量。c3 的 `al = 2048` ⇒ `4096/al = 2`，**收紧前后完全一样**；只有 `n < 2048` 的小形状会比父包少挤几条查询进批。
- **`FPGATE_LAND` 的 `Cast` shim 补丁整块前移**（原在 L1944，现 L1464）：段末装配要在 `RadiusTile4Scan` **内部**
  调 `Cast(int64←int32)`，而该重载只由这段本地 shim 提供。**只影响本地门禁编译**（`#if defined(FPGATE_LAND)`），
  真机不编这段 ⇒ 零风险、零体积代价（真机用的是真 API 的重载）。

---

## 6. 预期增益（全部 `[UNVERIFIED]`）与预登记判据

**预测**：c3 `71.6~75.1 µs` ⇒ **`44~50 µs`**（`−25~−28 µs`）。

依据：`build/c3_hunt/REPORT.md` 的逐命中桶 `27.7 µs`（m=800）/ `42.0 µs`（m=1210）被整段删掉，
换成每查询"2 次 `GatherMask` + 4 次 `Duplicate` + 2 次 `Cast` + 1 次标量读 `rsvdCnt`"（c3 `nq/core ≈ 13~26`）。
保留项：每（查询,块）1 次位掩码标量写（`nblk = 10`）+ 池内 1 次 `SetValue/命中`。

**预登记判据（发炮后按此判定，不许事后改）**：
- **成立**：判题 `c3 < 48 µs`（= 相对 `tbest 32.367` 达到 `1.5×` 以上，均分 `≥ 50`）。
- **部分成立**：`48 ≤ c3 < 60 µs` ⇒ 桶确实被削掉一半以上，但装配固定开销吃掉一部分；下一步是"池按 64 lane 装两查询"。
- **反证**：`c3 ≥ 68 µs`（与父包同档）⇒ 说明瓶颈不是"逐命中标量存"而是**每查询的 V→S 往返**
  （那就要走 `q-vs` 立项，把查询铺进向量宽度，而不是继续磨这里）。
- **旁证条件**：其余 7 格必须不动（本包的改动全部在 `RadiusTile4Scan` 内，且 `RadiusTile4Scan<2,true>`
  在 fp16 非分段形状里只服务 c3）。若 c1/c2/c4…c8 任何一格出现 > 2% 的位移，先怀疑 UB 布局整体移位（AGENTS §5 第 5 条），
  本包按"加代码惩罚未碰形状"处理。

## 7. 发炮信息

- **sid**：未发。
- 若发：只上传 4 个文件（`op_host/radius.cpp`、`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、
  `op_kernel/tiling_key_radius.h`），`workspace=0` 已核（host 侧与 parent 逐字节相同）。
