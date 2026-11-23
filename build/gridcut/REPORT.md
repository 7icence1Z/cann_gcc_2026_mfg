# gridcut REPORT — g1 拆解（h1/h2）+ 空槽收尾向量化刀（h1k）

夹具：`fx_wA`(m=950 K=64 n=16384 D=2 fp16) / `fx_wB`(n=8192)；核数 `RADIUS_RDIM=20`；
每臂 **3 进程 × reps=10**（driver3，事件计时）。下表 `min` = 3 进程各自 `TIMING min` 的最好值，
`median` 同理；**只有同窗口内的读数才互相比较**。
基线 `bd592` = `ops/radius/v592-bdknob/op_kernel/radius.cpp`（md5 `578A5F72…` 与 `pinstall/bd592/kernel_md5.txt` 一致）。

## 1. g1 拆解（wA，只删不增）

| 探针 | 删掉什么 | median（p1/p2/p3） | 最好 median | 最好 min |
|---|---|---:|---:|---:|
| `g1` | 整个 wave 体（上一窗口 23:1x 测的） | 32.10 / 33.24 / 32.54 | 32.10 | 20.20 |
| `h1` | + 空槽收尾（`qct..kk` 写 (-1,-1)） | 32.70 / 25.70 / 22.66 | **22.66** | 16.32 |
| `h2` | + 攒批 flush（2×`DataCopyPad`） | 30.70 / 33.70 / 30.66 | 30.66 | 21.52 |

判据：`h1` 比 `g1` 低 **−9.4 µs（median 32.10→22.66）**，`h2` 只低 −1.4 µs（在 3 进程抖动内）⇒
**空槽收尾最肥，flush 可判 ≈0**。（`g1` 是 23:1x 那一窗口的读数，非本窗口；`h1/h2` 本窗口。）
⚠️ 关键交叉验证：**同一段空槽循环在 g1 里只值 ~9 µs，在真核里值 ~116 µs**（见 §2）——
`g1` 里 `continue` 之后 `cntq` 恒 0、写入值是编译期常量 `-1`，编译器把逐槽 store 合并了；
真核的 `cntq/kk` 是运行期值 ⇒ 只能逐槽 2 次标量写（≈21 ns/槽）。**g1 阶梯会系统性低估这一项。**

## 2. 刀 `h1k`：空槽 (-1,-1) 改成 chunk 起点一次向量铺底

改动（唯一变量，`build/_v549ab/probes/h1k.cpp`，已复制 `build/gridcut/h1k_emptyfill_knife.cpp`）：
1. chunk 入口加 `if (sk.burst) { Duplicate(w0i,-1,nslot*2); Duplicate(w1i,-1,nslot*2); PipeBarrier<PIPE_ALL>(); }`
   （int32 视图 ×2，−1 的 32 位全 1 ⇒ int64 = −1；UB 基址沿用既有的 `oW0/oW1`，**偏移 0，64 B 对齐**）；
2. 原逐槽空槽循环整段用 `if (!sk.burst)` 关掉（非 burst 路一字不改，仍逐槽 `RadiusPut` 到 GM）。
**没有动** hit 写端、造表、算术、压实、`DataCopyPad` 的源/目的偏移 ⇒ 不踩 v382/v383/v384 的 32 B 对齐雷。

| 臂 | 夹具 | min 最好 | median 最好 | 对基线 |
|---|---:|---:|---:|---:|
| `bd592` | wA | 217.26 | 228.20 | — |
| `h1k` | wA | **101.60** | **110.56** | **−53.2% / −51.5%** |
| `bd592` | wB | 141.22 | 151.36 | — |
| `h1k` | wB | **66.44** | **74.80** | **−52.9% / −50.6%** |

**OUTBIN：逐字节相同。** wA `md5=5bb361e23ac4b1b6`（基线 3 进程 + 刀 3 进程全同），
wB `md5=32d280bcfb1be732`（同上）。`verify=PASS`，无 RE/WA。

## 3. 结论与风险

- 门槛：**≥15% 已远远达到**（两档 −51%~−53%）；>15% 是构造性的，均来自同一条被删掉的逐槽标量循环。
- 风险（必须让 lead 拍）：收益 ∝ **空槽数量**。wA 每查询只填 ~8/64 槽（`gen_fx.py` 的 `hits=0.12125*K`），
  所以空槽 56/64。**判题 c3 的真实填充率未知**（AGENTS 记 c3「K=64 满密度」）；若 c3 真是满密度，
  这把刀在 c3 上净收益 ≈0，最坏多付 2 次 `Duplicate`/chunk（~0.1–0.3 µs，<0.3%）。
  ⇒ 对 c1（12.125% 填充）这类稀疏格是稳赢；对满密度格近似 no-op，**不是地雷**。
