# v2095-combo-qbt-us4 —— 干净零探针的**双轨合并包**（T2 CSR-QBT ＋ T4 µs4 L1/L2c/q-vs，**不带 L2a**）

- **sid：未发**（本包从未提交判题；不借用任何其它包的 sid）
- 父包（血统）：`ops/radius/v2072-t11-combo` —— **8/8 Pass 的干净基线**
- 合并的两个「已证明/已验证」优化：
  - **T2** = `ops/radius/v2091-f1-qbt-csr`：CSR Stage-5 QBT（`TbB` 4→16 ＋ 部分尾批 ＋ 批 `GatherMask`）。
    **T18 判题已验证**：sid `6b0d1bbd85ad43bbe0c0fd58`，**8/8 Pass**，c3 `65.501 µs`（−4.7%）、
    c5 `196.034 µs`（−1.7%）、c6 `216.157 µs`。
  - **T4** = `ops/radius/v2094-us4-qvs-l1-fix`：**去掉 L2a**，只保留 host **L1** ＋ kernel **L2c** ＋ **q-vs**。
    （v2093 的 c4 WA 是 **L2b** 引起的；v2094 已把 L2b 整块撤回。）
- 目录：`ops/radius/v2095-combo-qbt-us4/`（4 个文件，**279 936 B**；上限 399 360 B，余量 **119 424 B**）
- **`v2072` / `v2091` / `v2094` 都是冻结包，本包一个字节都没碰；`build/v2094_gate/`、`build/v2091_gate/`、`build/v2072_gate/` 只读。**

---

## 1. 四文件 md5（`CRLF = 0`，逐个二进制数过）

| 文件 | 字节 | md5 | 相对父包 |
|---|---|---|---|
| `op_host/radius.cpp` | 19 908 | `81cc6ccdfad5115698e03be0819b228c` | **＋17 B / insert-only：只有 L1 11 行** |
| `op_kernel/radius.cpp` | 255 036 | `f73cffcdcc8c16472224a4a887dee331` | ＋3 615 B / 三段 hunk（L2c＋q-vs＋T2 QBT） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | **＝父包逐字节** |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | **＝父包逐字节** |

参考 md5（父/两轨）：

| 文件 | v2072 父 | T2 `v2091` | T4 `v2094` | **本包 v2095** |
|---|---|---|---|---|
| `op_host/radius.cpp` | `44e286f7…30d6` | ＝父 | `f7c45648…a930` | **`81cc6ccd…228c`** |
| `op_kernel/radius.cpp` | `13375616…5a5d` | `e376690a…7a46` | `29737185…75e8` | **`f73cffcd…e331`** |

- **4 文件合计 279 936 B < 399 360 B**；`CRLF = 0`；`workspace = 0`（host `GetWorkspaceSizes(1)[0] = 0` 未动）。
- **零探针提交面**：kernel 里只有两处 `#ifdef`（`RADIUS_PROBE` 与 `V2093_QVPROBE`），**提交构建两者都不定义 ⇒ 0 字节**
  （`_prefire_check` 的差分行数与 `g++ -O2 -S` 的三方机器码比对都证明它们不进 TU；见 §5.4）。

---

## 2. 唯一变量（具体到文件与行）

### 2.1 host `op_host/radius.cpp` —— 只加 **L1**（11 行，L206–L217；**insert-only，无删除/替换**）

```
L206  // ===== [v2093 · L1] µs 四格的 cap：常数 20 → min(20, ceil(m/2)) =====
...
L212      int32_t cap = wide_axis ? block_dim : 20;      ← 父包原行
L213      if (!wide_axis) {
L214          const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;
L215          cap = (halfm < 20) ? (int32_t)halfm : 20;
L216          if (cap < 1) { cap = 1; }
L217      }
```

**⛔ 明确不含 L2a（`tiling->spin = 0u;`）** —— `L134–L142`（`uint32_t spin = 0u;` … `spin = mw;`）
与 `v2072-t11-combo` **逐字节相同**（builder 用 `assert h72[136:142] in out` 卡的，
`gate_v2095_us4.src_audit()` 另用 `insert-only` 判据复核）。
⇒ `wide_axis == true` 的 **c3/c4/c5/c6 host 侧零改动**：连一条指令都没变。

