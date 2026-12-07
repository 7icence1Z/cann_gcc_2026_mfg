# v2287-c5-twolvl —— c5 两级网格自治臂（**骨架锚点，0 变量，未实现，禁止发炮**）

## 0. 血统与状态
- 血统：`v2265-c5-postS-ign` **整目录逐字节复制**（`op_kernel/radius.cpp` md5 `94fe62d95b3e52eb`… 见下）。
- **本包当前与血统逐字节相同**（唯一例外是本文件）。**新臂一行未写** ⇒ 不得发炮、不得记台账。
- 存在的唯一理由：把**插入点、门控式、可复用件、施工图**全部钉死在一个已 gate-green 的锚点上，
  避免下一位实现者重新侦察（侦察成本已经是本会话的绝大部分）。
- 4 个提交文件字节：kernel `343 185` / host `22 801` / `radius_tiling.h` `1 562` / `tiling_key_radius.h` `3 430`
  ⇒ **合计 `370 978 B`**，红线 `< 389 000` ⇒ **余量 `18 022 B`**。`CRLF=0`（五个文件全部）。

## 1. 门控（已与 lead 对齐，只吃 c5）
```
DD == 3 && FP16 && !a.seg && !kW && !haloG && a.n <= 65536 && a.k <= 64
```
- `RadiusGlobalCSR` 入口（L4187）已强制 `!a.seg && a.bn == 40 && 0 <= bid < 40` ⇒
  **c1/c2/c7/c8（`bn=20`）根本进不来**，c3/c6（`D=2`）被 `DD==3` 挡，c4（`D=2`）同挡。
- c7 也是 `D=3 ∧ FP16`，但它 `bn=20` ⇒ 被 L4187 挡掉（**这条务必在真机上用插桩复核一次**）。
- 落点：**L4483 `if (bad) { return false; }` 之后**。

## 2. 插入点处**已经算好且可直接用**的量（全部是 40 核一致的全局量）
| 量 | 出处 | 说明 |
|---|---|---|
| `gmn[3] gmx[3]` | L4450–4462 | **全局** bbox：从 `gBB`（40 行 × 8 float）归约而来，空核行靠 `lo > hi` 哨兵跳过 |
| `cs[3]` `iv[3]` `gn[3]` | L4464–4477 | 格边长（已 `>= a.r`）、倒数、每轴格数（`<= G=12`） |
| `gx gy gz` | L4484 | D=3 时 `gz` 是真值 |
| `useHalo` | L4486 | c5 恒 `false`（`haloG` 是 `const false`） |
| `syncAll #1` / `#1b` | L4446 / L4482 | **已过** ⇒ 新臂**不需要任何新 `syncAll`** |

⇒ 新臂的粗盒划分直接用 `gmn/gmx`：`4×5×2` 分轴切分，`boxId = bid`，盒界 = `gmn + (gmx-gmn)*k/div`。

## 3. 三个可直接复用的既有件（本轮逐一核过）
1. **`RadiusCsrLoadPts<DD,FP16>(raw, halves, a.x, st, len)`（L3905）** —— 按点偏移 `st` 连续读 `len` 个点，
   同时产出 **float 交错面 `raw` 和 half 面 `halves`**，fp16↔fp32 转换在内部做完。
   **全量扫描（`a.x/a.y/a.z` 各 60 000 点）直接用它分块搬**，不用自己写转换。
   （L4143 注释另记：该函数的 c5 半精度臂用的就是**非 32 B 对齐的点偏移**，真机跑过 ⇒ 读侧可放心用。）
2. **`kk8 = rst = roundup8(k)`（L4227）**，c5 `k=64 ⇒ kk8 = kk = 64`、`kW=false` ⇒ 行写无填充槽。
3. **行落盘式**：`Cast(u.row64, u.row32, CAST_NONE, nb*kk8)` → `DataCopyPad(gO0[(q)*kk], u.row64, {1, nb*kk8*8, …})`（L5681-5687）；
   `o0`=out 第 0 行、`o1`=out 第 1 行（`a.o1`）。**新臂的命中写回应逐字复用这段**，别自己拼 int64 行。

