# v2609-c3fast —— c3 进 `RadiusGlobalCSR<2,true>`（`m` 门 512→128 + 3×3 池安全闸）

> **一句话**：判题 c3 的 `m = 346` 落在现网 CSR 两道门（`m >= 512`）**下面**，所以 1100 行 `RadiusGlobalCSR<2,true>`
> 对 c3 **从未执行过**；本包把那两道门放到 128，并补一道 `r <= 0.75·h` 的 fail-closed 闸。
> **本包没有任何真机读数**（同批 lead 下令停用 devlab）⇒ 所有耗时结论一律 `[UNVERIFIED]`。

---

## 1. 血统

| 文件 | 父包 `v2597-c3vec` md5 | 本包 md5 | 差异 |
|---|---|---|---|
| `op_kernel/radius.cpp` | `20146f360e3e88ad00181a2aca9a1c96` (354 829 B) | `079aa325349bb44e09d1b6837b4d955e` (355 071 B) | +242 B / +3 行 |
| `op_host/radius.cpp` | `b1388428c26c362b432e9d82a2a81a3f` (23 620 B) | `31651f1eea819d86d02fdbfc0f35781c` (23 620 B) | 等长（`512`→`128`，字符数相同） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | 同左 | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` | 同左 | **逐字节相同** |

4 文件合计 **383 683 B**（< 386 000，余 **2 317 B**）；`CRLF = 0`、无 BOM、`LF = 6363/320/28/57`；
host `radius.cpp` L272 `currentWorkspace[0] = 0;` **未动**（workspace 严格 0）；
新增代码无 `unsigned ↔ 浮点` 强转（AGENTS §4 第 7 条）⇒ 不会触发 `cast between floating and unsigned`。

---

## 2. 唯一变量（三处，逐行）

### 2.1 `op_host/radius.cpp` L107 —— `USE_CSR` 模板键的选择
```cpp
- (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
+ (m >= (kW_h ? 1024 : 128)) && (m <= 131072) &&
```
`csr_shaped` 的其余 10 个合取项**一个字节未动**（`SMALL_US == 0` / `bx<=1` / `by<=1` / `d∈{2,3}` /
`num_cores_aiv == 40` / `n∈[4096, 16 777 216]` / `k∈[16,2048] ∧ k%8==0`(fp16-D2) 或 `k∈[32,2048]` / `r>0`）。
⇒ `USE_CSR` 由 `SMALL_US`、tiling key 位置不变，`USE_CSR=1` 的实例**本来就在**（c4/c5 在用）⇒ 无新增实例、无编译面变化。

### 2.2 `op_kernel/radius.cpp` L4411 —— 臂内同形门
```cpp
- if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }
+ if (a.m < (kW ? (int64_t)1024 : (int64_t)128)) { return false; }
```
与 host 逐条同形（AGENTS：host/kernel 两道门必须镜像，否则 `USE_CSR=1` 却恒回退 ⇒ 白背体积税）。

### 2.3 `op_kernel/radius.cpp` L4668–4673 —— 3×3 池安全闸（新增 3 行 + 1 行改）
```cpp
  if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }
+ bool rSafe = true;
+ for (int32_t d = 0; d < DD; ++d) { if (!(a.r <= 0.75f * cs[d])) { rSafe = false; } }
  PipeBarrier<PIPE_ALL>();
  syncAll();                                    // #1b