### 2.2 kernel `op_kernel/radius.cpp` —— 三组 hunk

| 组 | 行 | 内容 | 来源 |
|---|---|---|---|
| **T2 · CSR QBT** | L4209 / L4217–L4227 / L4261–L4268…L4371 | `TbB` 4→16；`nb = qm-q` 部分尾批（＋`RADIUS_PROBE` 的 12/13 号探针）；批内 `nb` 次 `GatherMask` 一次发完 → **一道** `PipeBarrier<PIPE_ALL>` 收全部 V→S → 逐 tq `Cast`；`Duplicate(u.dd,-1.0f,w)` 预填，删掉父包批尾 `nk2/nkA` 标量补 −1（原第二道 V→S） | `v2091` |
| **T4 · L2c** | L2428–L2436 ＋ L2460 | `DD==2` 的两条 `Duplicate(pmsk, 0x5555…/0xAAAA…)` 提前到点 DMA 等待之前的那道 `PIPE_ALL`；`Cast` 之后原来那道 `PIPE_ALL` 删掉（2 道 → 1 道） | `v2094` |
| **T4 · q-vs** | L2570–L2602 | `RadiusSmallDirect` 压实段三段发射（预填 `Duplicate` / `GatherMask` / `Adds` 各一段）⇒ `3*rem` 道 `PIPE_V` → **3** 道 | `v2094` |
| （`#ifdef V2093_QVPROBE`） | L2269–L2277, L2598–L2602 | q-vs 插桩计数器，提交构建 0 字节 | `v2094` |

- **⛔ 明确不含 L2b**：kernel 入口 tiling 读取块与「fallback 建表 900 字符区间」与父包**逐字节相同**（builder `assert`）。
- `RadiusCsrUB` / `RadiusCellUB` 的 UB 布局**一个字节没改**（12 条 `static_assert` 在门禁 [0/3] 复核通过）。
- T2 的 UB 安全证明逐条沿用 T18 版本（`nhv[16]` 栈数组、`nb*as = w ≤ pcap`、`as % 256 == 0` ⇒ 掩码字偏移 32 B 对齐、
  `row32` cap `pcap/2 = 2048` int32），本包没有新增 UB 申请。

### 2.3 为什么这算「干净合并」而不是新机制

- 两个优化都是**已判题/已验证**的既有改动，本包**一个字符都没改写**：kernel 侧的 CSR hunk 与 `v2091` 逐字节相同，
  L2c/q-vs 与 `v2094` 逐字节相同（builder 的**反向合并**断言：把 CSR hunk 还原回去 ≡ `v2094` 逐字节）。
- 因此「一个变体只改一件事」在这里的读法是：**唯一变量 = 把两条已证改动同时装进父包，且刻意拿掉 L2a**。
  拆成两发会白烧额度（两条都已各自拿到读数），且要回答的是一个**组合问题**：T4 的 c2/c8 收益与 T2 的 c4/c5 收益能否叠加。

---

## 3. 预登记判据（发炮后逐条对账；**未发 ⇒ 以下全部 `[UNVERIFIED]`**）

基线一律 = **同夜重交的 `v2072-t11-combo`**，逐格比 µs，不与旧台账比。

**机制预期**
- c4/c5（CSR 臂，命中率 10~20%）：Stage-5 的 V→S 次数降到 `ceil(qn/nb)`，`nb` 上限 4→16 ⇒ 继承 T18 的
  c3 −4.7% / c5 −1.7%。
- c1/c2/c7/c8（`wide_axis == false`，走 `RadiusSmallDirect` 快路）：host `cap = min(20, ceil(m/2))` ⇒ 少开块、
  `ceil(m/B)` 不变时是纯赚；kernel L2c/q-vs 各减 1 道/`3(rem-1)` 道 `PIPE_V`。
- c3/c6（`wide_axis == true`）：host 零改动；kernel 侧 c3/c6 的机器码 = T2 的机器码（§5.4）⇒ 只继承 T2 的 c3 收益。

