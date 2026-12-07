# v2350-qvs4 —— 查询维铺进向量宽度（**未落地：卡在 32 B 对齐，见 [BLOCKED.md](BLOCKED.md)**）

> **本包当前 `op_kernel/radius.cpp` 等四个文件与血统包 `v2335-us4-fma` 逐字节相同（md5 全同）。**
> ⇒ **它不是候选包，禁止发炮**（零信息）。本文件的价值是：① 交付一套新的 V→S 机制计数器
> （`build/qvs4_count_check.py`，已跑出改前读数）；② 把"为什么这一炮没写成"钉成可复算的事实。
> **`sid: 未发`**（这一炮从未提交平台）。

---

## 1. 血统与四文件指纹

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 340492 | `6c4387b2b496c7750af718932ce9b9d9` |
| `op_host/radius.cpp` | 22801 | `3a9117f4cbec71b55c9dc38203abcd38` |
| `op_kernel/radius_tiling.h` | 1562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3430 | `afada4ae46bf3485043760dd0bd40bde` |

血统包 = `ops/radius/v2335-us4-fma/`（现行最高均分 38.83）。整目录复制后**一个字节都没改**：
`python -c "import difflib; ..."` 对四个文件做逐行 `unified_diff`，`+`/`-` 行数 **0/0**。
（复制命令：`Copy-Item -Recurse -Force ops\radius\v2335-us4-fma\* ops\radius\v2350-qvs4\`；复制后逐文件复核 md5 全部相同。）

---

## 2. 唯一变量（**计划中的**；未落地）

- 文件：`op_kernel/radius.cpp`，函数 `RadiusSmallDirect`（L2302–3489）
- 计划改动点：`!segA` 分支的压实段 **L2662–L2701**（`batchMask` / 每查询 `GatherMask` / 每查询 `Adds`）
  ＋ 批宽常量 **L2435**（`as = ceil256(al)` → `as = al`）＋ **L2584**（`Tb = min(4, 4096/as)` → `T = min(32, 4096/as)`）
- 计划形态（**纸上方案，未写进 kernel**）：
  ```
  // 改前（每查询一次 GatherMask ⇒ 真机每查询一次 V→S）
  for t: Duplicate(tmpf[t*asw], -1, kk8);
  for t: GatherMask(tmpf[t*asw], ixf, mk8U[t*asw/32], true, nvu, {1,1,0,0}, selv);
  for t: Adds(cS[(q0+t)*kk8], tmpf[t*asw], 0.0f, kk8);

  // 改后（每批一次 GatherMask，命中表全局升序，再逐查询切段）
  CompareScalar(mk8, d2, a.r2, CMPMODE::LE, tl);
  Adds(tmpf, ixb, 0.0f, tl);                        // 恒等表 0..tl-1
  GatherMask(tmpf, tmpf, mk8U, true, tl, {1,1,0,0}, selv);   // 一次，全局升序
  H = selv; cur = 0;
  for t:
      lo = lower_bound(tmpf[cur..H), (t+1)*as);     // 二分，标量读 tmpf
      cnt = min(lo - cur, kk8);
      Adds(cS[(q0+t)*kk8], tmpf[cur], -(float)(int32_t)(t*as), cnt);   // ← 死在这里
      cur = lo;
  ```
  **致死点**：`tmpf[cur]` 的 `cur` 是逐查询命中累计数，**不是 8 的倍数** ⇒ 向量 op 的源基址
  不是 32 B 对齐；而 `cS[(q0+t)*kk8]` 是 32 B 对齐的。见 [BLOCKED.md](BLOCKED.md) §2。

---

## 3. `T` 分档表（设计值，`T·al ≤ 4096`；`al = ceil64(n)`，`as` 取 `al` 后无查询间空档）

| 格 | 估计 `n` | `al` | `T = min(32, 4096/al)` | 每核 `nq` | 改前 V→S/核 | 改后（设计）V→S/核 |
|---|---|---|---|---|---|---|
| c1 | 237 | 256 | 16 | ≈3.75 | 3.75 | 1 |
| c7 | 465 | 512 | 8 | ≈3.85 | 3.85 | 1 |
| c8 | 114 | 128 | 32 | ≈4.15（实测 83/20） | 4.15 | 1 |
| c2 | 114 | 128 | 32 | ≈2.1 | **0**（不进 `RadiusSmallDirect`，见 §4） | 0 |

> ⚠️ 上表"改前 V→S/核"里的 c1/c7/c8 是**用 `GatherMask` 次数实测的**（本机 shim，见 §4），
> 不是假设：真机上 `GatherMask` 带 `rsvdCnt` 出参 ⇒ 每次一次 V→S 往返。

---

## 4. 改前读数（**真跑**，本机 shim，入口 `radius()`，判题拓扑 bn=20 / ms bn=40）

仪器：`build/qvs4_count_check.py v2335-us4-fma`（新建脚本，非门禁）。口径见脚本头部：
`gmsk = GatherMask 次数`、`get = 标量 UB 读`、`sf/wait = 全部 SetFlag/WaitFlag`、`vec = 向量调用数`。

| 场景 | 形状 (n,m,d,k,bx,by,fp16) | bn | **gmsk** | **每核 gmsk** | get | sf | wait | vec |
|---|---|---|---|---|---|---|---|---|
| c1like | 237,75,3,32,1,1,f32 | 20 | **75** | **3.75** | 125265 | 120 | 120 | 905 |
| c7like | 465,77,3,32,1,1,f16 | 20 | **77** | **3.85** | 246871 | 120 | 120 | 959 |
| c8like | 114,43,2,32,1,2,f16 | 20 | **83** | **4.15** | 38854 | 120 | 120 | 578 |
| c2like | 114,42,2,32,2,2,f32 | 20 | **0** | **0** | 240 | 20 | 20 | 0 |
| mslike | 2048,96,2,32,1,1,f32 | 40 | 368 | 9.2 | 7456 | 392 | 392 | 1192 |

**两条结构性事实（本炮唯一新知识，均可复算）**：

1. **c2 不进 `RadiusSmallDirect`**：`gmsk = 0`、`vec = 0`，全部 240 次标量读来自**另一条臂**。
   机制：`seg = (bx>1)||(by>1)`（L5725），而 `RadiusSmallDirect` 的门是
   `if (!((!a.seg) || (a.bx == 1) || segA) || ...) return false;`（L2330），`segA=false`（L2327）
   ⇒ `bx>1` 的多批查询**永远**被这道门弹回。⇒ **任务书里"c2 也吃这个收益"的前提是错的**：
   改 `RadiusSmallDirect` 对 c2 的读数是 **0 影响**，要改 c2 必须去 `RadiusRunSegVec` / 网格臂。
2. **c8 的 `gmsk = 83 > m = 43`**：说明本核对 `bx==1 ∧ by>1` 的查询**调了不止一次** `RadiusSmallDirect`
   （或一次调用里走了两段），每核 4.15 次而不是 `m/bn ≈ 2.15` 次。
   ⇒ 若要打 c8，先查清这 2 倍从哪来（可能是 `Process` 的段循环把同一 `qs` 区间喂了两遍）。
   **这条与"每核每查询一次 V→S"的模型直接冲突**：c8 的 1402 cycle/查询可能不是"一条查询一次"。

---

## 5. 预登记判据（只做反证；本炮未发，判据留给下一位接手者）

1. 每核 `gmsk` 必须从 `nq` 降到 `ceil(nq/T)`（`build/qvs4_count_check.py` 的 `gmsk / bn` 行）；降不下来 ⇒ 机制没铺开，不许交付。
2. 任何 µs 格判题读数变化 **> 0.5 µs** ⇒ 越界或 bug（`AGENTS §0.6` 重复性：c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05）。
3. 任一台 WA / RE / CE ⇒ 判死（本炮的 32 B 源基址就是最可能的 RE 来源）。
4. ms 四格（c3/c4/c5/c6）必须**逐位不动**：本改动若只活在 `RadiusSmallDirect` 里，`SMALL_US=false`
   的 TU 不实例化该函数体 ⇒ 结构性保证；用 `mslike` 场景的 `vec/sf/wait/gmsk/outsum` 五项全等做证据。
5. 若 `gmsk` 真降了而四格 µs 全 **≈0 变化** ⇒ 有效负结果："GatherMask 的 V→S 不是瓶颈"，
   按负结果入账，不许改口径硬报成赢。
6. 期望值（若真机兑现）：`GatherMask` 段按 150–250 cycle/次算，c1 省 2.75 次 ≈ 410–690 cycle/查询链，
   整条机身 985 cycle ⇒ 机身 −17%~−27%，µs 机身 2.1–2.6 → 1.6–2.1 µs。**不到"四格各降 0.9–1.4 µs"**，
   因为 V→S 在 c1 机身里只占 ~20%（任务书估 40–60% 偏乐观）。

---

## 6. 边界自检（只列新增；冻结区一个字节没碰）

新增（允许区）：
- `ops/radius/v2350-qvs4/`（整目录复制自 `v2335-us4-fma`，四个源文件 md5 与血统全同）
- `ops/radius/v2350-qvs4/NOTES.md`（本文件）、`ops/radius/v2350-qvs4/BLOCKED.md`
- `build/qvs4_count_check.py`（新建脚本）

未碰（逐项声明）：`ops/radius/` 所有既有包（含 `v2335-us4-fma`）、`tools/`、`docs/`、`refs/`、`data/`、
`AGENTS.md`、`.secret/`、`build/` 里所有既有脚本与既有目录（含 `build/research/2dtile/shim2dt.h`、
`build/v2202_suite/*`、`build/v2325_us_tu.py`、`build/v1032_pc.py`）。
**未运行任何 `git` 命令；未调用 `tools/cannjudge.py`；未调用 `build/fire_pkg.py`；未发炮。**

---

# 🔴 更正（2026-12-03 22:3x，lead 写）：**§4 第 2 条的 "c8 双喂" 是误读，本包据此推出的收益全部作废**

## 撤回什么

`§4 第 2 条` 原文：「`c8 有 2 倍反常：gmsk=83 而 m=43 ⇒ 每核 4.15 次而非 m/bn≈2.15。bx==1 ∧ by>1 的查询被喂了两遍 RadiusSmallDirect`」。

**读数是对的（`gmsk=83`、`83/20=4.15`），解释是错的。** 由此推出的
「修掉双喂 ⇒ c8 机身减半 ⇒ 6.917 → 5.6~5.9 µs ⇒ 均分 +2.5~+2.9」**整笔作废，不许再引用。**

## 真因（`qvsbuild` 三处实测 + 行号，`ops/radius/v2351-c8by2/BLOCKED.md` §1–§5）

`gmsk = Σnq + 2·bn`，**逐格闭合**：

| 场景 | `bn` | `by` | `Σnq` | `m` | `gmsk` | `gmsk − Σnq` |
|---|---|---|---|---|---|---|
| c8 | 20 | 2 | **43** | 43 | **83** | +40 = 2·20 |
| c8 | 20 | **1** | **43** | 43 | **83** | +40 = 2·20 |
| c8 | 40 | 2 | **43** | 43 | **123** | +80 = 2·40 |
| c8 | 40 | **1** | **43** | 43 | **123** | +80 = 2·40 |
| c1like | 20/40 | 1 | 75 | 75 | **75** | **0** |
| c7like | 20/40 | 1 | 77 | 77 | **77** | **0** |

- **`Σnq == m` 在两档拓扑下都成立**（43 / 75 / 77）⇒ **每条查询恰好被喂一次，没有双喂。**
- **`by=2` 与 `by=1` 连 `outsum` 都逐位相同** ⇒ **`by` 在这条路径上零影响。**
- 机制：`ops/radius/v2335-us4-fma/op_kernel/radius.cpp` **L2519–2531**
  ```
  2519  // ===== [v2006 · 动作 4] 解交错：DD == 2 走 GatherMask，DD == 3 原样保留 Gather =====
  2526  GatherMask(c0.ReinterpretCast<int32_t>(), rawI, pmsk..., true, nacnt, {1,1,0,0}, rsv);
  2529  GatherMask(c1.ReinterpretCast<int32_t>(), rawI, pmsk[nwtot]..., true, nacnt, {1,1,0,0}, rsv);
  ```
  这**两条是按块发生的解交织**，固定 2 条、与查询数无关。**D=3 做同一件事用的是 `Gather`（L2554–2555），不计入 `gmsk` 口径**
  ⇒ 同样的每核 2 次成本在 c1/c7 上隐形、只在 c8（`D == 2`）上显形。

## 量级

2 × 84.7 cycle ≈ **170 cycle/核**，20 块整格 ≈ **0.09 µs**，占 c8 的 6.917 µs 的 **1.3 %**，
删干净也只值均分 **≈ +0.02**，**远低于 +0.5 的发炮门槛。这条线关闭。**

## 对 §4 第 1 条的处置

`§4 第 1 条`（「c2 从不进 `RadiusSmallDirect`」）**仍然成立，保留**。lead 已独立用源码复核：

```
L5725  args_.seg = (td.bx > 1u) || (td.by > 1u);
L2327  const bool segA = false;    // [v2323]
L2330  if (!((!a.seg) || (a.bx == 1) || segA) || n < 64 || n > 2048 || ...) return false;
```

c2 是 `bx > 1` ⇒ `a.seg == true`、`a.bx == 1` 为假、`segA == false` ⇒ **门必然失败，c2 从不进薄路径**（`qvsbuild` 的 `CALL rr` 60 次全部 `r=0` 也印证了这一点）。
c8 是 `bx == 1 ∧ by > 1` ⇒ `a.bx == 1` 为真 ⇒ **门放行，c8 确实进薄路径。**

## ⇒ 唯一还站得住的结论

`§4` 那两条里，**第 1 条（c2 不进薄路径）成立，第 2 条（c8 双喂）作废。**
本包对 `qvs` 族的死刑判决（32 B 对齐死结，见 `BLOCKED.md`）**不受此更正影响**，独立成立。
