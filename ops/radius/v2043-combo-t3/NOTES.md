# v2043-combo-t3 —— T3 破局包（c6 UbXBand + c3 批容量封顶，基底 v2041-csr-v3）

> **本包 sid：未发**（T3 最早 02:05 +08:00 由 lead 发炮；本包不自带任何借来的 sid）
> 生成方式：`python -X utf8 -B build/v2043_combo/make_combo.py`（**幂等**：连跑两次 md5 不变）
> 门禁副本：`python -X utf8 -B build/v2043_combo/make_adapted_tests.py`
> 结构审计：`python -X utf8 -B build/v2043_combo/audit.py`

---

## 0. 一句话

**把 T2 里"只跑了 c1 就 RE"的两个新臂（c6 窄带臂、c3 批量抽取臂）从**已经稳定 8/8 的血统 `v2041-csr-v3`** 上**重新**合入，
并且**不带**任何已知会炸的代码（`RadiusSmallDirectSeg`、`v2040` 的 S3 除法瘦身）**，
目标是 **8/8 全 Pass**，让 c3/c4/c5/c6 四格**都拿到真机读数**（T2 因为 c2 RE 全 Skipped，这四格一个数都没有）。

## 1. 血统与指纹

| 项 | 值 |
|---|---|
| 基底包 | `ops/radius/v2041-csr-v3`（= `v2032b-csr-sortpool-fix` 8/8 Pass ＋ `v2041` CSR v3 排池臂，`test_csr40` 26/26） |
| 补丁 1 | `ops/radius/v2036-c6-ubxband`（c6 单批 1D x 分桶 UB-CSR ＋ 三段窄带 ＋ 三路归并臂 `RadiusC6UbXBand` ＋ 3 个 helper ＋ 1 行 `RadiusRunRange` 调度） |
| 补丁 2 | `ops/radius/v2039-c3-fast`（`RadiusTile4Scan`：`sel` 槽区 4×`NB` ＋ 批内 `na` 条批量 `GatherMask` ＋ 单次 `V_S` 排干） |
| 补丁 2b | **[v2043-arch] 批容量按 4096-lane 甜点区封顶**：`tbMax = min(4, 4096/al)`（`al=2048 ⇒ 2`，且 `>= 1` 硬约束），组批循环 `na < 4u → na < tbMax` |
| **未合入** | `v2040-us4-slim` 的 `RadiusSmallDirectSeg`（T2 c2 `ACL 507015` 根因：`rbR*8` 非 32 B 对齐 ＋ `pL%8==4` 向量核异常）、`v2040` 的 S3（`uint32` 除法 ＋ `qa` 位掩码） |

**4 文件指纹（上传集，`\r\n` 全 0）**

| 文件 | bytes | CRLF | md5 | 与 v2041 |
|---|---:|---:|---|---|
| `op_kernel/radius_tiling.h` | 1 562 | 0 | `1036a15004028cf2b3069319c56a7618` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 | 0 | `afada4ae46bf3485043760dd0bd40bde` | **逐字节相同** |
| `op_host/radius.cpp` | 18 571 | 0 | `7183ffb1ed4a26997b8cd76867fe3abb` | **逐字节相同** |
| `op_kernel/radius.cpp` | **360 902** | **0** | **`8f735ae0b77b4f1767f8f38bfd1e932d`** | 改（见 §2） |
| **合计** | **384 465** | 0 | — | 判题硬限 399 360（390 KB）／本包自定上限 385 000 |

`workspace_bytes = 0`（host 未改一行）；无 `PRINTF`/`getenv`；内核类型仅走 `tiling_key_radius.h` 里的 `ASCENDC_TPL_*`（本包**未新增**类型声明）。

## 2. 唯一变量：**为什么是复合改动、为什么不拆**

> AGENTS §"一个变体只改一件事"要求复合改动逐条论证。这里三条都**已经在各自独立包上过门禁**，
> 本炮的**唯一自变量其实是"基底换成 v2041 并去掉两个已知炸点"**；三条改动是**从既有包整块搬运**，
> 不新增任何手写逻辑（补丁 2b 除外，见下）。

1. **c6 窄带臂（v2036）**：在 `RadiusRunRange` 里 `v2032b` 血统的原臂**之前**插一行 `if (RadiusC6UbXBand<...>) { return; }`，
   门内自带与 `RadiusUbDirect` 逐字同构的 fail-closed（`DD==2 ∧ !FP16 ∧ !seg ∧ bx==1 ∧ by==1 ∧ !ignSame ∧ n<=8192 ∧ m>=4096`）
   ⇒ 任一不成立**无损退回旧臂**。**c6 是真机 10.64× 的深坑格**，且 T2 没拿到它的读数。