- 未做：`h3`（y 载入）、`h4`（1/8 wave）、roofline 自检 —— 按 lead 的时间裁减指令停做。
- 下一步建议：① 在**真 c3 形状**（D=3/16384/K=64/fp16，判题同 blockDim）上复测这把刀；
  ② 若 c3 稀疏，这把刀可与满 15% 门槛合并成一发；③ 空槽与 hit 写端的 barrier 已用 `PIPE_ALL` + 既有
  `S_MTE3` 覆盖（V 在 `PIPE_ALL` 之前完成），真机 6/6 逐字节相同 ⇒ 语义链闭合。

---

## 更正：wA 是 98.2% 满填（并撤回 §3 的空槽风险论证）

> 本节由 lead 的复核要求驱动。**结论先行：`h1k` 的收益无法归因，禁止当证据引用。**
> 全部证据都可本地复现：`python -B build\gridcut\audit_gc.py`（逐行/深度核对）、
> `python -B build\gridcut\cnt_gc.py`（shim 计数，输出 `build\gridcut\cnt_gc.out`）。本轮**没开设备**。

### C1 采纳 lead 的事实纠正

wA 由 `gen_c3.py fx_wA 950 64 16384 2 bx=1 by=1 fp16 r=0.04` 生成（`rng.random` + seed `20261122`，
`build/_v549ab/gen_c3.py` 第 88–94 行），m·K = 950×64 = **60800 槽**，空槽 **1082**（填充率 98.22%）。
§3 里「wA 每查询只填 ~8/64 槽（`gen_fx.py` 的 `hits=0.12125*K`）」**是错的**——那个公式属
`gen_fx.py` / `gen_fx2.py`，wA 不走它。⇒ 空槽预算 = 1082 槽 × 2 次 `SetValue` = **2164 次标量 UB store**；
按 ENTRY_DECOMP 的 4.9 ns/次 ⇒ **全网格上限 ≈ 10.6 µs**（20 核并行摊薄后每核 ≈0.5 µs）。

### C2 逐行核对：patch 到底删了/加了什么（行号 + 花括号深度）

`audit_gc.py` 用花括号深度自动定位锚点；base/h1/h2/h1k 的**花括号净值全为 0**（无未闭合）。

| 包 | 插入行 | 深度 | **实际被跳过的东西** |
|---|---|---:|---|
| `g1` | `h1.cpp` L1184 `continue;` | 4（`for nbase` 体内第一句） | L1183 **整个 wave 体**（x 读入 → GatherMask → 命中写 → qct/qfl 更新） |
| `h1` | `h1.cpp` L1297 `continue;` | 4（L1293 `for q` 体内第一句） | L1293–L1299 **空槽收尾的整个 `for q` 循环**（不是只跳过内层 Put） |
| `h2` | `h2.cpp` L1304 `continue;` | 4（`if (sk.burst){` 体内第一句） | L1301 整个 flush 块（`S_MTE3` 旗 + 4 次 `DataCopyPad` + `MTE3_S` 旗） |
| `h1k` ① | `h1k.cpp` L1183–L1190 `if (sk.burst){ 2×Duplicate + PipeBarrier<PIPE_ALL>() }` | 3 | **加活**（不是删活），每 chunk 2 次向量铺底 |
| `h1k` ② | `h1k.cpp` L1302 `if (!sk.burst) {` … L1310 `}` | 门在 3，体内到 4/5 | `burst=true` 时跳过 L1303 **整个空槽 `for q`**；`RadiusPut2(-1,-1)` 落在 L1307 深度 6 ⇒ 确在门内 |

**交叉验证（决定 h1k 语义是否闭合）**：h1k 里 `flush-if` 仍在深度 3、`flush-dma` 仍在深度 5，
与 base 完全一致 ⇒ **flush 没有被 `if (!sk.burst)` 包进去**。故 h1k 在 burst 路上跳过空槽循环、
flush 照发，OUTBIN 才可能完整（真机 6/6 进程 md5 相同）。

### C3 本地 shim 计数：空槽 Put 次数 / `sk.burst` / 这一刀的净工作量

shim = `build/research/2dtile/shim2dt.h` + `drv.cpp`（真语义伪向量），`bn=20` 模拟 20 核、`qblk=0`、
夹具 = `gen_c3.py` 同一条 `rng.random` 序列。`set` = 标量 `SetValue`（写 UB）次数，`vec` = 向量原语次数，
`dc` = GM→UB 元素数。