**正向（全中才算兑现）**
1. **必须 8/8 Pass**，且 `precision_ratio == 1`；
2. `c4` 或 `c5` 的 µs 比同夜 `v2072` 下降 ≥ 0.5%（T2 的机制）；
3. `c2` 或 `c8` 的 µs 比同夜 `v2072` 下降 ≥ 0.3 µs（T4 的 L1 机制；v2093 T19 曾读到 c1 −0.270 / c2 −0.323 µs）；
4. `c3`/`c6` 退化 ≤ 0.2%。

**反证（出现即判负）**
1. `c1`/`c7` 任一格变慢 ≥ 0.2% ⇒ L2c/q-vs 的税加到了不该加的地方（v2094 未判题，这是它的第一发）；
2. `c4`/`c5` 无变化而 `c6` 变慢 ⇒ CSR V→S 本来就不是瓶颈；
3. `c2`/`c8` 变慢 ⇒ L1 的 `ceil(m/B)` 代价面（`m ≤ 20`）在判题机上比预期大；
4. 任何 **WA/RE** ⇒ 组合引入了单轨没有的交互（优先怀疑 T2 的 `Duplicate(u.dd,…,w)` 与 L2c 的 `pmsk` 抢 UB 槽——
   但两者在不同实例里，`SMALL_US`/`USE_CSR` 互斥，§5.4 的机器码证据已排除 `SMALL_US==0` 侧）。

**已知风险**：c4 的 `nb=16` 长 op（≤ 4096 lane）若在真机上有额外代价，`nb=16` 可能不如 `nb=8`；
届时把 L4209 的上限改成 8 只动一行。

---

## 4. 门禁总表（全部在 `build/v2095_gate/`，本包之外只读引用既有门禁）

| # | 门 | 结果 |
|---|---|---|
| 1 | 4 文件合规（< 399 360 B / CRLF=0 / workspace=0） | **PASS**：279 936 B、CRLF 0/0/0/0、host `workspace[0]=0` 未动 |
| 2 | `build/_prefire_check.py … --parent=…v2072-t11-combo` | **PASS：0 err / 0 warn**（§5.1b） |
| 3 | us4 专项门（89 条 × bn，复用 `v2094_gate/gate_v2094_us4.py`） | **PASS：不合格 0 条**（§5.2） |
| 4 | CSR 34 例 × 40 线程门（复用 `v2091_gate/gate_v2091_csr.py`） | **PASS：34/34**（§5.3） |
| 5 | 机器码同一性（三方，`asm_v2095.py`） | **PASS**（§5.4） |

---

## 5. 门禁日志

### 5.1 prefire（`--parent=ops/radius/v2072-t11-combo`）—— NOTES 落盘前的中途读数

```
差分：新增/改动 79 行（父包 v2072-t11-combo）
[ERR ] v2095-combo-qbt-us4  (1 err / 0 warn)
        E C1 缺 NOTES.md（纪律硬要求）
RESULT: BLOCK（有 ERROR，不许发炮）
```

⇒ 当时**唯一**的 ERROR 就是缺本文件；补齐后即 0 err（§5.1b）。

### 5.1b 最终 prefire 读数（补上本 `NOTES.md` 之后）

```
$ python -X utf8 -B build/_prefire_check.py ops/radius/v2095-combo-qbt-us4 --parent=ops/radius/v2072-t11-combo
差分：新增/改动 79 行（父包 v2072-t11-combo）
[OK  ] v2095-combo-qbt-us4  (0 err / 0 warn)
RESULT: PASS（可发）
```

### 5.2 us4 专项门（89 条）—— `build/v2095_gate/_log_gate_v2095.txt`

⚠️ 日志抬头那两行（`[v2094-us4-qvs-l1-fix] …` / `child = v2094`）是**被复用的 v2094 模块的固定 banner**，
实际被测 `child = v2095-combo-qbt-us4`（wrapper 打印的 `PKG` 见 `_stdout_us4.log` 首行）。

