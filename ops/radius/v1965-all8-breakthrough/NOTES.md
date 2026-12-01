# v1965-all8-breakthrough —— 八格破冰：四条独立破冰臂 + 五处真机对齐修复的**合成包**

> **sid = 「未发」**（本包从未提交过平台；本文件里的任何时间/分数都不得被当作判题读数。
> 复用别人的 sid 会污染台账，见 `AGENTS.md` 「远端交接硬性规则」第 4 条。）

- 生成方式：`build/v1965_all8/merge.py`（**锚点切片 + 断言**，不是手改；脚本可复跑、结果逐字节可复现）
- 基座包：`ops/radius/v1961-c4-novs`（`op_kernel/radius.cpp` md5 `e33c0611e7cb471a50a5810bf7de27cd`，169 088 B）
- 合入源（四个已判题验证过的正交破冰包）：

| 源包 | 内核 md5 | 字节 | 合入的部分 |
|---|---|---|---|
| `v1962-c3-cells` | `87e6708c42bcb2cc3ff078527364b80d` | 167 828 | `RadiusC3CellsTier` + `nc = 40` + `armWorth \|\| …` |
| `v1960-c6-cells` | `9be0e09e646dc346136fc30cb6dc49bb` | 190 066 | `radius_c6l` 命名空间 + `RadiusQueryCellsLocal` 整臂 |
| `v1963-us4-anyk` | `2b20921a6c23b1543cc5b105cbf1467f` | 169 078 | `RadiusSmallEmitRow` + `RadiusSmallDirect`（anyK 档） |
| `v1933-us4-direct-entry` | `6301b3009bcabc85a404c9089f0d3519` | 158 349 | `SMALL_US` 直通入口（tiling 快路，c1/c7/c8） |
| `v1931-c3-and-hidden` | `dd108cb49ec859e0804df540cb0006eb` | 157 059 | **只**合入 fp16 隐藏臂（`seg ∧ bx>1` 的 `RadiusRunSegVec<,,true>`）；**它的造表改动一律没合** |
| 路径参照 | `v1950-clean-combo` `11c0bdefb974b746a9f23f5009fe42f1` | 173 629 | 只作 `SMALL_US` 入口那段的逐行参照，不整段搬 |

本包交付文件（全部 UTF-8 + LF，`\r\n == 0`、`\r == 0`）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 224 132 | `3fcc3139ac85e3efb99b0e1b27e7b33f` |
| `op_host/radius.cpp` | 13 440 | `c281f275527b9b83538cd82513bfc720` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 1 146 | `c34c69a6ddb6e9922249c51e8a2a1e88` |
| **合计** | **240 280 B = 234.6 KB** | 预算 390 KB（404 KB 会全格编译超时），余量 149.4 KB |

`op_host/radius.cpp` 与 `ops/radius/v1942-cells-novs/op_host/radius.cpp` **逐字节相同**
（md5 都是 `c281f275527b9b83538cd82513bfc720`）⇒ 提交面里 host 侧零改动，`workspace[0] = 0` 原样保留
（host L167-168：`size_t *currentWorkspace = context->GetWorkspaceSizes(1); currentWorkspace[0] = 0;`）。

---

## 1. 为什么这是一个"复合包"，而不是"一个变体只改一件事"

五处改动**两两互斥且各自 fail-closed**，任何一处不成立都只是退回旧路、不改变语义；
它们分别只对**不同的判题格**生效，拆开发等于对同一份内核连发五炮、每炮都要重赌一次编译与 8/8：

