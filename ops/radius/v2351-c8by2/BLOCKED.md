# v2351-c8by2 —— 判决：**c8 双喂不存在**（负结果包，无 kernel 改动，禁止发炮）

> 任务来源：`lead` 2026-12-03 22:2x 派工 "追 `v2350-qvs4/NOTES.md` §4 第 2 条的 c8 双喂"。
> 本目录**只有这份 BLOCKED.md**：第一步（钉死 2×）就证伪了前提，按派工纪律"立刻停手、不许硬改"。
> **`op_kernel/radius.cpp`、`op_host/radius.cpp`、两个头文件都没有生成，也没有从血统包复制** ⇒ 本包**不是候选包，不能发炮**。

---

## 0. 一句话结论

`v2335-us4-fma` 的 c8 形状里，`GatherMask` 次数 = **`Σ每核 nq + 2 × blockDim`**，`Σ每核 nq` 恒等于 `m`。
多出来的 **2 次/块**不是"同一条查询被喂两遍"，而是 **`DD == 2` 的解交织分支本身固定用 2 条 `GatherMask`**
（`radius.cpp` **L2520–L2531**）——`DD == 3` 的 c1/c7 走 `Gather`（不计 `gmsk`），所以只有 c8 看起来"多"。
**没有 bug，没有可捡的收益，`v2351-c8by2` 不该存在。**

---

## 1. 证据①：`by` 对照实验（派工要求的第一步 1）

同一仪器、只把 `by` 从 2 改成 1，其余（`n=114, m=43, d=2, k=32, fp16=1, bx=1, r=2.0`）逐字不动：

| 场景 | bn | by | seam 调用数 | **Σnq** | m | 每核 nq 分布 | **gmsk** | gmsk − Σnq | get |
|---|---|---|---|---|---|---|---|---|---|
| c8by2 | 20 | **2** | 20 | **43** | 43 | 17 核×2 + 3 核×3 | **83** | +40 = 2·20 | 38854 |
| c8by1 | 20 | **1** | 20 | **43** | 43 | 17 核×2 + 3 核×3 | **83** | +40 = 2·20 | 38854 |
| c8by2 | 40 | **2** | 40 | **43** | 43 | 37 核×1 + 3 核×2 | **123** | +80 = 2·40 | 39094 |
| c8by1 | 40 | **1** | 40 | **43** | 43 | 37 核×1 + 3 核×2 | **123** | +80 = 2·40 | 39094 |

- **`by=1` 的 `gmsk` 同样是 83 / 123** ⇒ 派工预登记的"若 `by=1` 也是 83 ⇒ 不是双喂"**命中**。
- `by=2` 与 `by=1` 连 `outsum` 都逐位相同（`fa2b44119870a50e` @bn20 / `dce869e6bbfafc9e` @bn40）
  ⇒ `by` 在这条路径里既不增加工作量、也不改输出（与"first-K 按扫描序扫全部 m"一致）。

对照格（同仪器、同两档拓扑，用来证明"1 次 `GatherMask`/查询"这个基线是对的）：

| 场景 | D | bn | Σnq | m | 每核 nq 分布 | gmsk | gmsk − Σnq |
|---|---|---|---|---|---|---|---|
| c1like (n=237,m=75) | 3 | 20 | 75 | 75 | 5×3 + 15×4 | **75** | **0** |
| c1like | 3 | 40 | 75 | 75 | 5×1 + 35×2 | **75** | **0** |
| c7like (n=465,m=77, fp16) | 3 | 20 | 77 | 77 | 3×3 + 17×4 | **77** | **0** |
| c7like | 3 | 40 | 77 | 77 | 3×1 + 37×2 | **77** | **0** |
| c2like (n=114,m=42, bx=2) | 2 | 20 | 42 | 42 | 18×2 + 2×3 | **0** | 0（入口闸拒，见 §4） |
| c2like | 2 | 40 | 42 | 42 | 38×1 + 2×2 | **0** | 0 |

⇒ c1/c7 的 `gmsk` 恰等于 `Σnq`＝`m`；c8 的差额**只随 `blockDim` 走**（2·bn），**不随 `m`/`nq` 走**。
这就是"每块固定 2 次"的指纹，不是"每查询多一次"。

---

## 2. 证据②：`Σnq == m`（派工要求的第一步 3）

`Σnq` 是**从 kernel 自己的除法式子**里读出来的，不是从 `GatherMask` 反推：
`radius.cpp` **L6010–L6011**（`tail`，全局入口 `radius()` 的薄路径）：

```cpp
int64_t q0 = (int64_t)((fm32 * bd32) / bn32);
int64_t q1 = (int64_t)((fm32 * (bd32 + 1)) / bn32);
```

