# v2045-csr-v4 —— 删掉 c6 负优化臂 + 排池放开到 2048（c5 首次进池）+ 阶段 5 `o1` 写回整批化

**血统**：`ops/radius/v2043-combo-t3`（sid `6b0c696c85ad43bbe0eb8c35`，8/8 Pass）整目录复制，
只改 `op_kernel/radius.cpp` 一个文件；`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` **md5 与血统逐个相同**。

**sid：未发。** 本包只写自己的门禁读数，不借别人的 sid。

## 0. 四个文件（本包自检读数）

| 文件 | 字节 | md5 | CRLF |
|---|---|---|---|
| `op_kernel/radius.cpp` | 341825 | `4D74132E01DDE19E9698D1A16718E88D` | 0 |
| `op_host/radius.cpp` | 18571 | `7183FFB1ED4A26997B8CD76867FE3ABB` | 0 |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` | 0 |
| `op_kernel/tiling_key_radius.h` | 3430 | `AFADA4AE46BF3485043760DD0BD40BDE` | 0 |
| **合计** | **365388**（< 388000） | | |

血统 kernel = 360902 B ⇒ 净 **−19077 B**（删 c6 臂 543 行 ≫ 新增的注释与 2048 段布局）。
`workspace` 仍为 **0**（host 侧一个字节没动）。

## 1. 唯一变量（三件，逐条论证为什么必须打在一个包里）

### 变量① 删除 c6 的 `RadiusC6UbXBand` 臂 + 其调用点（唯一真负优化的清退）

- 删除区间（血统 `op_kernel/radius.cpp` 行号）：**L3176–L3718** —— v2036 注释头 + `RadiusXbRoundTo` /
  `RadiusXbIdx` / `RadiusXbBid` 三个 helper + 臂本体；以及调用点 **L4300–L4303** 那一行
  `if (RadiusC6UbXBand<DD, FP16>(...)) { return; }`（保留它前面的 `if constexpr (!SMALL_US && !USE_CSR) {`
  与后面的 `RadiusUbDirect` 调用）。
- 依据：`v2036-c6-ubxband` 真机把 **c6 从 237 µs 拉到 1604 µs（6.7× 慢）**，这是判过的负优化；且它排在
  `RadiusUbDirect` **之前** ⇒ 只要门全成立就必然劫持 c6。
- 副作用为零的依据：删完后 `rg 'RadiusC6UbXBand|RadiusXb'` 在本包 **0 命中**（生成器里带断言）；
  c6 的进臂条件与 v2041/v2043 之前**逐字相同**。顺带腾出 19.1 KB 体积与内联预算。

### 变量② 升级 1：`RadiusCsrUB` 模板化，DD==3 把排池放开到 2048

`struct RadiusCsrUB` → `template <int DD> struct RadiusCsrUB`，偏移量全部由 `ccap/pcap` 推出：

| 常量 | DD==2（c4，fp32） | DD==3（c5，fp16） | 理由 |
|---|---|---|---|
| `ccap` | 1280（不变） | **1024** | 3D 的 `C = 1000` |
| `pcap` | 4096（不变） | **2048** | 3D 的候选池 lane 预算（= `nmax`，见下） |
| `nmax` | 1024（不变） | **2048** | c5 的 `al64`（实测 1088~1472）必须装得下 |
| `mskB` | **512**（= 血统的 `pcap/8`，等价） | **512** | `w = nb*as <= pcap <= 4096` lane ⇒ 512 B |
| `sramp`/`off8` | 旧选址 `cMy`/`qMy`（5120 / 20480） | 专用 `oSR`/`oOF` | 2048 槽 × 4 B |
| `spA`/`spB` | 旧选址 180736 / 30720 | 专用 `oSA`/`oSB` | 2048 对 × 8 B |

**DD==2 逐字节不变**由六条 `static_assert` 钉死：`oPX==46080`、`oHT==144896`、`oHV==169472`、
`oR3==172544`、`ubEnd==188928`、`spBOff+2048*4<=40960`。
**DD==3 峰值 171520 B ≤ 188 KiB**（`static_assert(ubEnd<=188*1024)`）＋ `oSB/oSA/oOF/oSR` 四段两两零重叠断言。
> ⚠️ 设计期先写的是 `pcap=3072`，真机编译被自己的 `static_assert` 拦下（`200192 > 192512`）——
> 我手算时漏了一块 16 KiB 的平面。改成 2048 后 171520 B，余量 21 KB。**这条 `static_assert` 救了一发。**

三处**必须一起动的收边**（不同时改就是真机 WA）：

1. **`msk` 固定 512 B**（不跟 `pcap` 走）。DD==3 若沿用 `pcap/8 = 256 B`，而 `CompareScalar` 的
   `w = nb*as` 可到 2048 lane（256 B）—— 刚好贴死；固定 512 B 留一倍余量，代价 256 B。
2. **`hblk`（阶段 3 一次读 8 行，`8*C*4 = 32768` B）的别名区间从 `ppx+ppy`（DD==3 只剩 16384 B）
   放宽到 `ppx..ppj`**；四个平面全是阶段 5/6 才用、与阶段 3 不相交，故零 UB 增长。
3. **DD==3 的 `k` 门收到 ≤1024**。`row64` = `hits` 的 int64 视图，只有 `pcap/2 = 1024` 个 int64 槽，
   `kk8 = 2048` 会越界写进 `qcb`。c5 是 `k = 64`，不受影响（本地已用 `k2048-d3-degrade` 用例证过无损退回）。

配套改动（同一变量的必然推论，不是第二件事）：

- `RadiusSort256/RadiusSortGP/RadiusSortPoolG/RadiusSortCalib` 全部 `template <int DD>`；`RadiusSortTabs` 收长度参数。
- **`u` 变成依赖类型 ⇒ 全文 72 处 `LocalTensor::ReinterpretCast<T>` 必须写 `.template`**，否则被当成比较运算符
  （本地第一次编译就撞上：`expected primary-expression before '>'`）。对非依赖对象写 `.template` 也是合法 C++，
  所以整文件统一加，不留一处漏网。
- `RadiusSortGP`：`rl[32]/nl2[32] → rl[64]/nl2[64]`；`Sort32` 的 repeat 上限按保守 32 拆发
  （`nb <= 32` 走原路 ⇒ DD==2 与血统同一条指令序列）。
- `RadiusSortCalib<DD>`：腿表 `{96, 1024}` → DD==3 追加 **`nn = 1728`**（`nb = 54 = 13*4 + 2` = 不等长 2 路收尾，
  正是 c5 大格的真实结构）；1728 腿按 32 步长抽检 + 末 32 lane 全查；失败降级 `2048→1024→256→0`。
- `RadiusSortPoolG`：四个平面的重排从血统的"4 块 n-lane 并行缓冲"改成**单缓冲 `u.tmp` 顺序复用**。
  必须改的原因：`qAcc` 只有 `ccap`、`raw` 只有 `3*pblk = 1536` lane，`n > 1024` 会越界写。
  代价：每格多 3 道 `PIPE_V`（≈1.04 cycle/道）。
- `spOK` 门 `al64 <= 1024` → `al64 <= RadiusCsrUB<DD>::nmax`；`TbB` 的 lane 预算 `4096/as` → `pcap/as`。

### 变量③ 升级 2：阶段 5 `o1` 写回整批化

血统是逐查询 `Duplicate` + `Cast` + `DataCopyPad` + **当场 `MTE3_V` 等待** ⇒ c4 每核 640 条查询 = 640 次串行往返。
现在（正常分支与"邻域全空"分支都改）：

1. 批首 **一次** `Duplicate(u.row32, -1, nb*kk8)`；
2. 批内各查询只写自己那一段 `u.row32[tq*kk8]`（`tq*kk8*4 B` 是 32 B 整数倍 ⇒ 落点对齐）；
3. 批尾 **一次** `Cast(u.row64(), u.row32, nb*kk8)` + **一次** `V_MTE3` + `nb` 条 `DataCopyPad` + **一次** `MTE3_V`。

每批显式等待从 `2*nb` 降到 2。容量闸 `rowB = min(nb, pcap/2/kk8)`（`row64` 只有 `pcap/2` 个 int64 槽，
`row32` 只有 2048 lane）：DD==2 仍是 2048 ⇒ c4 的批省度不变。
**`nb` 同时被 `rowB` 钳住**，所以 `q += nb` 一定推进，余数由下一批重新驱动。`pCN` 的标量 GM 存留在批内。
**过满分支（`real > 0 && al64 > pcap`）保持原样不动**，最小化风险。

**为什么不拆包**：①②③ 都动同一份 `RadiusCsrUB` 布局与同一段阶段 5 代码。拆开发 ⇒ 中间态要么 UB 越界、
要么 `al64 > pcap`、要么重复付一次"布局改动"的真机税（AGENTS §5 第 5 条）。

## 2. 预期增益与反证条件（**[UNVERIFIED] 未上真机**）

| 格 | 预期 | 依据 | 反证条件 |
|---|---|---|---|
| c6 | 1604 → ~237 µs（**唯一有真机前科的数**） | v2036 就是这 6.7× 的来源 | c6 > 400 µs ⇒ 臂删除没生效 |
| c4 | 449.4 → **< 250 µs**（目标） | 逐查询写回占 ~54% | c4 ≥ 400 µs ⇒ 整批化没兑现 |
| c5 | 201.6 → **< 140 µs**（目标） | `al64` 首次 ≤ `nmax`，进池取代 ~750 cyc/查询的标量插入排序 | c5 ≥ 180 µs ⇒ 池没开门（看 `spNmax`/`spOK`） |

**本地门禁只证语义，不证性能。** 上面三个数是设计目标，不是读数。

## 3. 预登记判据

- **语义**（缺一条不发）：`_prefire_check.py` 0 err、`host_syntax_check.py` PASS、
  `build/v2045_csrv4/test_csrv4.py` 全绿、`suite_us4_sort.py`（69）与 `suite_seg_sort.py`（13）全绿。
- **必须真跑到的分支**（AGENTS §4 ⑳：`bn=1` 门禁对核数敏感分支零覆盖）：`bn = 40`；c5 形状
  `D=3, fp16, n=61440, m=4096` ⇒ **40/40 核 `ok=1`、`Σnq == m`、`unwritten == 0`、`spOK` 真触发**；
  c4 形状 `D=2, fp32, kk ∈ {512, 2048}` 的整批写回；`al64 > 2048` 与 `kk8 = 2048`（DD==3）必须**无损退回**。

## 4. 不是已封方向

- 不是"加代码这个族的税"（§0.5 第 5 条）：删的是**已判负的臂**，两个升级都是**删串行操作**
  （每批 2 次等待取代 2nb 次；池排序取代逐查询标量插入排序）。
- 不是写端"burst sink"复读（§0.5 第 4 条）：那说的是"命中攒进 UB 再按行分段落盘"的**结构**，
  本包改的是**同一结构内的 V→MTE3 交接次数**，且不新增 GM scratch、不新增 workspace。
- 不是"排池顺带优化"（v1542-c6csr 那一类）：`1728 = 54 对 × 32` 的**不等长 2 路收尾**有 lane 级核对，
  写不出"`r/L↔h↔C↔重复率↔排序↔UB` 自洽方程"的部分一律 fail-closed 降级。

## 5. 门禁读数（本机，全部真跑完）

| 门 | 命令 | 结果 |
|---|---|---|
| 发炮前静态体检 | `python -B build/_prefire_check.py ops\radius\v2045-csr-v4 --parent=ops/radius/v2043-combo-t3` | **PASS**（0 err / 0 warn，差分 336 行） |
| host 语法 | `python -B build/hostwin/host_syntax_check.py v2045-csr-v4` | **PASS**（`[A 默认态] PASS`；桩不等于真头文件） |
| 40 核真同步 A/B | `python -B build/v2045_csrv4/test_csrv4.py` | **PASS  36/36 用例**（A==B 逐字节、`ok=40/40`、`Σnq==m`、`unw=0/0`、`viol=0`） |
| µs 三列对拍 | `python -B build/v2035_us4_body/suite_us4_sort.py v2045-csr-v4` | **PASS  69/69** |
| 段排序 | `python -B build/v2035_us4_body/suite_seg_sort.py v2045-csr-v4` | **PASS  13/13** |

### 5.1 `test_csrv4.py` 的关键读数（40 核，`bn=40`）

- **c5 形状 `c5real-d3-f16-n61k`**（`n=61440, m=4096, d=3, k=64, r=0.10, fp16`）：
  `A==B True`、`ok=40/40`、`nqsum=4096/4096`、`unw=0/0`、`sort32=1941`、`mrgsort=15883`、`viol=0`；
  `PROBE spok=918 / nosok=65`，`used(spOK)` 分布到 **1472**。
  ⇒ **`spNmax` 必为 2048**：`spNmax` 的取值域只有 `{0, 256, 1024, 2048}`，而 `al64 = 1472 > 1024` 的核
  **拿到了 `spOK = true`**（`spOK = spCal && al64 <= spNmax`）⇒ `spNmax ≥ 1472` ⇒ 只能取 2048。
  **这是升级 1 在本地能拿到的最强证据：血统在 `al64 = 1472` 上 100% 判 `spOK=false`（门写死 1024），
  本包 918/983 核判 `true`。**
- 同形状的 `ign` / `fp32` / `r=0.30` 变体：`ok=40/40`、`A==B True`，`sort32` 各 1924 / 1918 / 113。
- **`k1024-d3-f16`**：`tb=1:4096` ⇒ 每批 1 条查询，**正是 `rowB = pcap/2/kk8 = 1024/1024 = 1` 的钳位**，`A==B True`。
- **`k512-d3-f16`**：`tb=2:2040 / 1:16` ⇒ 尾批 `nb=1` 与常规批 `nb=2` 都真跑过，`A==B True`。
- **`k2048-d3-degrade`**：`ok=0/40`（=`hit=0` 的预期）、`spok=0/nosok=0`、`nqsum=4096/4096`、`unw=0/0`、`A==B True`
  ⇒ 新加的 `DD==3 && k>1024` 门**无损退回**，输出仍逐字节正确。
- **`overfull-al2k-d3`**（`n=102400, r=0.60`，`al64 > 2048`）：`spok=0`、`ok=40/40`、`A==B True`
  ⇒ 超池走标量兜底，逐字节正确。
- 排池执行证据：**29/36 个用例**里有格真进排池路（`Sort32` 次数最多 = `c5real-d3-f16-n61k=1941`）。

### 5.2 本地门禁的盲点（照实写）

- 全部 5 道门都是 CPU 桩/仿真：**只证语义，不证性能，也不证真机 UB 对齐**。`msk`/`hblk` 那两条收边是
  按 UB 布局与 `CompareScalar` 的 lane 语义推的，本地没有对齐规则能替真机背书。
- `tiling_key_radius.h` 一个字节没动（md5 与血统相同），所以 §4(d) 那条"本地对 tiling_key 零校验"不适用。