| # | 唯一变量（具体到行） | 只对哪一格生效 | 判负条件（保持旧路） |
|---|---|---|---|
| A | `armWorth = armWorth \|\| RadiusC3CellsTier<DD, FP16>(a);`（L2944，档位判据本体 L1979-1999）＋ `nc` 由 `(n>32768)?40:80` 改为**该档强制 40**（L2004） | **c3**（D=2 / fp16 / !ignSame / n≈16384 / m∈[512,1023] / k%8==0） | 不满足档位 ⇒ `armWorth` 仍是原式 ⇒ cells 臂不进 |
| B | `if (RadiusQueryCellsLocal<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }`（L2952，函数体 L2162-2504，`radius_c6l` 常量 L2105-2135） | **c6**（D=2 / f32 / !seg / n∈[1024,8192] / k∈[1,32] / **k%8!=0** / !ignSame / nq≥64） | 门上 9 条（L2169-2185、L2199）任一不成立，或 `cnt > kPack = 1024`（L2447）⇒ 整臂 `return false` |
| C | `RadiusSmallDirect<DD, FP16>` 的 anyK 档（函数 L2630-2904，`RadiusSmallEmitRow` L2592-2629） | **c8**（k%8!=0：新增 `kk8 = (k+7)&~7` 路径，`k%8==0` 仍走原 `fastW` 档） | 任一容量闸不过 ⇒ `return false`（L2904 之前只有成功出口，`RadiusSmallDirect` 自身全 fail-closed） |
| D | `if constexpr (SMALL_US) { if (RadiusSmallDirect<…>) { return; } }`（L2915-2917）＋ tiling 快路 `fastOK`（L3442-3500，`return` 在 L3496） | **c1 / c7 / c8**（`SMALL_US == true` 的实例才有这条；`tvBx == 1u` 已放宽到 `bx == 1`） | `fastOK` 逐条（L3446-3451）不成立 ⇒ 落回 `RadiusTilingData tiling_data; …; op.Process()` |
| E | `if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) { if (RadiusRunSegVec<DD, FP16>(…)) { return; } }`（L2961-2963，函数 L2520-2545；`!FP16` 已去掉） | **隐藏盲点**：fp16 ∧ seg ∧ bx>1（此前两条向量臂都不匹配 ⇒ 掉进逐查询标量链） | 段函数自判（`RadiusRunSegVec` 内 `return false`）⇒ 交给下面的旧路 |

**五处都改在 `RadiusRunRange` 的**分派层**或彼此独立的函数体里，没有一处改算术、没有一处改契约**：
`RadiusPut` / 逐查询标量链 / `RadiusGridScan` / `RadiusCellExact` 一个字节都没动（逐字节 diff 见 §5）。

### 1.1 五处**真机对齐修复**（这是"合入"与"原封搬"的唯一差别，逐条都是真机炸点）

四个源包各自在自己的基线上判过题，但**基座是 `v1961-c4-novs`**，两条血统的对齐前提不同
（`v1960` 生在 `v1942` 血统、`v1963` 生在 `v1952` 血统）。因此合入时必须把下列 5 处按
`AGENTS.md` §4 第 1 条（32 B 写粒度 / 32 B GM 源对齐）与 `ACL 507015 / 507035` 的实际口径重算：

| 修复 | 位置 | 为什么非改不可 |
|---|---|---|
| (a) `a.x` 32 B 闸 | L2181-2185 `if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }` | c6 的 `DataCopy(stg, gx[off * 2u], nfp)`（L2243）GM 源 = `a.x + off*8` 字节；`off` 恒 `kCh = 2048` 的倍数 ⇒ `off*8` 是 16384 B 的倍数 ⇒ 对齐等价于 `a.x` 本身 32 B 对齐。不满足时 `ACL 507015` |
| (b) 点平面补齐 8 → **64** | L2192-2199 `nvu = ((uint32_t)n + 63u) & ~63u; calP = nvu;`（门已限 `n ≤ kPt = 8192`） | `CompareScalar` 的 `calCount` 必须是 64 的倍数，否则 `ACL 507035`。尾部 `[n, nvu)` 由 x 装载的 `Duplicate(stg[nfp], GRID_FAR, cap - nfp)`（L2246）恒毒化 ⇒ 5b 每块 `len` 恒为 64 的倍数、`ch0` 恒 2048 的倍数 |
| (c) `y` DMA-or-标量 兜底 | L2279-2283 `dmaYOk = ((uint64_t)a.y & 31u) == 0u && ((qb & 3) == 0)`；两条支路 L2284-2300 | `DataCopy(stg, gy[qb * 2], nfy)` 的 GM 源 = `a.y + qb*8` 字节 ⇒ 需要 `a.y` 32 B 对齐**且** `qb % 4 == 0`（否则 `ACL 507015`）。兜底支路用 `RadiusLoadPoint<2,false>`（同一个解码函数，逐位同值）并把 `[nqb, nqr)` 毒化 |
| (d) 4c 算术长度 `nqb` → `nqr`、格号比较 → `nq64` | L2269-2272 + L2343-2385（`Adds/Muls/Maxs/Mins/Add` 用 `nqr`；`CompareScalar(mask, qcl, (float)(int32_t)cell, CMPMODE::EQ, nq64)`） | 向量写按 32 B 落盘、`CompareScalar` 的 `calCount` 要 64 的倍数；`oMASK` 1024 B = 8192 bit 足够 `kQm = 2048`。仍用**真实** `nqb` 的地方只有 `GatherMask(…, (uint32_t)nqb, …)`（L2383，语义必须真） |
| (e) 5d 长度 `al64 / kk8` | L2452-2482 `al64 = (cnt + 63u) & ~63u`、`kk8 = (kki + 7u) & ~7u`；`Adds/Mul/Add/CompareScalar` 用 `al64`、`Duplicate(t0/t1,(int32_t)-1,kk8)`、`Duplicate(qs,(int32_t)qi,al64)`、`GatherMask(…, (uint32_t)cnt, …)` | 同上：向量/掩码长度必须 64 对齐，而**取出**必须用真实 `cnt`（否则把毒化 lane 写成命中） |