| 臂 | 输出里 `row0==-1` 的槽 | dc | get | **set** | vec |
|---|---:|---:|---:|---:|---:|
| `v592-bdknob`（= bd592 真源） | **1082** | 655 360 | 87 822 | **153 256** | 45 946 |
| `h1k` | **1082** | 655 360 | 86 872 | **151 092** | 45 986 |
| Δ | 0 | 0 | −950 | **−2164** | **+40** |

- **`RadiusPut2(...,-1,-1)` 调用次数 = 1082**（全网格；h1k 里 = 0）。与 lead 从 `ref.bin` 数出的 1082 独立吻合。
- **Δset = −2164 = 2×1082，精确相等** ⇒ 这一刀删掉的**只有**空槽那 2164 次标量 UB store，一行不多；
  **Δvec = +40 = 2 次 `Duplicate` × 20 个 block**，加上的也精确。Δdc = 0 ⇒ x 读入量一字未变。
- 空槽 store 只占整臂标量 store 的 **2164/153 256 = 1.41%**。
- **`sk.burst` = true（20/20 block）**，证据是 Δset 恰为 −2164：若 `burst=false`，`if (!sk.burst)` 会
  **执行**空槽循环，Δset 必为 0。静态侧四条守卫在 wA 上全过：`nslot=3072 ≤ WSLOT=4096`、
  `sbase*8`/`nslot*8` 均 32 B 整数倍、`a0≤sbase ∧ b0≥sbase+nslot`（同一核独占整段槽）、`a.o0` 由
  aclrtMalloc 给 256 B 对齐。
- shim 侧 h1k 输出与基线**逐字节相同** ⇒ 真机上 OUTBIN 的相同性在本地独立复现（不怕"没跑起来"）。
- 小口径差（不影响结论）：本地重造的 golden 数出空槽 1034（98.30%），比 1082 少 48 槽（0.08%，
  疑是 band/cell 口径差）；但**内核自己写出的 -1 槽数 = 1082** 与 lead 的 `ref.bin` 一致，且 1034/1082
  都远低于能解释 115 µs 的量级。

### C4 归因结论：**h1k 的 −115.7 µs 无法归因，禁止引用**

- 硬矛盾（差一个数量级）：本条 patch 能删掉的工作上限 **10.6 µs**，实测 **−115.7 µs**
  （wA median 228.20 → 110.56，`gc_go.out`）。同窗口 wB 一样 −50.6%。
- 同一份源码里没有第二条路径被这条 patch 碰到：Δdc = 0、Δvec = +40（只是加的两条 `Duplicate`）、
  Δget = −950（空槽循环里每 chunk 47.5 次 × 20 块 `qct.GetValue`）。**故收益不是"少干活"少出来的。**
- 最可能的**非 patch** 解释：**构建来源不同**。三份探针（h1/h2/h1k）是 23:4x 同一窗口从
  `cp -a $R/proj_qq` 直接编的，而 `bd592` 的 install 来自更早的窗口；我只暂存了 `op_kernel/radius.cpp`，
  **`op_host/radius.cpp`（tiling：blockDim / QM / 分块宽度）是 `proj_qq` 当时的版本**。op_host 不同 ⇒
  语义相同、tiling 不同 ⇒ **OUTBIN 逐字节相同 + 时间差 2×**，正是本次读到的指纹。
- **反证方式（通道恢复后 30 min 内可判）**：
  ① `md5sum $R/proj_qq/op_host/radius.cpp` 应等于本地 `ops/radius/v592-bdknob/op_host/radius.cpp`
  的 `37D1F9A174A05A31DEF38CF27A29A3CB`（devlab 已断，本轮没能查：`ping` ⇒ `ERROR: 'data'`）；
  ② 用**同一份** `proj_qq` 副本重编一个源码一字未改的 `bd592b`，就地 `bd592b` vs `bd592` 做 A/B：
  **若 `bd592b ≈ 110 µs` ⇒ 2× 来自来源/环境，与这把刀无关；若 `bd592b ≈ 228 µs` ⇒ 刀真有效果，
  但机制仍是未知，一样不许引用，必须先解释再发炮。**
- 因此 §3 的「≥15% 已远远达到（−51%/−53%）」与「门槛达成」**一并撤回**。这把刀目前在
  wA 上的可信上限是 **10.6 µs ≈ 4.6%**，**达不到 15% 门槛**（对 c3 若真为满密度格，则近乎 no-op）。
