# `build/v2610/` —— µs 四格启动/prep 线的实验记录与「P1 列门禁」工具

> 配套包：`ops/radius/v2610-us4-launch`（已回退为父包等价体，`sid: 未发`，见其 `NOTES.md`）。
> 本目录文件：`v2610_make.py`（生成被撤销的 `pairMode` 版）、`v2610_size.py`（注释裁剪）、
> `mut_probe.py`（变异实验）、**`pairgate.py`（P1 列三向门，唯一能跑到 `RadiusSmallDirect` 的本地门）**、
> `pairfire.log`（变异实验输出）、`pairgate.log`（三向门输出）、`trimmed_comments.txt`。

---

## 1. 为什么需要 `pairgate.py`：`RadiusSmallDirect` 在既有门禁里**一次都跑不到**

`RadiusSmallDirect`（父包 L2409 起）是 P1 / `code==1` 在判题机上唯一的薄路径，调用点只有两处：
`RadiusRunRange` 里 `if constexpr (SMALL_US) { if (RadiusSmallDirect<DD,FP16>(...)) return; }`（L3782）
与 kernel 入口的显式特化（L6245–6249）。本地 34 例门禁跑不到它，三条互相独立的原因：

| # | 原因 | 证据 |
|---|---|---|
| 1 | `build/research/2dtile/drv.cpp:91` 调 `RadiusRunRange<DD, FP16>(a)` ⇒ `SMALL_US` 默认 **false** ⇒ L3782 的 `if constexpr` 分支被整块丢掉 | 变异实验：`pairMode` 里 `Sub(p2, raw, qpair[t*8], …)` 改成 `Sub(p2, raw, raw, …)`（p2 恒 0 ⇒ 所有点都算命中），34 例仍 **`34/34 PASS` / `RESULT: PASS`**（`mut_probe.py`、`pairfire.log`） |
| 2 | 就算驱动改成 `true`，父包 L2444–2445 `if (kk8 == kk) { if (nq > 16) return false; }` 在 **`bn=1`（nq=m=75>16）拒收** | `pairgate` 里所有 `bn=1` 行的 `sd=1`（进去了）但 `al=0`（没走到 `pairMode` 那一行） |
| 3 | 34 例里唯一带 `bn=20` 的 `c2-d2k8-f32-bx2by2` 是 `bx>1 ∧ segA=false` ⇒ 被 L2434 的 `if (!((!a.seg)||(a.bx==1)||segA))` 拒收 | `pairgate` 的 c2 两行 `sd=1/20` 而 `al=0` |

⇒ **「六门全绿」对这条路径等于零证据**（AGENTS §9 ⑳ 的又一颗实例，且这次连 `bn=40` 拓扑也救不了，
因为驱动根本没进那一列）。

---

## 2. `pairgate.py` 怎么做的（全部只读复用，未改任何冻结文件）

```python
A  = load(build/v2202_suite/run_suite.py)     # 复用其 DRVFIX / DECL / DUMP / INJ / build_exe / cmp_gold
ab = A.ab                                     # = build/research/2dtile/ab2dt.py
```

1. **驱动改 `SMALL_US=true`**（内存里往 `A.DRVFIX` 追加两条，按出现顺序各命中 1 次）：
   ```
   'if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }'
   '        for (int64_t bid = 0; bid < bn; ++bid) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }'
   ```
   （第二条必须在第一条替换之后才唯一 —— 两条原样是同一个调用，直接全局替换会命中 2 次。）
2. **插桩**（往 `A.INJ` 追加，锚点在包 core 里 `count==1`）：
   - `    const bool gate322 =` → 前置 `++g_v2610_sd;`（证明"进了函数"）
   - `    const bool pairMode = (DD == 2)` → 前置 `g_v2610_al/kk/dd = …;`（证明"走到这一行"，并打出 `al/kk/DD`）
   - `        if (pairMode) {` → 尾部 `__atomic_fetch_add(&g_v2610_pair, 1, …);`（证明"分支真的执行"）
   - `A.DECL`/`A.DUMP` 追加同名计数器 + 静态析构打印（`parse_all` 只认 `STAT ` 前缀 ⇒ **前缀必须是 `STAT `**）
3. **三向判定**：`A.cmp_gold(raw, case)`（`tools/radius_ref.py` 朴素全量扫）、`raw_A == raw_B` 逐字节、
   `pair` 计数。