## 4. 施工图（S-A / S-B / S-C，每步单独过门；任一步红就停）
- **S-A｜语义段（先不求快）**
  1. 全量查询筛选：**查询集就是 `a.y`**（`x`=点集、`y`=查询集，`RadiusCoreArgs` 只有这两个指针；
     现成范式 = L4549 / L4837 的 `RadiusCsrLoadPts<DD,FP16>(u.raw, u.halves, a.y, st, len)`），读 `m=5120` 三条面，
     出盒号 → 保留**本盒**的 ~128 条 ⇒ 压实进 UB 三个面 + 一个 float 下标面（下标用 `RadiusSortTabs` 的 float 倍长坡道 + `Adds`，**不要 Cast int→float**）。
  2. 全量点筛选：`st` 从 0 到 `n` 按 `pblk` 分块 `RadiusCsrLoadPts` → 盒测（`gmn/gmx + r` halo）→ `GatherMask` 压实 4 面（x/y/z/j）。
  3. 微格落位：**先写标量版**（每点 2 次 UB 标量访问：`cCnt[cid]++` / `cOfs[cid]++` 放置），
     `3 100 点 × 2 × 7.4 cyc ≈ 25 µs`（**明知慢，只为先拿到 100 % 正确的金标**）。
  4. 距离扫描 + 命中收集 + 行写：**逐字复用今天 S5/S6 的结构**（27 邻微格，`CompareScalar` + `GatherMask`）。
  5. **门**：`python -B build/us4_sub5/suite_and.py ops/radius/v2287-c5-twolvl` ⇒ 34/34 + 5/5（c5 真形状 `bn=40`）
     + 插桩 `40/40 ok`、`Σnq == m`、`cntBox` 逐核、金标 100 % 逐字节。
- **S-B｜提速段**：把 §4.3 的标量落位换成 `Sort32+MrgSort`（3 100 键，按微格号，两块 2 048 + 4 路归并），
  再用 `Gather` 把 4 面按排序序重排（4 × 3 100 lane ≈ 0.6 µs）⇒ 落位从 25 µs 降到 ~6 µs。
- **S-C｜标定段**：只调 `cap`（盒内点上限，初值 3 200）与分轴档位 `4×5×2`，不改机制。
- **溢出兜底**：`cntBox > cap` ⇒ **该核在本核内**改用"分段扫全 `n` 点、只为本核 ~128 条查询算"的标量兜底
  （**绝不能在 `syncAll #1b` 之后 `return false` 一部分核**：老路 S2–S5 有 `#2..#5`，会死锁）。

## 5. 为什么本轮没把新臂写完（如实记录，供 lead 判断）
- 本会话的上下文预算已基本用在**侦察 + 三次判定（alt 8B 前缀 / `hrow` 所有权 / 两级网格几何）**上；
  新臂约 400 行、五个互相咬合的阶段（筛选 ×2 → 压实 → 落位 → 27 邻扫描 → 行写），
  按 AGENTS §8.1「只派单函数级任务」与 §5.5「加代码不许留下红包」，**留一个绿色锚点 + 施工图**比留半截代码更值。
- 建议：**开一个干净上下文的 subagent**，brief = 本文件 + [`C5_TWOLVL_PLAN.md`](../../build/us4_sub5/C5_TWOLVL_PLAN.md)（成本账/几何/预登记判据）。
  它不需要重读 kernel，只需要读 §2 的四张表所在的 L4440-4490 与 §3 的三个复用件。

## 5b. 门禁命令（**这条不写清会白跑两轮**）
- ✅ 本族正确的门禁 = **`python -B build/v2202_suite/run_suite.py v2287-c5-twolvl`**
  （它内联 `build/v2202_suite/shim_sort.h`，有 `Sort32`/`MrgSort` 模型）。
- ❌ `python -B build/_suite_vec.py v2287-c5-twolvl` **编译不过**，且**不是本包的错**：
  它只拼 `build/research/2dtile/shim2dt.h`（无排序模型）⇒ 任何用 `MrgSort` 的包（含血统 `v2265`）在它下面必然
  `'MrgSort' was not declared in this scope`。这是 `run_suite.py` 头部 L6-8 自己写明的历史事实。
- ❌ `python -B build/us4_sub5/suite_and.py v2287-c5-twolvl` 也**跑不了**：它把 T91 变体的变异锚点
  `neMsk = true;` 写死了（`AssertionError: 插桩锚点命中 0 次`）⇒ 那个脚本只服务 `v2282-c5-andmask` 那一支，**不是通用门禁**。

## 6. 预登记判据（写在前面，禁止事后改）
- **兑现**：`bn=40` `40/40 ok` ∧ `Σnq == m` ∧ 金标逐字节 ∧ 判题 c5 `≤ 150 µs`（⇒ 均分 ≥ +0.55）。
- **反证**：判题 c5 `≥ 185 µs`（≈ 今天 199 未动）⇒ 40× 读放大没被 L2 吸收，**本族关闭**；
  或 `cntBox > cap` 的核 ≥ 20/40 ⇒ 密度分布假设不成立，改 `cap`/分档或整体退回。