仪器在 L6059 `bool hit = false;` 之后与 L6067 `if (hit) {` 之前各插一行 `printf`（只改**仪器生成的 TU**，kernel 文件零改动），
把每核 `(bid, bn, q0, q1, fm, nq, by)` 打出来。实测：

- c8 两档：`Σnq = 43 = m`，`Σ(每核调用数) = bn = 20/40`（每核**恰好一次** `RadiusSmallDirect`）；
- c1/c7/c2 两档：`Σnq = 75 / 77 / 42 = m`，同样每核一次。
- `CALLR seam ... hit=1` 240 次（c1/c7/c8 全部 4×2 档 = 240 次）⇒ 命中的调用**都兑现并 `return`**，没有"失败后让 Process 重跑"。
- `CALL rr`（`RadiusRunRange` L3497 的接缝调用）60 次 = **c2 的 20+40**，全部 `r=0`（被拒）⇒ c2 一次 `GatherMask` 都不做，符合 `v2350-qvs4` 已测的 `gmsk=0`。

⇒ **"同一条查询进两次"在入口层、在每核分区层、在接缝层都不存在**（三处都实测过）。

---

## 3. 证据③：机制定位（文件 + 行号 + 原文）

`ops/radius/v2335-us4-fma/op_kernel/radius.cpp` **L2519–L2531**（`RadiusSmallDirect` 体内，`L2302` 起）：

```cpp
2519    //   ===== [v2006 · 动作 4] 解交错：`DD == 2` 走 `GatherMask`，`DD == 3` **原样保留 `Gather`** =====
2520    if constexpr (DD == 2) {
2521        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2
2524        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
2525        uint64_t rsv = 0;
2526        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
2527                   true, nacnt, {1, 1, 0, 0}, rsv);
2528        PipeBarrier<PIPE_V>();
2529        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
2530                   true, nacnt, {1, 1, 0, 0}, rsv);
2531        PipeBarrier<PIPE_V>();
```

**为什么同一条查询"看起来"进了两次**（一句话机制）：
> 这两条 `GatherMask` 是**解交织（de-interleave）**——把交错存进来的 `x/y` 两个坐标分量拆成 `c0`/`c1`
> 两个各自连续的向量，**按"块"发生一次（2 条）**，与查询数无关；而 `DD == 3` 用 `Gather(c0,...)/Gather(c1,...)`
> （L2554–L2555）做同一件事，**`Gather` 不计入 `gmsk` 口径**（`build/research/2dtile/shim2dt.h` L13–14 的计数口径：
> `vec` 不含 `Gather/GatherMask`，`gmsk` 只数 `GatherMask`）。
> ⇒ 同一个"每核 2 次"的固定开销，D=3 的 c1/c7 隐形、D=2 的 c8 显形，被我误读成"每查询多一次"。

数值闭合（这是最强的自洽证据）：
`gmsk = Σnq + 2·bn`：`43 + 2·20 = 83` ✔、`43 + 2·40 = 123` ✔、c1 `75 + 0 = 75` ✔、c7 `77 + 0 = 77` ✔。

**量级**：2 次 `GatherMask`/核 ≈ `2 × 84.7 cycle ≈ 170 cycle`（用 lead 今晚 `v2346-vsprice` 实测的
"一次 V→S ≈ 84.7 cycle"，`12.05 µs × 1.8 GHz / 256`）⇒ 判题拓扑 20 块下的整格代价 **≈ 0.09 µs**，
在 c8 的 `6.917 µs` 里占 **1.3%**。**就算把它删干净，c8 也只从 6.917 掉到约 6.83 µs，均分 +0.02。**
按 `AGENTS §0.6`"预期增益 > +0.5 才发"，这条线**连发炮门槛的 1/25 都不到**。

---

## 4. 附带查清的两件事（都不是 bug，但值得进台账）

1. **c2 的入口行为**：`v2335` 的 c2（`bx=2, by=2`）**会**进薄路径入口（`CALL seam` 20/40 次，`Σnq = 42 = m`），
   在 `radius.cpp` **L2330** 的闸被拒（`segA = false` @ **L2327** 使 `!((!a.seg) || (a.bx == 1) || segA)` 为假），
   然后回落到 `Process()` → `RadiusRunRange` L3497 的接缝调用**再被拒一次**（`CALL rr ... r=0`，60 次）。
   ⇒ c2 是**两次被拒**，不是"进了两次工作"。这与 `v2350-qvs4` 已记录的 `c2like gmsk=0` 完全一致。
2. **`by` 对本路径零影响**：`by=2` 与 `by=1` 的 `outsum` 逐位相同、计数器逐位相同（见 §1 表）。
   ⇒ 凡以"`by>1` 会让 c8 多做一遍"为前提取收益的设计，**前提是假的**。