> `HardEvent` 编号复用（c6 内部 `MTE2_V(0)/V_MTE2(0)` 成对出现 4 次，L2247/2248、2255/2256、2289/2290、2294/2295）
> 是安全的：每一对都是**紧邻**的 `SetFlag` + `WaitFlag`，位于同一条依赖边上，`_prefire_check.py` 只报 WARN 不报 ERROR。

---

## 2. 预期增益（**全部 `[UNVERIFIED]`**）与预登记判据

`AGENTS.md` §3 第 5 条：本机没有 NPU/CANN ⇒ **任何"更快"字样都不许写成实测**。下面是**预期**，附依据与反证条件：

| 预期 | 依据 | 反证条件（真机若出现即判本项负） |
|---|---|---|
| c1 6.9 → **≈ 7.657 µs 级**（`v1933` 的单点读数口径）`[UNVERIFIED]` | `v1933-us4-direct-entry` 在 c1 上的机制就是"解完 tiling 直调 `RadiusSmallDirect`，不建表不扫块"；本包 L3442-3500 逐行同构 | c1 ≥ 7.9 µs（即与基座同速） ⇒ 入口快路没进（`fastOK` 被 `tvK`/`tvN`/对齐闸拦） |
| c8 落进 anyK 档（新增 `k%8!=0` 能力）`[UNVERIFIED]` | `RadiusSmallDirect` 的 anyK 档用 `kk8` 补齐 + `RadiusSmallEmitRow` 逐行落盘；`k%8==0` 走原 `fastW` 档不受影响 | c8 WA/RE，或 c8 明显变慢 ⇒ 行落盘的对齐前提在真机上不成立 |
| c3 进 cells 臂（`nc = 40` 使每核恰 1 格 ⇒ 只扫 1 遍 n）`[UNVERIFIED]` | `RadiusC3CellsTier` 判据 L1979-1999 与 host 的 `q0 = m*bid/bn` 逐核同值；`v1942` 的收尾快路让该档零 `V→S` 一次落盘 | c3 ≥ 31.8 µs（等价 `v655` 31.84 那档）⇒ 档位没进或被 `armWorth` 的旧式拦回 |
| c6 进 `radius_c6l` 臂（每查询 V→S 从 `~10·n/64` 降到 `36·11·n/64` 的摊销）`[UNVERIFIED]` | `v1960-c6-cells` 的结构性论证（L2174-2178 保留原文）；门限 `nq ≥ 64`，判题 c6 的 `nq ≈ 307` | c6 与基座同速 ⇒ 实际 `cnt > 1024` 绝大多数格 fail-closed（本机已实测 r=0.5 的密度就顶到 `cnt = 1030`，见 §4 第 3 条） |
| c4/c5 **不变**（不该有的动作，写出来是为了守住它） | cells 臂的 `armWorth` 原式一个字节没改（L2944 只是 `\|\|` 追加档位判据）；`RadiusQueryCells` 本体未动 | c4/c5 任一格慢 > 2% ⇒ 是"加代码的税"兑现了，要按 `AGENTS.md` §5 第 5 条回滚本包 |

