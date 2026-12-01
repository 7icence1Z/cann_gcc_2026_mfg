# v2071-c6-c3-base —— c6 2D-grid CSR + c3 fast，其余逐字复用 T8（清白版基座）

> **性质：基座包（base candidate），不是单变量实验。** 本包由 `build/v2071_gate/make_combo.py`
> 从三个**已在本地门禁里跑绿**的既有包按**区域**拼装而成，不含任何新写的算术。
> **未发炮**（本包尚无 sid，台账不许写"已测"）；一切耗时读数继承自 T9/T10 的判题/本机读数并标注来源。

---

## 0. 一句话

把 **T10 组合器（`v2069-t10-combo`）的结构**保留，只做两处替换：

| | T10（`v2069-t10-combo`） | **T11（本包）** | 理由 |
|---|---|---|---|
| P1 c3 快路 | `v2063-c3-fast` `RadiusTile4Scan` | **同左，逐字** | c3 的 67.501 µs 冠军实现 |
| P2 小形状压实 | `v2068-us4-fast`（3 段压实） | **撤掉，回到 T8 原文** | T10 判题实测**负结果**：c1 `7.117→7.387`、c7 `7.427→7.737`、c8 `6.963→7.457` |
| P3 CSR 段 | `v2067-c4c5-2x` | **`v2066-c6-2dgrid`**（多 kW 档） | 本包要的是 **c6**（`k % 8 != 0`）走全局 CSR |
| `haloG` | `false`（T9 改的） | **`false`（同 T9 写法）** | T8 的 `haloG=true` 在 c4 上 +7.7 µs |

⇒ 本包 = **T10 去掉负结果补丁 + 把 c6 的 kW 模式接进来**。

---

## 1. 血统与 md5

| 文件 | 来源 | 字节 | md5 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 本包拼装 + `build/v2065_t9_gate/strip_comments.py` 去整行注释 | **249 706** | `f127c655fb8e79f970a43160fe92ad39` |
| `op_host/radius.cpp` | **`v2066-c6-2dgrid` 逐字**（多 `csr_shaped` 的 c6 分支） | 19 091 | `44e286f74326b895d7503961bce630d6` |
| `op_kernel/radius_tiling.h` | `v2058-t8-halo2d-ycast` 逐字 | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | `v2058-t8-halo2d-ycast` 逐字 | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |
| **合计 4 文件** | | **273 789** | CRLF = **0** |

- 预算：`< 399 360 B`（源码硬限），余量 **125 571 B**；`< 340 KB`（本轮自定目标），**267.4 KB ✅**。
- 逐字来源 md5 对照：`v2058` kernel `a892bcc3b4` / `v2063` kernel `3ee3a0f958` /
  `v2066` kernel `625e42f4b2` / `v2067` kernel `e8f823c39d` / `v2068` kernel `2e2cf25483`。

---

## 2. 唯一变量（具体到文件与行；全部由 `make_combo.py` 断言过命中次数 = 1）

拼装脚本 `build/v2071_gate/make_combo.py`，断言点与产物行号如下（行号为**去注释后**的
`op_kernel/radius.cpp`）：

### P1 —— `RadiusTile4Scan` 区域（源：`v2063-c3-fast`）
- 区域锚点：`// ===================== [v2007` .. `// 一个核负责的查询区间 [q0, q1)`
- 同时把 **旧 `[v809]` `FPGATE_LAND` Cast-shim 块**替换为 `v2063` 的一行 stub（v2063 把 shim
  前移到了 `RadiusTile4Scan` 之前；不替换会出现**两处** `#if defined(FPGATE_LAND)`，脚本断言恰为 1）。

### P3 —— CSR 段（源：`v2066-c6-2dgrid`）
- 区域锚点：`// ============ [v2023]` .. `// ======== [CORE-END] ========`
- 断言：区段尾必须是 `#endif  // RADIUS_HAVE_VEC`；`struct RadiusCsrUB` / `RadiusCsrPrefixVec` /
  `RadiusGlobalCSR` 都在内；`RadiusSortBatch` / `RadiusMrg4` 不在内。
- 内含（继承）：**`v2062` S1/S2/S4 + Stage-3 Hillis-Steele 前缀和**（`RadiusCsrPrefixVec`）、
  **`v2066` 的 kW 档**（`kW`/`rst`/`stB`/`stOff`/`gST`/`padI`、4 个写回分支、6a `rowB` 收窄）。