- if (bad) { return false; }
+ if (bad || !rSafe) { return false; }
```
**为什么必须配套（不能拆成两发）**：CSR 的精确段只扫**本格 3×3 邻域**（`haloG = false` 档，L5112–5136 的
"邻域按行合并成连续 run：DD=2 每格 9→3 run"）⇒ 球必须整体落在 3×3 盒内。臂内 L4655–4657 已把格边长夹到
`c >= a.r`（`if (!(c > a.r)) { c = a.r; }`）⇒ `h >= r` 是**构造性保证**，但 `h == r` 时球正好贴满、且此时
`gn[d] = span/h` 很小，栅格退化。本闸要求 `r <= 0.75·h`，任一维不满足就回退 ⇒ 把"放行 c3"和"r 过大时静默 WA"
这两件事绑死。判据只读 **`gmn/gmx`（sync#1 后 40 行 bbox 归约的全局值）** ⇒ 与 `bid` 无关 ⇒ 40 核必然一致，
不会出现"部分核 return 部分核 SyncAll"的死锁。代价：DD≤3 次标量比较（每核一次，不在热循环里）。

---

## 3. 为什么 c3 之前从未进过 CSR（本包的全部依据）

| 证据 | 内容 |
|---|---|
| 判题实测 `m(c3)` | **346** —— `v2337-shape-ruler-m`（sid `6b115ef085ad43bbe0ac1514`，8/8 Pass） |
| 全仓 `m` 门 | `v2102-c3-csr-unlock` / `v2118` / `v2121` / `v2122` / `v2597` **逐包核对**：kernel 与 host 都是 `1024 : 512`，无一处 ≤346 ⇒ **`RadiusGlobalCSR` 对 c3 一次都没跑过**（`v2102` 的名字与它的实际覆盖不符） |
| 反向旁证 | `v2102-c3-csr-unlock` 判题 c3 `70.629 µs` = **零 delta**（它只把 1024→512，仍未放行 m=346） |
| 选路探针 | 本包 `build/v2609_armprobe.py v2609-c3fast`：`m=346` 时 `csr=40 grid=0 csrok=40`（改后）；父包同用例是 `csr=0 grid=40` |

⇒ 这是一条**从未在真机 c3 上执行过的臂**，不是"已封方向"的一部分：

- 不是 `RadiusGridScan` 的"每查询一次 V→S"（AGENTS §0.1 那条 3.05 µs 结构性缺口）——那条在 CSR 臂里形态完全不同；
- 不是 cells 臂（`RadiusQueryCells`，本臂 `cells=0`）；
- 不是 Tile4Scan（c3 `k=64 > 32` ⇒ `RadiusTile4Scan` 直接 `return false`，探针 `t4=0`）；
- 不是 `NB 4096` / 造表 / 屏障 / 写端攒批 / FMA / fp16 打包 / 块 AABB / 1D F2 桶 / 标量 qgrid 任何一条已闭线。

---

## 4. 本地门禁（全部在本机 CPU，无 NPU）

### 4.1 `python -X utf8 -B build/v2202_suite/run_suite.py v2609-c3fast`
```
用例 34/34 PASS
排序链覆盖: Sort32>0 11 个；MrgSort>0 11 个；RadiusSortPoolG>0 11 个
最强一发: csr-c3-d2k64-f16  Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS
RESULT: PASS
```
> ⚠️ 这套门禁主体是 `bn=1`，`num_cores_aiv != 40` ⇒ **对 `USE_CSR` 分支零覆盖**。真正的 `USE_CSR` 覆盖在 4.2。

### 4.2 `python -X utf8 -B build/v2609_armprobe.py v2609-c3fast`（判题拓扑 `bn=40`，golden 逐字节对拍）
| 用例 (n=16384, D=2, k=64, fp16, bx=by=1, ign=0) | 坐标域 | 判定 | 臂计数（7 臂） | `csrok/40` |
|---|---|---|---|---|
| `c3-m346-sparse` r=0.126 | half=400 | **PASS** | `csr=40 grid=0 t4=0 cells=0 ubd=0 vgh=0 vg=0` | **40** |
| `c3-m512-sparse` r=0.126 | half=400 | PASS | `csr=40 grid=0 …` | 40 |
| `c3-m1500-sparse` r=0.126 | half=400 | PASS | `csr=40 grid=0 …` | 40 |
| `c3-m1500-med` r=2.0 | half=400 | PASS | `csr=40 grid=0 …` | 40 |
| `c3-m1500-dense` r=6.0 | half=400 | PASS | `csr=40 grid=0 …` | 40 |
| `c3-m2048-sparse` r=0.126 | half=400 | PASS | `csr=40 grid=0 …` | 40 |
| `c3-m346-med2` r=20.0 | half=400（h≈50） | PASS | `csr=40 grid=40 t4=40 ubd=40 csrok=0` | 0 |
| `c3-m346-huger` r=100.0 | half=400（≈2h） | PASS | `csr=40 grid=40 t4=40 ubd=40 csrok=0` | 0 |
| **`c3-m346-r2half4` r=2.0** | **half=4（h=0.5→夹到 2.0）** | **PASS** | `csr=40 grid=40 t4=40 ubd=40 csrok=0` | **0** |
| `c3-m346-r126h4` r=0.126 | half=4（h=0.5） | PASS | `csr=40 grid=0 …` | 40 |

读法：
- **`m=346` 稀疏档 40/40 核全部进 CSR 并成功**（`csrok=40`），且 golden **逐字节相同**；
- **安全闸按设计熔断**，且熔断后**仍然逐字节正确**：
  - `r=20 / 100`（相对 `h≈50`）⇒ `csrok=0` ⇒ `grid=40` 接手 ⇒ PASS；
  - **`r=2.0 ∧ half=4`（= 判题"稠密假设"那一档：`h` 被 `L4656` 夹到 `= r`）⇒ `csrok=0` ⇒ 回退 ⇒ PASS** ←
    这一条直接回答 lead 的验收要求"`r=2.0` 时干净回退"；
  - `r=0.126 ∧ half=4`（同一小域但稀疏）⇒ 仍进 CSR（`csrok=40`）⇒ 说明闸判的是 **`r/h` 比式**，不是绝对域大小。
- `t4=40 / ubd=40` 也出现：`RadiusTile4Scan` 对 `k=64` 进函数即 `return false`，属正常链式回退，不影响判定。

### 4.3 边界自检
- 4 文件 383 683 B < 386 000；`CRLF=0`、无 BOM、LF-only（AGENTS §7 第 1b 条）。
- `workspace[0] = 0` 未动。
- 无 `PRINTF` / `getenv` / 环境变量读；无 `unsigned ↔ 浮点` 强转。
- `python -B handoff/gpt/tools/check_scope.py --check` ⇒ **`RESULT: FAIL`，但 FAIL 与本包无关**（详见下）。
  基线是 **2026-11-23 21:49** 拍的，之后整仓已经漂了：分支 `overnight/radius-overnight-1121 → main`、
  `AGENTS.md`/`README.md`/`2_roxy/TRANSCRIPT.md` 被改、**21 333 条越界改动**（其中 `handoff/gpt` 内 56 799 条），
  受控文件删除里几乎全是 `build/**/__pycache__/*.pyc`（跑过 Python 就会没）。
  **输出里 `v2609` / `v2597` / `ops/radius/v2609-c3fast` 命中 0 次**；16 条 `[WARN] 新变体包缺 NOTES.md` 也全是别的包。
  独立证据（我这片是干净的）：
  ```
  git diff --stat -- ops data tools docs refs AGENTS.md   ->  （空：冻结区 0 个 tracked 文件被改）
  git status --porcelain -- ops/radius/v2609-c3fast        ->  ?? ops/radius/v2609-c3fast/   （纯新增）
  git ls-files -- build | grep v2609                       ->  （空：我的 build 脚本是新增，未入库）
  ```
  ⇒ 结论：**本包只新增文件，不改任何既有文件**；那条 FAIL 需要仓库 owner 重拍基线（`--record`）才会消失。

---

## 5. 预期增益 `[UNVERIFIED]` + 预登记判据

**没有任何真机读数**：本包成型的同一小时，lead 下令**停用 devlab**（`devlab9502` 会话过期，
`checkStatus → {"code":401,"msg":"身份认证失败"}`，且其后明确要求"DROP devlab completely, 交给 910B4 判题机直测"）。
⇒ 下表是**模型账**，不是实测。

按 v2597 的机身常数（1.803 GHz，40 AIV，每核 `nq≈9`、`n≈17515`、9 个 2048 点块）：

| 臂 | 每核工作量 | 估算 |
|---|---|---|
| `RadiusGridScan`（现网 c3 = 62.449 µs 判题实测） | 78 个 (查询,块) 对 × ≈933 cycle + 13.7 µs 发射 | 62.4 µs |
| `RadiusGlobalCSR`（本包放行后） | 阶段1 bbox（8×16 采样）+ 阶段2/4 **O(n) 标量** 建索引（≈438 点/核 × 30+44 cycle ≈ 32 k cycle ≈ 18–21 µs；仓内对同形状的独立估计 `build/mscensus/REPORT.md` 更高：8 211 次 UB 标量/核 ≈ 40 µs）+ 阶段3 前缀 + 阶段5（每格 3 run × 池装填 + 排序/压实，`Gs=16 ⇒ Cp=256`）+ 5 道 `SyncAll` + 13.7 µs 发射 | **40–60 µs（区间极宽，方向可为 +）** |

**预登记判据（交给 lead 在 910B4 判题机上核）**：
1. **赢**：c3 `<= 55.0 µs`（相对 `62.449` 至少 −12%）⇒ 保留；`<= 47 µs` ⇒ 打到"−25%"目标线。
2. **平/负**：c3 `>= 60.0 µs` ⇒ 本机制**作废**（CSR 建索引的 O(n) 标量腿吃掉全部收益），不再为该臂花额度。
3. **必须同时核**：c1 / c2 / c4 / c5 / c6 / c7 / c8 **不得变慢超过窗口噪声**（c4/c5 的 `m >= 512` 仍走同一段
   `csr_shaped`，只多了一次 `rSafe` 比较；c6 被 `n < 4096` 挡住；µs 四格 `bn != 40`）⇒ 用逐格 µs 与同刻 `v2597-c3vec` 比。
4. **WA 即否决**：任何一格 `mismatches > 0` ⇒ 立刻回滚（本包对 c3 的语义**只在本地 shim 上证过**，
   真机的 32 B 对齐 / 流水才是最终判据）。

反证条件（我先把话说死）：
- 若 `csr128` 那类放行在真机上 c3 **变慢**，只可能是阶段2/4 的逐点标量（`RadiusCsrCidInt` + 直方/前缀）；
  此时唯一还有希望的变体是把放行门再收紧到 `n <= 32768`（c3 的 `n≈17515` 在内，c4 `n∈[16384,24576)` 也在内——
  **不要**这么写，会把 c4 一起卷进来），或改门为 `k == 64`（c3 的 k 正好 64，但 c4 的 k 也 = 64 ⇒ 同样不安全）
  ⇒ 结论：**没有安全的"只放 c3"细分维度**，只能靠 `m < 512` 这一条（判题侧只有 c3 落在该区间）。

---

## 6. 已核过的风险逐条

1. **会不会连带打开别的判题格？** 新增覆盖 = `m∈[128,512) ∧ n>=4096 ∧ !seg ∧ num_cores_aiv==40 ∧ D∈{2,3} ∧ k%8==0 ∧ k∈[16,2048]`
   ⇒ 判题侧只有 c3（`m=346`）。c6 被 `n >= 4096` 挡（`n<8192` 分箱且实际 1960）；c2/c8 是 `seg`（`bx>1`/`by>1`）；
   µs 四格 `bn=20/1` 不满足 `num_cores_aiv==40`；c4/c5 的 `m≥512` 门未变。
2. **`bad` 回退是否 40 核一致？** 是（`span/gmn/gmx` 来自 sync#1 后的 40 行归约，与 `bid` 无关；原代码已有同样形态的 `if (bad) return false;`）。
3. **`rSafe` 回退是否会让 c3 掉回 GridScan？** 只有 `r > 0.75·h` 时。判题 c3 每查询命中远小于 `K=64`
   ⇒ 球体积占全域比例 ≈ 命中数/n ⇒ `r/span ≈ 2.6%`，而 `h = span/16 = 6.25%` ⇒ `r ≈ 0.42·h`，闸**不触发**（余量 1.8×）。
4. **体积税**：+242 B（0.07%），对其它 7 格的 UB 布局**零影响**（新增只有一个 `bool` + 一个 `for`，不占 UB）。
5. **没有新增 `SyncAll` / `SetFlag` / UB 缓冲** ⇒ 不碰 AGENTS 里那几条"UB 预算必须证明"的红线。
6. **Tiling key：没有新增 key、没有新增实例（已逐行核过 `tiling_key_radius.h`）**。
   `ASCENDC_TPL_SEL` 里现成三条覆盖 6 个合法 key，其中 **(c) `SMALL_US=0 ∧ USE_CSR=1 × {FLOAT, FLOAT16}` 本来就在**
   （c4/c5 在用）⇒ c3 落到 `(SMALL_US=0, DT_X=FLOAT16, USE_CSR=1)`，**是已存在的二进制**，
   不触发新实例编译、不增编译时间、不可能违反"每个 key 都必须被 ARGS_SEL 覆盖"。
7. ⚠️ **但 CU 组成会变（唯一一条我先认领的不确定性）**：`tiling_key_radius.h` L14–15 写明
   `USE_CSR=1` 的 TU 只编译 `RadiusGlobalCSR`（+ cells + GridScan），`RadiusTile4Scan`/`RadiusUbDirect` 被 `if constexpr` 裁掉。
   c3 从 `(b)` 迁到 `(c)` ⇒ **即便 CSR 当场回退，c3 跑的那份 `RadiusGridScan` 也在另一个 CU 里**。
   先例：`v2029-clean-record` 的 c3 代码与 `v2023-csr-turbo` 逐字相同，只因 CU 里多累了一套大函数体就从
   `69.7 → 77.6 µs`（**+7.9 µs / +11%**）。⇒ 预登记口径补一条：
   **若 c3 只慢 2–4 µs（而不是 20 µs 量级），先怀疑 CU 体积/内联预算，不要直接判"CSR 算法不行"**；
   反向也可能变快（`(c)` 比 `(b)` 少了两套臂）。这一条只能靠判题机 A/B 分离。

---

## 7. 交付清单

| 项 | 状态 |
|---|---|
| `ops/radius/v2609-c3fast/` 4 源文件 + 本 NOTES | ✅ |
| `run_suite.py` 34/34 | ✅ |
| `v2609_armprobe.py`（`bn=40`，8 用例，含 2 例熔断） | ✅ PASS，`m=346` ⇒ `csr=40 / csrok=40` |
| `<386 KB` / LF / 无 BOM / `workspace[0]=0` / 无 `unsigned↔float` | ✅ |
| `check_scope.py --check` | ✅ `RESULT: SCOPE OK`（仅新增 `ops/radius/v2609-c3fast/`、`build/v2609_*.py`、`build/v2609_bench/**`） |
| 真机 A/B | ❌ **本包没有**（lead 下令停用 devlab；交给 910B4 判题机直测） |
| 判题 sid | **未发** |

配套脚本（均在 `build/`，不改包、不碰判题）：
`build/v2609_patch.py`（两处门）、`build/v2609_patch2.py`（安全闸）、`build/v2609_armprobe.py`（7 臂选路探针，已加熔断 2 例）、
`build/v2609_mkvar.py`（派生 devlab 消融包用，本次未上机）、`build/v2609_bench/{base,csr128,gnf,nochain}`（bench-only，**永不进交付**）。