**预登记判据（跑之前写死）**：

1. **P1** 8/8 Pass（无 WA/RE）；
2. **P2** c1 **改善 ≥ 0.3 µs** 且 c7 **不退化**（同 shape 两 dtype，任一反向即视为"窗口漂移"，按 `AGENTS.md` §0.6 第 6 条处理，不认账）；
3. **P3** c3 ≤ 31.8 µs（进 cells 档的硬标志）；
4. **P4** c6 ≤ 基座 c6（`v1961-c4-novs` 同日同窗口读数）**且** c4/c5 各格退化 ≤ 2%；
5. **P5** 均分增益 **> +0.5** 才值得作为下一发的基础（`AGENTS.md` §0.6 的发炮判据）；
6. **P6** 反证触发即**整包回滚**：任何一格 WA/RE、或 c4/c5 退化 > 2%、或 c1/c7 反向。

---

## 3. 本包专属门禁：`build/v1965_all8/test_v1965.py`（12 用例 × 2 列，**10.9 s**）

**为什么六道常设门禁对本包都不够**（这也是本脚本必须存在的原因）：

| 常设门禁 | 它们用的实例 | 对本包的信息量 |
|---|---|---|
| `_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` | `RadiusRunRange<DD,FP16>(a)`（`SMALL_US` 取默认 **false**） | 只覆盖 B / A / E 三条臂；**D（`RadiusSmallDirect` 直通）一次都不编译** |
| 同上，全部 | `bn = 1` | c6 的"每核 ≈307 查询 / `qb` 相位"、c3 的 `nc = 40` 分区**全不触发** |
| `build/research/2dtile/drv.cpp` | `o0` 钉在 `vector + 64`（`std::vector` 只保证 16 B） | 本包新臂的 32 B/64 B 对齐闸开或关不可控 |
| `_prefire_check.py` | 只数结构 / md5 | 零运行期信息 |

`test_v1965.py` 用 `build/v1965_all8/drv_v1965.cpp`（本包专属驱动）把 **`SMALL_US` 实例、`bn`、`o0` 的 64 B 相位、
`x`/`y` 的 32 B 相位、`Process()` 的窗口切分** 全部显式化，只编 **2 列**（省一半编译时间）：

- **REF** = 不定义 `RADIUS_HAVE_VEC` ⇒ 逐查询标量链（语义 oracle）
- **VEC** = 定义 `RADIUS_HAVE_VEC` ⇒ 同一份内核，`small=0/1` 两套实例在**同一个二进制**里

### 3.1 结果（`RESULT: PASS (0 个失败项 / 共 12 用例)`，10.9 s / 预算 30 s）