### P3-a —— `haloG` 强制 `false`（**本包唯一的"语义选择"**）
- L3665：`bool haloG = false;    // [v2065 T9] 关闭 2D Halo（9n scatter 税）`
- 原文（v2066 L4516）：`bool haloG = (DD == 2) && (9ull * (uint64_t)n <= 16777216ull);`
- **为什么等价、为什么更省**：原码的预算是
  `oTot = oTB + npA*pSE (+ 2*htB if haloG)`，放不下就 `haloG=false; pSE=pStep;` **重算同一个
  halo-free 预算**再看一次 ⇒ **"是否接管"的判定集合与强制 `haloG=false` 完全相同**（只是少算了
  一次 `2*htB`），而 `useHalo=false` 之后 UB 少预留 `2*htB`、c4/c5 少付 9n scatter 税
  （T8→T9 判题实测 c4 **−7.7 µs**，T10 复现 −5.4 µs 量级）。
- 已核：v2066 的 kW 档**不依赖** `haloG=true` —— kW 档在 v2066 门禁里 8 个用例全绿，
  其生效分支正是 `useHalo=false` 那一支（v2066 `NOTES.md` §4.2 原文："实际生效的是摘光环那一支"）。

### P3-b —— `RadiusUbDirect` 兜底臂的编译期门（源：`v2066`，位于 P3 区域**之外**）
- `if constexpr (!SMALL_US && !USE_CSR) {` → 4 行
  `if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {`
- 作用：让 **c6 那一支（`D=2 / fp32`）在被 P3 的 kW 路径拒绝时仍能落回 `RadiusUbDirect`**。

### P3-c —— `Process()` 里的 kW 预试（源：`v2066`，位于 P3 区域**之外**）
- 在 `if (off == 0 && (kk & 7) == 0) {` 之前插入 10 行：
  `if (off == 0 && (kk & 7) != 0) { if constexpr (!SMALL_US && USE_CSR) { if (td_.d == 2u && td_.isFp16 == 0u) { if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; } } } }`
- 返回 false 时，下面的快/慢路选择与 `v2058` **逐字相同** ⇒ fail-closed。

### P2 —— **刻意不应用**（`v2068-us4-fast` 的 `RadiusSmallDirect` 3 段压实）
- 机械证据：`make_combo.py` 用花括号配平取出 `RadiusSmallDirect` 整个函数体，
  断言**与 `v2058` 逐字节相同**（33 478 B / 595 行），并断言其中
  `tmpB` 出现 **0** 次、`GatherMask` 计数 **= 23**（= T8 的 23，v2068 为 30）。
- 依据：T10 判题读数 c1 `7.117→7.387`（+0.270）、c7 `7.427→7.737`（+0.310）、
  c8 `6.963→7.457`（+0.494）⇒ **负结果，已回滚**。

---

## 3. 为什么不是已封方向

- 不是"造表向量化 / blockDim 四扫 / 屏障 / 依赖深度 / 写端攒批 / FMA / fp16 打包 / 块级 AABB
  预筛 / 一维 F2 桶 / 标量 qgrid"（AGENTS §0.5）。
- **CSR + kW 是"换算法族"**：c6 的 `k ∈ [9,31]` 与 `k & 7 != 0` 这一档，`v2058` 只能走
  `RadiusUbDirect`（UB 全点驻留），本包让它走 40 核全局 CSR（格点直方图 + 前缀和 + 周期
  `GatherMask` 压实到紧行 `kk`）。这是 c6（467.9 µs 档）唯一的算法级入口。
- c3 的 `RadiusTile4Scan` 也是换族（定长 32 lane int32 池 + 位掩码 + 段尾 `GatherMask`），
  T10 实测 c3 = **67.501 µs**。

---

## 4. 预期增益 + 预登记判据（`[UNVERIFIED]`：本机无 NPU/CANN，全部是继承读数）

| 格 | 预期 | 依据 |
|---|---|---|
| c3 | **≈ 67.5 µs**（T10 同实现同读数） | `v2063`/`v2069` 本机 + T10 判题 |
| c4/c5 | T10 同档（`haloG=false` 已含），不再叠加 v2066 的光环 | T9/T10 判题 |
| **c6** | **首次进 CSR kW 档**，目标 `k=9..31` 形状 | `v2066` 30 用例门禁（本机 40 线程） |
| c1/c7/c8 | **回到 T8 读数**（撤掉 v2068 的 +0.27/+0.31/+0.49） | T10 判题负结果 |

**预登记判据（发炮后逐条核，任一不中即回滚）**
1. `8/8 Pass`（题面契约：first-K 扫描序、未命中 `(-1,-1)`、`out` int64、空 batch、`r=0` 段）。
2. **c1 / c7 / c8 三格必须 ≤ T8 同夜重交读数**（即撤掉 v2068 的收益应回到 0 而不是负值）；
   若任一格比 T8 慢 > 0.15 µs ⇒ 视为"拼装税"，回滚到 `v2069-t10-combo`。
