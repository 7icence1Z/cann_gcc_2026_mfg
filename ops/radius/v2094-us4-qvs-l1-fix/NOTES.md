# v2094-us4-qvs-l1-fix —— T19 c4 WA 的回归修复包（L2b 整块撤回）

- **sid：未发**（本包从未提交判题；不借用任何其它包的 sid）
- 血统：`ops/radius/v2072-t11-combo`（**8/8 Pass 的干净基线**）。
  生成方式（`build/v2094_gate/make_pkg2094.py`，幂等）：先取 v2093 的 4 个文件，再把 **L2b 整块还原成
  v2072 的写法**；生成器**逐条 assert**「还原后的入口 tiling 读取块」与「fallback 建表 900 字符区间」
  与 v2072 **逐字节相同**，且 kernel 相对 v2072 只剩 9 个 hunk（分属探针块 / L2c / q-vs 三组，见 §1）。
- 目录：`ops/radius/v2094-us4-qvs-l1-fix/`（4 个文件，278 614 B；上限 399 360 B，余量 120 746 B）
- **`ops/radius/v2093-us4-qvs-l1` 与 `ops/radius/v2072-t11-combo` 都是冻结包，本包一个字节都没碰。**

---

## 0. 为什么有这个包（T19 读数 → 处置）

`ops/radius/v2093-us4-qvs-l1` 判题（sid `6b0d1f5885ad43bbe0cc855b`，T19）**c4 Wrong Answer**，
`precision_ratio = 0.994359375`（361/64000 槽错 ≈ 0.564%），且 c4 `453.515 µs`。
同一发里 c1 `7.320` / c2 `6.700`（对 T11 的 `7.590` / `7.023` 是**真收益**）、c3 `70.656`（T11 `68.721`）、
c5–c8 `Skipped`（c4 失败后平台不再跑后面的格）。

v2093 相对父包一共 4 组改动；**本包把 `L2b`（入口延迟读）整块撤回**，其余三组原样保留：

| 组 | 位置 | 内容 | 本包 |
|---|---|---|---|
| **L1** | host `op_host/radius.cpp` L206–217 | `!wide_axis` 时 `cap = min(20, ceil(m/2))` | **保留**（c1 `−0.270 µs` / c2 `−0.323 µs` 已判题兑现） |
| **L2a** | host `op_host/radius.cpp` L137–142 | `tiling->spin = 0u;`（v2072 只算不写 ⇒ 该槽未初始化） | **保留**（见 §4：对 c4/c3 已证明是纯删除） |
| **L2b** | kernel 入口（tiling 12 槽读取块） | `tvIgn`/`tvQblk` 延迟读 + `tilUb` 提出块外 | **整块撤回 ⇒ 与父包逐字节相同** |
| **L2c** | kernel L2428–2436 / L2460 | `DD==2` 的两条 `Duplicate(pmsk, 0x55555555/0xAAAAAAAA)` 提前到第一道 `PIPE_ALL` 之前 | **保留** |
| **q-vs** | kernel L2570–2602 | 压实段三段发射（`3*rem → 3` 道 `PIPE_V`） | **保留** |

---

## 1. 唯一变量（具体到文件与行）

四个文件的 md5：

| 文件 | v2072（父） | **v2094（本包）** | v2093（冻结） |
|---|---|---|---|
| `op_kernel/radius.cpp` | 251 421 B `1337561687c56a50c35bcb28a1cbda5a` | 253 568 B **`29737185fd4ff2217fefc78b386975e8`** | 253 901 B `d96163284d4f769a6617fb52db219f45` |
| `op_host/radius.cpp` | 19 091 B `44e286f74326b895d7503961bce630d6` | 20 054 B **`f7c456488d92f49ffab7f96e99eda930`**（= v2093 的） | 20 054 B `f7c456488d92f49ffab7f96e99eda930` |
| `op_kernel/radius_tiling.h` | 1 562 B `1036a15004028cf2b3069319c56a7618` | 同父（未改） | 同父 |
| `op_kernel/tiling_key_radius.h` | 3 430 B `afada4ae46bf3485043760dd0bd40bde` | 同父（未改） | 同父 |

**kernel 相对父包只有 9 个 hunk**（`build/v2094_gate/make_pkg2094.py` 生成时逐条断言）：