| 用例 | `A==B`（逐字节） | VEC 插桩计数（**证明机制真跑**，不是"门禁绿了"） |
|---|---|---|
| `c6-d2f32-n6000-k10`（n=6000, m=12288, k=10, bn=40） | ✅ | `c6hit=40`、`yfb=24`（24 核走标量 y 兜底，16 核走 DMA 支 ⇒ **两支都覆盖**） |
| `c6-d2f32-n6000-k10-win`（同上，满窗 mode=1） | ✅ | `c6hit=40` ⇒ 与窗口切分解耦 |
| `c6-d2f32-n6000-k32-decl`（k=32 ⇒ 门应判负） | ✅ | `c6hit=0`（负向对照：`(kk & 7) == 0` 那条闸真的在挡） |
| `c6-d2f32-xmis16`（`a.x` 32 B 错位） | ✅ | `c6hit=0` ⇒ (a) 的闸 **fail-closed 且语义不变** |
| `c6-d2f32-ymis8`（`a.y` 32 B 错位） | ✅ | `c6hit=40`、`yfb=40` ⇒ (c) 的兜底支路等价，不是"跳过查询" |
| `c6-d2f32-overcap-r6`（r=6.0 ⇒ 单格候选 6000 > 1024） | ✅ | `c6hit=0` ⇒ `cnt > kPack` 的 fail-closed 真的在挡 |
| `c4-d2f32-n16384-k32-ign`（n=16384, m=16384, k=32, ignSame=1, bn=40） | ✅ | `cells=40` |
| `c3-d2f16-n16384-m768-k32`（n=16384, m=768, k=32, ignSame=0, bn=40） | ✅ | `cells=40` ⇒ **靠 A 的档位判据才进臂** |
| `c8-d2f16-by4-m128-k20`（bx=1, by=4, k=20，`SMALL_US=true`） | ✅ | `us4=20`（anyK 档，`k%8!=0`） |
| `c1-d3f32-m75-k32`（D=3, f32, m=75, `SMALL_US=true`） | ✅ | `us4=20`（`fastW` 档，`k%8==0`） |
| `c7-d3f16-m75-k32`（同 shape 换 fp16） | ✅ | `us4=20` |
| `hid-d2f16-bx3by3-k16`（fp16 ∧ seg ∧ bx=3 ⇒ E 的隐藏臂） | ✅ | `seg=40` |

### 3.2 每核负载自证（`AGENTS.md` §9 ⑳：`bn=40` 通过 ≠ 机制被验证）

| 用例 | `Σnq == m` | 有工作核 | `nq` 范围 | `qb % 4 != 0` 的核 |
|---|---|---|---|---|
| 六个 c6 用例 | 12 288 == 12 288 ✅ | 40/40 | 307–308 | 24/40（⇒ y 兜底支路**必然**被踩到） |
| `c4-d2f32-n16384-k32-ign` | 16 384 == 16 384 ✅ | 40/40 | 409–410 | 24/40 |
| `c3-d2f16-n16384-m768-k32` | 768 == 768 ✅ | 40/40 | 19–20 | 24/40 |
| `c8-d2f16-by4-m128-k20` | 128 == 128 ✅ | 20/20 | 6–7 | 12/20 |
| `c1-d3f32-m75-k32` / `c7-d3f16-m75-k32` | 75 == 75 ✅ | 20/20 | 3–4 | 15/20 |
| `hid-d2f16-bx3by3-k16` | 128 == 128 ✅ | 40/40 | 3–4 | 24/40 |

`ok=1` 的核数（全部核，无一回退）：c6 六例 **40/40**、c4 **40/40**、c3 **40/40**、c8 **20/20**、
c1/c7 **20/20**、隐藏 fp16 段臂 **40/40**。

### 3.3 静态自检（脚本内 P7，全绿）

四文件 `\r\n == 0`、`\r == 0`；合计 240 280 B < 390 KB；`op_host` md5 与 `v1942` 相同；
`workspace[0] = 0`（`GetWorkspaceSizes(1)` 在场）；八条关键符号全在；
`(float)(<标识符>)` 强转正则体检 **0 处可疑**（`AGENTS.md` §4 第 7 条的编译错误形态）。

---

## 4. 已知边界（**不许当证据用**）

1. **入口快路（D 的 `fastOK`）本地走不到**：它只在 `KernelRadius::Process()` 里、由 tiling DMA 解出的
   `tvD/tvBx/tvBy/tvN/tvK/...` 驱动（L3428-3500）。本地驱动直接调 `RadiusRunSegs`，只能覆盖
   **`RadiusSmallDirect` 本身** ⇒ `fastOK` 的 6 条判据（尤其 `tvSpin == 0u`、`tvN ∈ [64,2048]`、
   `tvK ∈ [1,64] && k%8==0` 的**或**关系）**`[UNVERIFIED]`**，只能靠真机 c1/c7/c8 的读数反推。
2. **真机两条对齐规则本地零校验**：`shim2dt.h` 不实现"`DataCopy` 的 GM 源 32 B 对齐"、
   "向量写按 32 B 落盘" ⇒ 3.1 只证明"闸关掉时语义不变"，**不证明"闸真能挡住 507015"**。