3. **c3 ≤ 68.5 µs**（T10 的 67.501 + 1.5% 容差）；`> 72 µs` ⇒ P1 区域拼装出错。
4. **c6 < 467.9 µs**（`v940` 基线）；`≥ 467.9` ⇒ kW 档没接管或接管后更慢，单独回滚 P3。
5. c4/c5 **不得慢于 T10 同夜读数 + 1%**。

---

## 5. 本地证据（全部可复跑；本机无 NPU ⇒ **只证语义，不证性能**）

| 门 | 命令 | 结果 |
|---|---|---|
| 拼装自检 | `python -X utf8 -B build/v2071_gate/make_combo.py` | 全部断言通过；4 文件 273 789 B / CRLF 0 |
| ① 发炮前静态体检 | `python -X utf8 -B build/_prefire_check.py ops/radius/v2071-c6-c3-base` | 见 §6 |
| ② 30 用例 CSR+kW（40 线程） | `python -X utf8 -B build/v2071_gate/gate_v2071_csr.py` | 见 §6 |
| ③ 26 用例 c3 fp16（40 线程） | `python -X utf8 -B build/v2071_gate/gate_v2071_c3.py` | 见 §6 |
| ④ 清白性复核 | `python -X utf8 -B build/v2071_gate/verify_v2071_clean.py` | 见 §6 |

---

## 6. 门禁结论

**四门全绿（2026-11-30 跑）。本机无 NPU/CANN ⇒ 下面每一条都只证语义，不证性能。**

### 6.1 ① 发炮前静态体检

```
python -X utf8 -B build/_prefire_check.py ops/radius/v2071-c6-c3-base
[WARN] v2071-c6-c3-base (0 err / 0 warn)  ← 无 --parent，只体检
RESULT: PASS
```

`[WARN]` 前缀是"没给 `--parent`"的自述标记，不是问题项。同一条命令的硬指标：**4 文件 273 789 B < 399 360 B**、
**CRLF = 0**、`workspace_bytes` 严格 = 0。
另有带父包的内部跑法（门 ② 的 `[1/3] prefire`）：`--parent=ops/radius/v2058-t8-halo2d-ycast` ⇒ 新增/改动
**389 行**、**0 err / 14 warn**；14 条 warn 全是 `B2 新增 flag V_S(0) / V_MTE3(0)` 的 id 提示（继承自 P1 的
v2063 区域，v2063 自身同有），`rc` 仍为 0，不阻塞。

### 6.2 ② 30 用例 CSR + kW（40 线程真同步 A/B）

```
python -X utf8 -B build/v2071_gate/gate_v2071_csr.py     # log: build/v2071_gate/_gate_csr.log
RESULT: PASS (30 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)
```

| 判据 | 实测 |
|---|---|
| 逐字节 A==B | **30 / 30** `A==B: True` |
| 全核 ok | **23** 例 `ok=40/40`（`Σnq == m` 全对） |
| 预期 fail-closed | **7** 例 `ok=0/40`：`r0-allminus`、`degenerate-bigr`、`k2048-d3-degrade`、`kW-k31-dense-r2`、`kW-k7-nofit`、`kW-k9-nofit`、`kW-k25-nofit`（与 v2066 基线逐例一致） |
| kW 档 | 8 例命中，**全部 `pfx=80`**；4 例预算不足的 `pfx=0` 且 `ok=0/40`（fail-closed 到 `RadiusUbDirect`） |
| `haloG=false` 生效 | 光环探针 `id5 命中格数`：`c4-real 0 / c4-ign 0 / c4-pool(超密) 0 / c4-r005 0 / c4-gp1360 0` ⇒ `T9_HALO_PATCHES` 三条补丁把"`H1..H5` 必须非零"的旧断言翻成"必须全零"，五探针全零 = 非光环布局真跑 |
| 向量前缀和 | `PREFIX UNIT: 160 组 ... bad=0` |

> ⚠️ 这个门**必须**打 `T9_HALO_PATCHES`（已从 `build/v2067_gate/gate_v2067.py` L122–136 逐字搬进
> `make_gates.py`）。原因见 §2-P3-a：`haloG = false` 之后 v2056 原版门禁的 `H1..H5 != 0` 断言会**假性失败**。

### 6.3 ③ 26 用例 c3 fp16（40 线程真同步 A/B）

```
python -X utf8 -B build/v2071_gate/gate_v2071_c3.py      # log: build/v2071_gate/_gate_c3.log
RESULT: PASS  （v2071 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）
```