1. **L2269–2277** 插入 `#ifdef V2093_QVPROBE` 探针全局（提交构建无此宏 ⇒ 0 字节）；
2. L2428–2436 插入 `[v2093 · L2c]` 注释 + `DD==2` 的两条提前 `Duplicate`；
3. L2460 删除原来那 3 行（`Duplicate(pmsk,nwtot)` / `Duplicate(pmsk[128])` / `PipeBarrier<PIPE_ALL>`），改留 1 行说明；
4. L2570–2575 插入 q-vs 注释；
5–8. L2576–2596 压实段三段化（预填 `for` → `PIPE_BARRIER` → `GatherMask for` → `PIPE_BARRIER` → `Adds for`）；
9. L2597–2602 收尾 `PIPE_BARRIER` + 探针计数。

**入口 tiling 读取块与 fallback 建表 900 字符区间与父包逐字节相同**（builder 用 `assert` 卡的）。

**host 相对父包只有 2 处**（`gate_v2094_us4.py::src_audit()` 逐行核过，非注释新增代码共 6 行）：

- L137–142 `tiling->spin = 0u;`（L2a）
- L206–217 `if (!wide_axis) { cap = min(20, ceil(m/2)); }`（L1）

**它与 v2093 的差别只有一处：L2b 没了。** 由此 host md5 与 v2093 相同（L2 的 a/b 都在 host，
L2b 在 kernel）；kernel 253 568 B vs 253 901 B（−333 B）。

---

## 2. 为什么这样改不违反"一个变体只改一件事"

这是一次**回归修复**，不是新机制叠加：L1/L2a/L2c/q-vs 四组是 v2093 里**已在判题机上拿到正收益或
零影响证据**的部分，本包**只做减法**（撤 L2b）。若把四组拆成单发，等于让已经兑现的 c1/c2 收益再等若干炮，
且无法回答"c4 是不是 L2b 弄坏的"这个唯一在问的问题。**唯一变量 = L2b 的有/无**（相对 v2093）。

---

## 3. 本机证据（全部可复跑，命令在 §7）

### 3.1 语义门禁（89 条用例 × bn）`RESULT: PASS`

```
汇总：89 条（用例 × bn）；不合格 0 条；q-vs 插桩合计 qvb=1555 qvm=1324 qvq=4275 qvs=8160
RESULT: PASS   （B≡Bpar、A≡Apar、engage 用例 B≡G ∧ fb=0 ∧ hit=eff、decline 用例 fail-closed、q-vs 真跑）
```

列含义（详见脚本头注释）：A = `RadiusRunRange<DD,FP16>`（生产臂，父包默认实例）；
B = 复刻 `radius()` 入口快路并调 `RadiusSmallDirect<...,entryFull=true>`，decline 则逐位回落 A；
G = `tools/radius_ref.py` 的 `window='full'` 朴素全扫（判题口径）。

- `A(child) ≡ A(parent)`、`B(child) ≡ B(parent)` 逐 token（89 条全绿）；
- engage 用例 `B ≡ G`、`fb == 0`、`hit == eff`；decline 用例 `hit == 0`、`fb == eff`、`B ≡ A`；
- `hit+fb+skip == bn` 每核核账、`Σnq == m`；
- q-vs 真跑：`qvm = 1324`、`qvq = 4275`（不是"零证据的相同"）；
- bn 不变性：同一用例在 bn ∈ {1, 8, 20, 40} 上 A 逐 token 相同；
- 每次读数记「生成时间 + 命令 + 源文件 md5」（AGENTS §8.3）。

### 3.2 `SMALL_US == 0` 实例的**机器码同一性**（本包对 c4 的核心证据）

```
【机器码同一性】`SMALL_US==0`（c4/c5 与 c3/c6 的实例）：g++ -O2 -S 与父包逐行比对
    c4   child   汇编  80580 行  md5=16050a4044320c90
    c4   parent  汇编  80580 行  md5=16050a4044320c90
    ⇒ c4/c3 实例（SMALL_US=0）：child 与 parent 汇编逐字相同 ✓
    us   child   汇编  52738 行  md5=f956b5d3b58edfc5
    us   parent  汇编  52574 行  md5=43aaf11b29caed10
    ⇒ µs 实例（SMALL_US=1，阳性对照）：child 与 parent 汇编不同 ✓（方法有效）
```