3. **c6 臂的容量门比想象中紧**：本机标定（`build/v1965_all8/_dbg.py`）显示同一分布 `r = 0.5` 时
   单格候选数已到 **1030 > kPack = 1024** ⇒ 整臂 fail-closed；`r = 0.25` / `n = 2048` 才稳定进臂。
   **判题 c6 的真实密度未知**（`AGENTS.md` §0.3 ④：c2/c8 的 `m` 都还没测出来，c6 的 `r` 更没测）
   ⇒ c6 的收益**可能整格为 0**（不是负，只是不赚）。这是本包最大的未决项。
4. **`unsigned ↔ 浮点` 强转只做了正则体检**，本地 shim 不实现该编译器语义（`v980` 五门全绿却编译不过的先例）
   ⇒ 提交前请以平台编译日志为准（`python -B build\_read_compile_msg.py <sid>`）。
5. 本包**没有**动 `RadiusPut` / 标量链 / `RadiusGridScan` / `RadiusCellExact` 的任何一个字节；
   但"加代码的税"按 `AGENTS.md` §5 第 5 条仍可能与真机逐格读数不符 ⇒ 必须与**同夜重交的基座**逐格比。

---

## 5. 逐字节 diff 结论（相对基座 `v1961-c4-novs` 与真父包 `v1942-cells-novs`）

**相对基座 `v1961-c4-novs`**（`difflib.SequenceMatcher`，2751 → 3523 行）：

| 类型 | 行数 | 说明 |
|---|---|---|
| 纯插入 | **631** | 四条新臂的全部函数体 + c6 命名空间 + 五处对齐修复的注释 |
| 纯删除 | **0** | 基座一行都没删 |
| 改写（replace） | **212**（34 个 hunk） | 见下表，**全部**落在四处"被就地扩写"的既有函数上 |

34 个改写的归属（`base[a:b] → new[c:d]` 是行号区间）：

| 归属 | hunk 位置 | 改的是什么 |
|---|---|---|
| A（c3 档） | `1974 → 2001-2004` | 基座 `const int nc = (a.n > 32768) ? 40 : 80;` 扩成三目 + `RadiusC3CellsTier` |
| E（fp16 隐藏段臂） | `2047-2051 → 2509-2522`、`2066/2073/2075 → 2538/2545/2548` | `RadiusRunSegVecF32` → `RadiusRunSegVec<DD,FP16>`（模板化 + 去掉 `!FP16`），及函数内 3 处 `FP16` 化 |
| C（anyK 档） | `2086-2260 → 2635-2895`（共 9 个 hunk） | 基座 `RadiusSmallDirect` 的 `fastW` 单档 → 双档（`fastW` / anyK），主体是 v1963 的逐行同构版本 |
| E（调用点） | `2307-2309 → 2960-2962` | `if (a.seg && a.bx > 1 && !FP16)` → `if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256)` |
| D（入口快路） | `2705-2744 → 3359-3439`（共 6 个 hunk） | `Process()` 的 tiling 解析头 + `fastOK` 判据 + 直调 `RadiusSmallDirect` |

**相对真父包 `ops/radius/v1942-cells-novs`**：`build/_prefire_check.py` 报 **新增/改动 903 行、0 ERROR、9 WARN ⇒ `RESULT: PASS（可发）`**
（9 条 WARN = 8 条 `HardEvent` 新编号确认 + 1 条"L2944 触及 `armWorth` ⇒ 该臂可能在 8 格上不可达"，
后者正是 A 档位判据本身，属预期）。

## 6. 提交面自检（**本包不自己提交**，交 lead 复核后统一发）

```
[OK] 只有 4 个文件：op_kernel/radius.cpp、op_host/radius.cpp、op_kernel/radius_tiling.h、op_kernel/tiling_key_radius.h
[OK] 合计 240 280 B < 390 KB
[OK] \r\n == 0（LF-only），\r == 0
[OK] workspace[0] = 0
[OK] op_host 与 v1942 逐字节相同
[OK] 无 PRINTF / getenv / 读环境变量（未新增任何日志）
[OK] 算子名 / 结构体名 / ASCENDC_TPL_* 与基座逐字节相同（tiling_key 与 tiling.h 是整文件拷贝）
```