| 判据 | 实测 |
|---|---|
| 用例数 | v2071 段（log L2–L59）**26 / 26 PASS** |
| 新分支真执行 | `C3POOL cores=40/40` 于 **9 例**：`judge-c3-f16-k8`、`c3-k8-h37-n18432`、`c3-k16-h58-n18432`、`c3-k24-fill-n20480`、`c3-k32-fill-n20480`、`c3-k32-dense-n18432`、`c3-lat-k16-r200`、`c3-lat-k32-r199`、`c3-lat-k8-r0126` |
| 池插入量 | `inserts` = `12000 / 6400 / 12800 / 24552 / 32736 / 25600 / 16384 / 32768 / 8192`，`maxpos` = `8 / 8 / 15 / 24 / 32 / 32 / 16 / 32 / 8` —— **与 `v2063-c3-fast` 自己的门禁读数逐例同值** |
| 与基线逐字节 | 比对 **52 个 dump，不一致 0 个**（c3 全程仍走 `RadiusTile4Scan`，P3/CSR 碰不到它：c3 的 `n ≈ 1.6e4~2.0e4 > csr_shaped` 的 `n<=8192` 且 `k=8` 时 `k<32`） |
| fp16 臂真跑 | 18 例达到 40/40 核且 `g_h16_cmp > 0`（每核都有 ⇒ 不是"门绿了但分支没跑"） |

> ⚠️ **读日志的坑（我自己踩过）**：这份 log 有**两段**——L2 起是 `v2071`，**L61 起是同一次跑里的 `v2058` 基线段**。
> 基线没有命中池，所以基线段的 `C3POOL cores=0/40` 是**正常**的。只看 `Get-Content` 尾部会得到"池没跑"的反向结论。

### 6.4 ④ 清白性复核（30 条断言 A–F）

```
python -X utf8 -B build/v2071_gate/verify_v2071_clean.py  # log: build/v2071_gate/_verify_clean.log
RESULT: PASS （v2071-c6-c3-base 清白：SmallDirect/UbDirect 逐字节同 T8、host 带 c6 分支且 cap=20、haloG=false、kW 三件套齐、4-file < 399360 B、CRLF 0）
```

| 组 | 断言 | 实测 |
|---|---|---|
| A | `RadiusSmallDirect` 去注释后 == `v2058`；无 `tmpB`；`GatherMask` 计数同 | 逐字节相同，`10 == 10` |
| B | `RadiusUbDirect` 去注释后 == `v2058`；无 `Sort32`/`RadiusSortBatch`/`RadiusSort512`/`RadiusMrg4` | 相同，四个符号 0 次 |
| C | host md5 `44e286f743`；`int32_t cap = wide_axis ? block_dim : 20;` 在；无 `cap = 8` / `bd8`；c6 两处判据齐 | 全部命中 |
| D | `bool haloG = false;` == 1，`bool haloG = (DD == 2)` == 0 | 1 / 0 |
| E | kW 三件套 + 兜底门 + Process 预试 | `const bool kW = ((a.k & 7) != 0);`、`const int32_t rst = kW ? ...`、`const uint64_t stOff = o; if (kW) { o += stB; }`、`gST.SetGlobalBuffer`、`if (off == 0 && (kk & 7) != 0)`、`if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2)))` 全在 |
| F | 4-file < 399 360 B、CRLF 0、`RadiusSortBatch` 全局 0、`FPGATE_LAND` == 1、两个哨兵各 1、六个符号齐 | `19 091 + 1 562 + 3 430 + 249 706 = 273 789 B` |

**另有一条独立的拼接完备性读数**（`_t11_t4.py` 口径）：`RadiusTile4Scan` 去注释后 **md5 = `1b0a111ebca8`，
20 874 B，与 `v2063-c3-fast` 完全相同**（而 v2058 的是 `ce1c24b3b99e` / 19 775 B）；对 v2063 vs v2058 做
`difflib` 得 **35 个 hunk**，其中 **34 个落在被整体替换的 P1 窗口内**，第 35 个是 `[v809]` shim 前移（由
`make_combo.py` 的 A_P1_SHIM/A_P1_STUB 单独搬运）⇒ **P1 无遗漏**。

### 6.5 这四门查不到什么（判题前必须记住）

1. **没有一次真机读数** ⇒ 本包对 c1/c3/c4/c5/c6/c7/c8 的耗时收益全部是**继承读数 + `[UNVERIFIED]`**（§4）。
2. 门 ②③ 是 **40 线程模拟 40 核**（`bn=40` + `bid/q0/q1` 手切），不是 40 个真 AIV ⇒ 只覆盖"每核工作量/分区"
   这条线，**不覆盖**核启动开销、`t0(40)`、UB 真实预算、DMA 时序。
3. hostsim 不实现 §4 第 7 条的 **AICore 禁 `unsigned↔浮点` 强转**，也不实现 **32 B 写粒度/对齐**规则
   ⇒ 这两类真机杀手本地**必然全绿**（本包没有新增 `(float)(无符号表达式)`，也没有新增 `Duplicate`/向量写）。
4. `tiling_key_*.h` 对本地门禁**零校验力**（`ASCENDC_TPL_*` 是吞参数宏）；本包该文件逐字节取自 v2058，未动。