做法（`build/v2094_gate/asm_c4.py`）：把 kernel 的 `[CORE-BEGIN]..[CORE-END]` 段
**加上** `DevSyncAll` / `KernelRadius` / `Process` / `radius()` 入口函数一起编成 TU，
`g++ -O2 -S` 出汇编，规范掉 `.file`/`.ident` 后**逐行比对**。两组实例：

- **`KernelRadius<float,false,true>` + `<float,false,false>`**（= c4/c5 与 c3/c6 的实例）
  ⇒ **与父包同一份汇编（80 580 行、md5 相同）**。机器码相同 ⇒ 行为必然相同，
  连"同 TU 里多一段代码影响内联预算/栈帧"（v2029 那个坑）都被排除。
- **`KernelRadius<float,true,false>`**（= µs 四格的实例）⇒ 汇编不同（52 738 vs 52 574 行）

**仪器灵敏度对照**（`build/v2094_gate/asm_ctrl.py`，独立跑一次即可）：
父包 vs 父包 + 入口里一处 `tiling_data.qblk = tvQblk + 1u;` ⇒ 汇编**不同，593/80 586 行差异**
⇒ 该仪器**确实看得见入口函数的改动**，不是盲的。

### 3.3 为什么 c4 的行为级本地跑**不能**算证据

`RadiusGlobalCSR` 的跨核协议全靠 `SyncAll`（L4474/4510/4575/4760/5192/5197/5234 七处）。
本地 shim 的 `SyncAll` 是空操作、40 个 block 是**串行**跑的 ⇒ 本地跑 CSR 臂得到的是"伪多核"语义，
那样的"与父包相同"没有意义。门禁里保留了 7 条 `bn=40` 的 `RadiusRunRange<...,0,1>` 实例对拍
（`A(child) ≡ A(parent) ≡ G`，含 `ignore_same_index` 真/假、d=2/3、fp32/fp16），它们证明的是
**该实例的非 CSR 回落臂一个字节没动**；CSR 臂本身由 §3.2 的机器码同一性覆盖。

---

## 4. T19 的归因：L2b **不是** c4 WA 的可证明原因（重要，别误读）

用 §3.2 的同一套仪器去量 **v2093**（L2b 还在）与父包：

```
c4   child   汇编  80580 行  md5=16050a4044320c90      ← v2093
c4   parent  汇编  80580 行  md5=16050a4044320c90      ← v2072
⇒ v2093 的 SMALL_US==0 实例汇编与父包**也**逐字相同
```

即：**L2b（延迟读 `tvIgn`/`tvQblk` + `tilUb` 提出块）在本地编译器下对 `SMALL_US==0` 实例的机器码
零影响**。再看 c4 实际能碰到的所有改动：

| 改动 | c4/c3（`SMALL_US==0`）能不能碰到 |
|---|---|
| L2c / q-vs | **碰不到**：两者都在 `RadiusSmallDirect` 里；该函数 5 个调用点**全部**被 `if constexpr (SMALL_US)` 包住（`src_audit()` 按花括号配平逐点核过）⇒ `SMALL_US==0` 的 TU 里**不实例化** |
| L2b | 能碰到（入口里），但 §4 上表实测**机器码不变** |
| L1 | 碰不到：c4 `n ∈ [16384,24576)` ⇒ `wide_axis = (n>=8192) || …` 为真 ⇒ `if (!wide_axis)` 整块不执行 |
| L2a `spin = 0u` | 能碰到，且**只有一处**：`Process()` L4657 `if (td_.spin != 0u) { iters = spin*30000; … }` 的尺子死码；另一处 `tvSpin == 0u`（L4868）在 `if constexpr (SMALL_US)` 里 ⇒ c4 不可达。设置 0 = **纯删除一段死循环**，且那个循环唯一的写操作是 `acc == 0x5DEECE66DULL` 时写 `o0[0] = -777777`（LCG 输出，取值不可能命中） |

⇒ **本包（以及 v2093）都不该让 c4 变慢或变错。** c4 在 T19 里同时出现「6.6× 变慢 + 0.56% 槽错」，
形态更像**跨核同步/竞争**（`RadiusGlobalCSR` 的 `SyncAll` 协议）或平台侧抖动，而不是本包 diff 的直接后果。
这一点必须交给判题机验证，本地没有第二件仪器能分辨（§3.3）。