4. **用例集**刻意覆盖：判题四格形状（n=448/1024/1025/**2048**）、`al` 跨过 1024 老闸、`kk=8` 与 `kk=4`、
   `kk=5` 反例、`n=4097`（`al=4160 > 4096` ⇒ `pairMode` 必须为 false）、`nohit`、`r=0`、`ignore_same`、
   DD=3 对照（c1/c7）、`bx=2` 对照（c2）；每个用例跑 `bn=1/8/20`。

**用法**：`python -X utf8 -B build/v2610/pairgate.py`（约 100 s 编译 + 20 s 运行）。

---

## 3. 实测结果（`pairgate.log`，2026-12-06）

正则：`A`=父包 `v2605-us4-break5`，`B`=本包 `v2610-us4-launch`（`pairMode` 版）。
（**撤销后**的等价体另跑一遍 = `pairgate_equiv.log`：22/22 行 golden 全 PASS、A==B 全同、`pair=0`、`RESULT: PASS`；
同时 `run_suite.py v2610-us4-launch` = `34/34 PASS` ⇒ 现役包体与父包在两条门上都等价。）

| # | 用例 | bn | A golden | B golden | A==B | pair | sd | al | kk | DD |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | c8-n2048-f16 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 2 | c8-n2048-f16 | 8 | PASS | **FAIL** | **异** | 27 | 8 | 2048 | 8 | 2 |
| 3 | c8-n2048-f16 | 20 | PASS | **FAIL** | **异** | 35 | 20 | 2048 | 8 | 2 |
| 4 | c8-n1024-f16 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 5 | c8-n1024-f16 | 20 | PASS | **FAIL** | **异** | 20 | 20 | 1024 | 8 | 2 |
| 6 | c8-n1025-f16 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 7 | c8-n1025-f16 | 20 | PASS | **FAIL** | **异** | 20 | 20 | 1088 | 8 | 2 |
| 8 | c8-n448-f16 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 9 | c8-n448-f16 | 20 | PASS | **FAIL** | **异** | 20 | 20 | 448 | 8 | 2 |
| 10 | c8-n2048-f32(bx1by1) | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 11 | c8-n2048-f32(bx1by1) | 20 | PASS | **FAIL** | **异** | 20 | 20 | 2048 | 8 | 2 |
| 12 | c8-n2048-nohit | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 13 | c8-n2048-r0 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 14 | c8-n2048-ign(n=m) | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 15 | c2-bx2-n2048 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 16 | c2-bx2-n2048 | 20 | PASS | PASS | 同 | 0 | 20 | 0 | – | – |
| 17 | c1-d3k8-f32 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 18 | c1-d3k8-f32 | 20 | PASS | PASS | 同 | 0 | 20 | 2048 | 8 | **3** |
| 19 | c7-d3k8-f16 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 20 | c7-d3k8-f16 | 20 | PASS | PASS | 同 | 0 | 20 | 1088 | 8 | **3** |
| 21 | neg-k5-d2-f32 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |
| 22 | neg-big-n4097 | 1 | PASS | PASS | 同 | 0 | 1 | 0 | – | – |

**读法**：

- **`bn=1` 全同是"没跑到"，不是"跑对了"** —— `sd=1` 但 `al=0`，被 `nq>16` 拒收（原因 2）。
  这也正解释了为什么 34 例门禁（`bn=1`）对这个包毫无判别力。
- `bn=8/20` 时 `pairMode` **真的执行**（`pair=20~35`），而输出**与 golden 不一致**：
  同时出现假阳性（`got(0,765)` / `gold(-1,-1)`）与假阴性（`got(-1,-1)` / `gold(0,507)`）
  ⇒ 错在**相邻对求和**本身，不是边界、不是常量偏置。
- DD=3 对照（c1/c7）与 `bx=2` 对照（c2）**逐字节相同** ⇒ `if constexpr`/`if (pairMode)` 的分流没有误伤其它格。
- `kk=5`、`n=4097` 两个反例 `pair=0` 且逐字节相同 ⇒ 分流条件本身写对了。

**诊断结论**：`d2[i] = sq[2i] + sq[2i+1]`（交错布局的相邻对求和）在 CANN 上只能用 `PairReduceSum`；
离线文档 `build/doc-api/CANN_API.md` L704 **只给了名字**（《归约计算》目录），没有签名/语义/示例，
本仓唯一真机先例 `build/elecops/ref/swiglu_jnu_operators-selling/op_kernel/swi_glu.cpp:241` 无法反解参数。
用自造 3-op 版本（6 参广播 `Sub` + `Mul` + `PairReduceSum`）**不 bit-exact** ⇒ 不可发。

---

## 4. 这条线的经济性（为什么即便修好也不发）

- 省掉的只有 DD==2 的解交错 prep：2×`GatherMask` + 2 道屏障，作用在 `2·al=4096` float 上，**每核一次**；
  按 `v940` 口径 `prep ≈ 1.381 µs` 中这一段估 **0.2~0.3 µs/格**。
- 只有 **c8** 满足 `DD==2 ∧ kk∈{4,8} ∧ kk8==kk ∧ bx==1 ∧ by>1 ∧ nq≤16`：
  c2 被 L2434 挡在厚路径（`bx>1 ∧ !segA`），c1/c7 是 DD=3。
- 交错布局的**每查询算术是中性**（367 vs 366 cycle/query @ rem=2 口径）⇒ 收益只能来自 prep。
- `c8: 7.043 → ≈6.8 µs`（−2.8%），其余 7 格 0；均分 **+0.15~0.24 `[UNVERIFIED]`** < 发炮门 **+0.5**。

⇒ 建议：这条线**现在的正确处理是关闭**，并把判据写死（`NOTES.md` §6）：
只有在 NPU 上确认 `PairReduceSum` 语义、且本地重构后 c8 预估 **≤6.30 µs（≥−10%）** 时才重启。

---

## 5. 顺带取得的正面结果

`pairgate.py` 首次给**现役基线 `v2605-us4-break5` 的 P1 列**补上本地语义证据：
**22/22 行 golden PASS**（含 `bn=1/8/20`、DD=3、`bx=2`、`nohit`、`r=0`、`ignore_same`、`kk=5`、`n=4097`）。
此前该列**没有任何本地证据**（34 例门禁完全绕开它）。