```
case                   expect   B==Bpar  A==Apar  B==G     hit   fb    skip  nq/m   qvb/qvm/qvq note
----------------------------------------------------------------------------------------------------
c1-f32-d3-n128 -k8 @bn20 engage   OK       OK       OK       20    0     0      75/75   20/20/75    ✓ 直扫臂 ≡ 判题 golden ≡ 父包
…（共 89 条 = 用例 × bn，全表见日志 L9–L99，逐条 `B==Bpar / A==Apar / B==G / fb=0 / hit=eff` 全 OK）

【bn 不变性】10 条用例换 bn∈{14,20} ⇒ A 列逐 token 相同 ✓（L1 的 cap 只改「开几个核」，不改输出）
【L1 host 公式复核】m=0/21/24/28：Δbn = 19/9/8/6（纯赚）；m=1/39/40/41/75/87/512：Δbn = 0；
                    m=2/3/19/20：Δbn = 1（`ceil(m/B)` 机身 +1 档，已知代价面）
【T19 回归】`RadiusRunRange<DD,FP16,false,true>` 7 条（含 f16 / m=2k / k=8 / ign-same）：A==Apar ∧ A==G 全 OK；
            `SMALL_US==0` 段不合格 = 0
【源码作用域审计】见 §2 的判据，全部 ✓
汇总：89 条（用例 × bn）；不合格 0 条；q-vs 插桩合计 qvb=1555 qvm=1324 qvq=4275 qvs=8160
RESULT: PASS   （B≡Bpar、A≡Apar、engage 用例 B≡G ∧ fb=0 ∧ hit=eff、decline 用例 fail-closed、q-vs 真跑）
```

（`qvb/qvm/qvq/qvs = 1555/1324/4275/8160` 与 `v2094` 自己的门读数**逐位相同** ⇒ T2 的 CSR QBT 与 q-vs 在
`SMALL_US==1` 的实例里互不干扰，组合没有改变任何 µs 路径的执行次数。）

### 5.3 CSR 34 例 × 40 线程 —— `build/v2095_gate/_log_gate_v2095_csr.txt`

```
================ [0/3] RadiusCsrPrefixVec 单元测试 ================
PREFIX UNIT: 160 组（C/DD/分布/UB 预填）bad=0   -> PASS
================ [1/3] prefire check (v2095-combo-qbt-us4, parent = v2072-t11-combo) ================
RESULT: PASS（可发）
================ [2/3] 40-thread A/B matrix (v2095-combo-qbt-us4) ================

  halo-c4-real    n=20480  m=22272 d=2 k=64 r=0.13 f16=0  A==B: True  ok=40/40 nqsum=22272/22272 unw=0/0 viol=0  PASS
  c5-d3-f32-n61k  n=61440  m=5120  d=3 k=64 r=0.10 f16=0  A==B: True  ok=40/40 nqsum=5120/5120   unw=0/0 viol=0  PASS
  …（34 条全表见日志 L11–L81，逐条 `A==B: True` ∧ `ok` 计数达标 ∧ `nqsum==m` ∧ `unw=0` ∧ `viol=0`）
  排池分支执行证据：26/34 个用例里有格子真进排池路；Sort32 次数 = c5-d3-f32-n61k=4367 …
  向量前缀和证据：id10 调用次数（每核 2 次）= 全 27 例 80（= 40 核 × 2）；fail-closed 4 例 0
  均衡分区证据：AFTER max_q == ceil(m/40) 全 27 例成立
  QBT 执行证据：[v2091] nb>=8 批次命中 10 例；逐例 (nbmax, nb8) =
      halo-c4-real=(8,499) halo-c4-r012-d2=(16,167) halo-c4-r005-d2=(15,244) halo-c4-gp1360=(16,555)
      kW-k31-n4k-m8k=(16,517) kW-k25-n4k-m16k=(16,898) kW-k25-same=(16,1043) kW-ign-k25=(16,1035)
      kW-k17-n4k-m32k=(16,2048) kW-k31-n8k-m12k=(16,1269)
RESULT: PASS   (34 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)
GATE PASSED ON v2095-combo-qbt-us4!
```

**QBT 是「真跑」的**：`nbmax` 到 16（7 例）、到 15（1 例）、到 8（1 例），`nb>=8` 的批次累计 8 千余次
⇒ T2 的 `TbB 4→16` 与部分尾批在 40 线程拓扑下**确实有执行**，不是纸面改动。

### 5.4 机器码同一性（三方）—— `build/v2095_gate/_asm_v2095.log`