2. **c3 批量抽取（v2039）**：只动 `RadiusTile4Scan` 内的抽取段（`sel` 槽区 `1×NB → 4×NB`、每批 `na` 条各一次 `GatherMask`、把 `na` 道 `V_S` 排干压成 1 道）。
3. **补丁 2b（`tbMax`）**：**这一条是新增语义**，来自 lead 的架构诊断 —— 旧 Tile4 在 c3 慢 +3.6 µs 的原因是
   `al = 2048` 时 `na = 4 ⇒ tl = 8192 lane`，越过 4096-lane 高效区。改成 `tbMax = min(4, 4096/al)`（`al=2048 ⇒ 2`），
   `>= 1` 是**硬约束**（否则组批 `while` 永不进批 = 死循环）。UB 槽区仍按 `4*NB` 预留，`tbMax <= 4` ⇒ 容量与越界性不变。
   **它与补丁 2 不可拆**：`tbMax` 改的就是补丁 2 引入的那个组批循环。

**为什么不拆成两炮**：T2 已经证明"c2 一 RE 就全 Skipped"⇒ 一夜间能拿到的读数**取决于 8/8 Pass**，
而 c3/c4/c5/c6 四格的真机数**一个都还没有**。拆成两炮=两发里至少一发打在"只补一格的读数"上，
不如一发把四格读数**同时**拿到；且两格互不相交（c3 `bx=1` µs 域 / c6 `n<8192` ms 域），风险不叠加。

## 3. 体积纪律：只裁注释，一个可执行字符都不动

- 未裁剪的合并内核 ≈ 398.4 KB，超 385 000 上限 ⇒ 必须压 **37 464 B**。
- 裁剪器（`make_combo.py: trim_comments`）**只删整行注释**：`strip().startswith('//')`、无反斜杠续行、非 `#` 预处理行；
  **保护名单**：`[CORE-BEGIN]`、`[CORE-END]`（hostsim `extract_core` 靠它们切内核）、`三路归并`（`test_ubxband40` 的注入锚点）、`[v2043-arch]`（本包唯一新增语义的说明）。
- 策略：按注释块**字节数从长到短**截尾，每块保留首行标题 → 确定性、可重放。
- **审计证据**（`audit.py`）：`v2041 → v2043` 的全部差异 = **9 处代码改动（c3 × 7 / c6 新增块 / c6 调度行）＋ 13 处纯注释差异**，
  `未分类 = 0`；`CORE-BEGIN/END` ×1、注入锚点 ×1、`RadiusC6UbXBand` ×1、`tbMax` 写法 ×1、旧写法 `na < 4u` 已归零。

## 4. 门禁（全部在本包上跑，**7/7 PASS**）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -X utf8 -B build/_prefire_check.py v2043-combo-t3`（cwd=`ops/radius`） | **PASS**，0 err / 0 warn |
| 2 | `python -X utf8 -B build/hostwin/host_syntax_check.py v2043-combo-t3` | **PASS**（`[A 默认态] PASS`；B 态"开关行没找到"跳过 —— 本包没加开关行） |
| 3 | `python -X utf8 -B build/v2043_combo/test_csr40_t3.py` | **PASS 26/26**（A/B 逐字节相同、每核 ok 一致、`viol=0`；排池分支真跑：`spok` 最高 615/格） |
| 4 | `python -X utf8 -B build/v2043_combo/test_ubxband40_t3.py v2043-combo-t3` | **PASS 13/13**（40 核全 `enter=40`；`diff=0 miss=0`；退化/宽带反例正确 fail-closed） |
| 5 | `python -X utf8 -B build/v2043_combo/test_c3_bn40_t3.py` | **PASS 12/12**（40 核进 fast 臂；`gmsk_B==gmsk_A` 逐用例相等；`V_S` 10/12 用例增加） |
| 6 | `python -X utf8 -B build/v2035_us4_body/suite_us4_sort.py v2043-combo-t3` | **PASS 69/69**（三列 REF/B/T 全等；内核 md5 与本包一致 = `8f735ae0…`） |
| 7 | `python -X utf8 -B build/v2035_us4_body/suite_seg_sort.py v2043-combo-t3` | **PASS 13/13**（含 `bx>1`/`by>1`/空批/`r=0`） |

### 4.1 ⚠️ 三个门禁必须用**副本**跑（冻结脚本口径与本包基底冲突，不是放宽判据）

冻结脚本有三处**指向/口径**写死在源码里，直接跑**根本测不到本包**：