---

## 5. 由此作废的旧断言（**必须按这条改口径**）

| 旧断言 | 出处 | 判决 |
|---|---|---|
| "c8 `gmsk=83` 而 `m=43` ⇒ 每核 4.15 次 ⇒ `bx==1 ∧ by>1` 的查询被喂了两遍 `RadiusSmallDirect`" | `ops/radius/v2350-qvs4/NOTES.md` §4 第 2 条 | **读数对、解释错**。83 是 `43 + 2·20`，多出的 40 是 D=2 解交织的 2 条/块 × 20 块。**"双喂"不存在**。 |
| "若真是双喂，修掉机身减半 ⇒ c8 6.917 → 5.6–5.9 µs ⇒ 均分 +2.5~+2.9" | `lead` 22:2x 派工里的账 | **整笔作废**：前提不存在。c8 的 `1402 cycle/查询` 是**真实的逐查询成本**，不是重复计算。 |
| "c8 是 `qvs` 族的一个受益格（每查询一次 V→S）" | `v2350-qvs4/NOTES.md` §4 | 部分保留：c8 确实每查询一次 `GatherMask` 压实（`Σnq = m` ⇒ 43 次），**但另加每核 2 次解交织**。按 lead 今晚实测的 84.7 cycle/次、`T` 铺开最多省 43−⌈43/20⌉≈2 次/核，**收益仍 < 发炮门槛**——与 "qvs 族判死" 的结论方向一致，不冲突。 |

> ⚠️ 我**没有**去改 `ops/radius/v2350-qvs4/NOTES.md`（lead 明令"留在那儿当死路证据，不要改"）。
> 口径更正只写在本文件里。**下一位引用那两行的人请以本文件 §5 为准。**

---

## 6. 跑过 / 没跑（**不编造读数**）

| 项 | 状态 | 读数 |
|---|---|---|
| 双喂对照实验（同仪器 `by=2` vs `by=1`，bn=20/40） | **已跑** | §1 表（全部实测） |
| `Σnq == m` 校验（seam 探针，逐核） | **已跑** | §2（43/43，两档拓扑都对） |
| 每核调用数与 `hit` 分布（240 次 hit=1 / 60 次 hit=0） | **已跑** | §2 |
| 机制定位（`DD == 2` 的 2 条 `GatherMask`） | **已跑**（`grep` + 逐行原文） | §3，L2519–L2531 |
| `run_suite.py` / `v2325_us_tu.py` / `v1032_pc.py` | **未跑（无意义）** | 本包**没有生成 kernel**，跑了也是"旧路比旧路"；`v1032_pc.py` 对本文脉编不过（基线同样失败，已知） |
| 真机 µs / 判题机读数 | **未跑（禁用）** | 发炮只有 lead 能做；本 shift 一次提交都没做，`sid: 未发` |
| `mslike` 的 `gmsk=368` | 记录但**未解释** | ms 臂（`SMALL_US=false`）不走 `RadiusSmallDirect`，那 368 次不在本次范围；不作为任何结论 |

仪器（本 shift 新建，非门禁）：`build/c8by2_count_check.py`（从 `build/qvs4_count_check.py` 派生，逐核计数 + seam/接缝探针）、
`build/_mk_c8by2_probe.py`、`build/_mk_c8by2_probe2.py`（一次性生成器，给仪器打补丁）。
跑法：`python -X utf8 -B build\c8by2_count_check.py v2335-us4-fma`，末行 `RESULT: RAN OK`。

---

## 7. 边界自检

- **新建**（只有这四个，全部在允许区）：`ops/radius/v2351-c8by2/BLOCKED.md`、`build/c8by2_count_check.py`、
  `build/_mk_c8by2_probe.py`、`build/_mk_c8by2_probe2.py`。
- **没有创建** `ops/radius/v2351-c8by2/op_kernel/`、`op_host/`：**本包不可发炮**，因为没有任何 kernel 改动可发。
- **既有文件零改动**：所有 `ops/radius/vNNN-*/`（含 `v2335-us4-fma`、`v2350-qvs4`）、`tools/`、`docs/`、`refs/`、
  `data/`、`AGENTS.md`、`.secret/`、既有 `build/*` 脚本，**一个字节都没动**。
  （探针只插在**仪器生成的临时 TU** 里，`radius.cpp` 源文件从未被写入。）
- **无 `git` 任何写操作**；**未调 `tools\cannjudge.py`、未调 `build\fire_pkg.py`、未发炮** —— `sid: 未发`。
- 编码：本文件 `\r\n` = 0、无 BOM、无 U+FFFD、无控制字符（生成后体检，见回给 lead 的读数）。