```
  c4c5  child   汇编  75015 行  md5=0643fc2df4c928e9
  c4c5  t2      汇编  75015 行  md5=0643fc2df4c928e9
  c4c5  parent  汇编  74975 行  md5=607f808ed7fdb472
    child vs t2     逐字相同 （应相同）  ✓ — c4/c5 = T2 的机器码
    child vs parent 不同   （应不同）  ✓ — 仪器灵敏度（CSR hunk 必改）
  c3c6  child   汇编  62750 行  md5=04d78d3b1b9a19be
  c3c6  t2      汇编  62750 行  md5=04d78d3b1b9a19be
  c3c6  parent  汇编  62733 行  md5=f88dd9042074179d
    child vs t2     逐字相同 （应相同）  ✓ — c3/c6 = T2 的机器码（T4 在 SMALL_US=0 下不出现）
    child vs parent 不同   （应不同）  ✓ — 仪器灵敏度
  us    child   汇编  52808 行  md5=b91ef91a878dde14
  us    t2      汇编  52585 行  md5=4a10aa3a666a61c4
  us    parent  汇编  52574 行  md5=43aaf11b29caed10
    child vs t2     不同   （应不同）  ✓ — 阳性对照：µs 实例确被 T4 改动看见
    child vs parent 不同   （应不同）  ✓ — 仪器灵敏度
RESULT: PASS —— c4/c5 与 c3/c6 的实例 = T2 的机器码；µs 实例确被 T4 看见；仪器有灵敏度
```

**读法（这是本包最重要的结构性结论）**：
`SMALL_US==0` 的两个实例（c4/c5 与 c3/c6）的 `-O2 -S` 输出**与 T2 包 v2091 逐行相同**（md5 相同、75 015 / 62 750 行）。
⇒ 本包相对 T2 **没有给 c4/c5/c3/c6 增加任何一条可达指令**；L2c/q-vs 全在被 `if constexpr (SMALL_US)` 调用、
`SMALL_US==0` 时不实例化的 `RadiusSmallDirect` 里，`V2093_QVPROBE` 块被 `#ifdef` 关掉。
同一条证据也说明 host L1 **没有**泄漏到 ms 四格（host 侧本来就只有 `wide_axis==false` 才走 L1）。

---

## 6. 复跑命令（全部幂等）

```bat
python -X utf8 -B build\v2095_gate\make_pkg2095.py     :: 重建本包（含双向 assert / 反向合并证明）
python -X utf8 -B build\_prefire_check.py ops/radius/v2095-combo-qbt-us4 --parent=ops/radius/v2072-t11-combo
python -X utf8 -B build\v2095_gate\gate_v2095_us4.py   :: 89 条语义门 + L1 算术复核 + CSR 实例段 + 源码审计 + 机器码
python -X utf8 -B build\v2095_gate\gate_v2095_csr.py   :: 34 例 × 40 线程（真同步 A/B 逐字节）
python -X utf8 -B build\v2095_gate\asm_v2095.py        :: 单独跑三方机器码比对
```

⚠️ **`build/_suite_vec.py` 对本包与冻结父包都只跑到 A 列**（实测 2026-11-30，日志 `build/v2095_gate/_suite_*.txt`）：
A 列 `v2072` / `v2095` / `v2091` / `v2094` **四个包全部 `编译 OK`**；B 列在 `v2072` 上就已编不过，报的是同一批
shim 缺口 —— `Sort32` / `MrgSort` / `MrgSortSrcList` 未声明 ＋ `Cast(LocalTensor<int32_t>, const LocalTensor<float>&)` 重载缺
（`build/research/2dtile/shim2dt.h`）。⇒ 该套件对这四个包**同样无信号**，属既有缺口，**不是本包引入的回归**。
语义证据用 §5.2 的 89 条 × bn 专项门（它自带 `A==Apar` 与 `B==G` 两路判据）。

---

## 7. 边界声明

- 没有 `git`；没有改任何冻结包或 `build/` 既有脚本；没有提交 `cannjudge`。**本包 sid：未发。**
- `build/v2095_gate/` 是新建目录：生成器 `make_pkg2095.py`、两个薄 wrapper（`gate_v2095_us4.py` /
  `gate_v2095_csr.py`）、机器码脚本 `asm_v2095.py`，以及全部产物（`_out2095/`、`_out/`、`_tu*`、`_asm_*`、日志）。