1. `build/v2041_csr_v3/test_csr40.py` 里 `PKG = 'v2041-csr-v3'` **写死** ⇒ 传 argv 无效，跑的是 v2041。
2. `build/v2039_c3/test_c3_bn40.py` 里 `PB = 'v2039-c3-fast'` **写死**（`PA=v2032b` 保持）⇒ 跑不到本包。
3. `build/v2036_c6_ubxband/test_ubxband40.py` 把排序族调用点写死 `3/3/1`（v2032b 血统）——
   本包基底 `v2041-csr-v3` 的 `RadiusGlobalCSR` 自己多一组 `MrgSortSrcList`+`MrgSort`+`Sort32`
   ⇒ 本包合法计数 **4/4/2**，冻结脚本在 **L181 `assert _n == 3` 直接 ERROR（已复现：`AssertionError: 4`）**。

⇒ `build/v2043_combo/make_adapted_tests.py` 生成三个**逐字副本**，只改"指向哪个包/期望计数"：
`test_csr40_t3.py`（PKG→本包）、`test_c3_bn40_t3.py`（PB→本包）、
`test_ubxband40_t3.py`（计数 `in {3,4}/{3,4}/{1,2}`，运行时打印真实计数 **4/4/2**）。
其余 13/26/12 个用例、40 核记账、注入锚点、全部判据 **100% 逐字保留**。

> 另注：`build/host_syntax_check.py` **不存在**，实际路径是 `build/hostwin/host_syntax_check.py`（本节 §4 第 2 行已按实际路径跑）。

## 5. 预期增益与**预登记判据**（真机读数未出，一律 `[UNVERIFIED]`）

参考：T2 的 c1 = **7.120 µs**（prec=1.0、Pass），是本包唯一已有读数；c2–c8 无读数。
历史 `v2032b` 8/8 读数（同血统）：c3 69.754 / c4 584.988 / c5 266.638 / c6 419.3 量级。

| 判据 | 内容 | 反证条件 |
|---|---|---|
| **P1（硬）** | **8/8 全 Pass**，尤其 **c2 必须 Pass**（T2 的 RE 不能复现） | 任一格 RE/WA ⇒ 立即回滚到 `v2041-csr-v3`（该包已知 8/8） |
| **P2** | c6 显著快于 `v2032b` 的 c6（v2036 历史预期 −15%~−30%） | c6 ∈ [0.95×, 1.05×] × v2032b ⇒ c6 臂**零收益**，记负结果 |
| **P3** | c3 快于 `v2032b` 的 c3（批量抽取 ＋ 4096-lane 封顶） | c3 ≥ 1.02× × v2032b ⇒ 封顶假设不成立，交回架构组 |
| **P4** | c1 **不慢于** T2 的 7.120 µs ±0.3（c1 代码与 `v2032b` 逐字节同，只受窗口影响） | c1 > 7.6 µs ⇒ 判为窗口（c2 同码可漂 +18%），不算机制退化 |
| **P5** | c4/c5 与 `v2032b` 同量级（本包对它们只加了"排序族多一个调用点"的代码体积，无逻辑改动） | c4/c5 慢 >3% ⇒ 归因代码体积税，记入 §"加代码惩罚未碰 shape" |

**预期净效应**：c6 是 10.64× 的深坑格，若 P2 兑现，单格 `t/tbest` 改善带来的均分增益按
`100/(1+ln(t/tbest)/ln1.5)` 两端各算一遍 —— **具体数值须用发炮时刻的 `tbest` 现算，禁止外推**。
c1/c2/c7/c8 四格：代码路径与 `v2032b` 逐字节一致（`v2041` 只多一个 ms 档 CSR 臂，µs 四格不可达），**预期零影响**。

## 6. 风险清单（发炮前已知的全部风险）

1. **c2**：本包**不含** `RadiusSmallDirectSeg`，c2 走原 `RadiusRunSegVec`（`v2032b` 已验证 8/8）⇒ **P1 的主风险已消除**。
2. **c6 臂真机对齐**：`RadiusC6UbXBand` 的 `DataCopy` 基址/长度沿用 v2036 已过门禁的形态（该包 `bn=40` 13/13）；
   若真机 c6 RE ⇒ 退回 `v2032b` 的 c6 路（旧臂仍在）。
3. **c3 `tbMax`**：`al` 由 `valid` 决定，`tbMax >= 1` 已由 `tbc < 1u ? 1u` 兜住 ⇒ 无死循环；
   UB 槽区仍 4×`NB`，`tbMax <= 4` ⇒ 无越界。
4. **注释裁剪**：只删整行注释，`audit.py` 证明 13 处差异全为注释；三个测试注入锚点均保留（×1）。
5. **体积**：384 465 B < 385 000（自定）< 399 360（硬限）；CRLF = 0。

## 7. 复现

```bat
python -X utf8 -B build/v2043_combo/make_combo.py          :: 生成包（幂等，打印 4 文件 md5/CRLF）
python -X utf8 -B build/v2043_combo/audit.py               :: 结构/体积审计（断言"改动只在 3 个区域"）
python -X utf8 -B build/v2043_combo/make_adapted_tests.py  :: 生成 3 个门禁副本
```