**给下一炮的建议 A/B（按信息量排序，均未提交）**：

1. **先把父包 `v2072-t11-combo` 原样再交一发**当对照。若它这一发 c4 也 WA/也慢 ⇒ 与我们的 diff 无关
   （平台/CSR 竞争），v2094 可以直接发；若父包 c4 仍然 8/8 干净 ⇒ 说明 c4 的差异确实来自
   「`spin` 槽：未初始化 → 0」这条唯一剩下的可碰面因素，那就发 **v2095 = 本包但去掉 L2a**（把 L2a 单独隔离）。
2. 不建议为 c4 再改 kernel：c4 的 `SMALL_US==0` 实例现在与 8/8 的父包**是同一个二进制**（§3.2）。

---

## 5. 预期与预登记判据（发之前就写死）

**机制**：L1 让 µs 四格的 `blockDim` 在 `m < 40` 时从 20 降到 `ceil(m/2)`（少开块 = 纯赚，
`ceil(m/B)` 不变）；L2c 把两条掩码 `Duplicate` 提前，并删掉 1 道 `PIPE_ALL`；
q-vs 把压实段的 `3*rem` 道 `PIPE_V` 并成 3 道；L2a 把 `spin` 写死 0，让入口 `fastOK` 的
`tvSpin == 0u` 条件**确定成立**（父包里是碰运气）。

**预登记判据**（逐格 µs 对 T19 那一发的 v2093 比，同时给 T11 的父包读数做参照）：

| 判据 | 内容 | 反证条件 |
|---|---|---|
| P1 | c4/c5/c6/c3 **不变慢**且 c4 **Pass** | c4 仍 WA 或任一 ms 格 +2% 以上 |
| P2 | c1 ≤ `7.320`（T19）、c2 ≤ `6.700`（T19） | 任一格回退到 T11 的 `7.590` / `7.023` 以上 |
| P3 | c7/c8 不退化（T19 没跑到，无基线 ⇒ 只要求"不比 v2072 差"） | 任一格 +2% 以上 |
| P4 | 8 格全 Pass（`precision_ratio == 1`） | 任一格 WA/RE |

⚠️ **本机只证语义**（`AGENTS.md` §0.6：本地绿 ≠ 真机不炸、本地快 ≠ 真机快）。
上面 P1–P4 全部要判题机读数才能落地；本包在本地拿不出任何 µs。

---

## 6. 边界自检

- 4 个文件、`workspace_bytes = 0`、源码 278 614 B < 399 360 B；
- 4 个文件 CRLF 计数**全 0**（LF-only），无 BOM；
- 无 `PRINTF` / `getenv` / 环境变量读取；探针全局只在 `-DV2093_QVPROBE` 下编入（提交构建 0 字节）；
- 无 `(float)(<无符号表达式>)` 强转（AGENTS §4.7 红线）；
- `python -B build/_prefire_check.py ops/radius/v2094-us4-qvs-l1-fix --parent=ops/radius/v2072-t11-combo`
  ⇒ **0 error / 0 warn**（见 §7）。

---

## 7. 复跑命令

```bat
python -X utf8 -B build\v2094_gate\make_pkg2094.py                  :: 重建本包（幂等，含逐条 assert）
python -X utf8 -B build\v2094_gate\gate_v2094_us4.py                :: 89 条语义门 + CSR 实例段 + 源码审计 + 机器码同一性
python -X utf8 -B build\v2094_gate\asm_c4.py                        :: 单独跑机器码同一性（含阳性对照）
python -X utf8 -B build\v2094_gate\asm_ctrl.py                      :: 仪器灵敏度对照（入口一处 +1u ⇒ 必须不同）
python -B build\_prefire_check.py ops/radius/v2094-us4-qvs-l1-fix --parent=ops/radius/v2072-t11-combo
```

⚠️ **`build/_suite_vec.py` 对本包（以及父包 v2072、v2093）的 B 列都编译不过**：
`build/research/2dtile/_suite/_tu_*_B.cpp:1760` `Cast(LocalTensor<int32_t>, const LocalTensor<float>&, …)`
的重载在 shim 里没有 ⇒ **父包 v2072 与 v2093 报的是同一条错**，属该套件与 shim 的既有缺口
（不是本包引入的回归）。所以本包的语义证据只用 §3.1 的 89 条 × bn 专项门。
