# v1883-c4probe —— 把 c4 的 `RadiusCellGroup`（含其内部的 `RadiusCellExact`）整段摘掉，只量 `RadiusCellRows` 值多少 µs

**状态：未发（`sid = 未发`）。本包是仪器探针，故意 WA，不与纪录比分数。**
平台在 c4 判 WA 之后会把 c5–c8 全 `Skipped`（`v819` 已证）⇒ **c1/c2/c3 必须 Pass**，c4 的 µs 才是产出。
唯一变量在 `op_kernel/radius.cpp` 的 `RadiusQueryCells<DD,FP16>` 内，判题机 c4 读数 = **`t0(40) + Rows`**。

---

## 0. ⚠️ 先读：`355.8` 这个数**不能**当 `Rows + Group` 用（本包要修正的口径）

`v833-probe-notexact`（`6b05c27d`）的 c4 = **355.797 µs** 曾被当成「入口 + 建候选（Rows+Group）」，
本包下发的指令也按这个口径写成 `Rows + Group = 355.8`。**该口径已被 [`build/ms-gap/REPORT.md`](../../../build/ms-gap/REPORT.md) §2.1 撤回（R1）**，原文：

> 该包 `RadiusCellExact` 顶部 `return 1` ⇒ `u.counts[q]` 恒为 0 ⇒ 走不到真正的写回，
> **却把 `RadiusCellGroup` 末尾的尾槽回填变成"对每条查询填满 `k=64` 槽 × 2 次存"**
> ⇒ `355.797 = 入口 + 建候选 + 探针自造的满额尾槽写回(T)`，**`T ≈ 198 µs`**。

⇒ 同窗口的真账是：`659.090 (v810) = 入口 + 建候选 + Exact`、`585 (v1020 那一窗的父包) = 非Exact(≤97) + Exact`、
**建候选（Rows+Group）≤ 78 µs、点值 51 µs**（`v733` 窗口 A/B：8192→65536 两轮 = −102.5 µs ⇒ 一轮 ≈ 51）。
⇒ **`Exact ≥ 488 µs ≥ 83%`**；`Exact = 551.681 − 355.797 ≈ 196 µs` 是**跨窗口 + 含 T 的差**，不能引用。

**所以本包的作用不是"把 355.8 拆成两半"，而是给出 `Rows` 的第一个干净读数**（它既不跑 `Group`、也不跑尾槽回填，
**零写回**）。§6 给两套口径并列，判据按 ms-gap §2 的 51/78 µs 上界写。

## 1. 落盘指纹

- 血统：`ops/radius/v1791-small-direct-gm`（内核 md5 `849C2E251F4BF0B7F8F81B89C2A31285`，147 817 B，全仓现行最高分包 34.58）。
  **整目录复制，一个字节不改**，只在 `op_kernel/radius.cpp` 里加 16 行（13 行注释 + 3 行代码）。
- 本包内核 md5 `2ADE0B9FFE33B87D0AED044426933E7F`，149 260 B（**+1 443 B**），`\r\n` 计数 **0**（LF-only）。
- `op_host/radius.cpp` / `op_kernel/radius_tiling.h` / `op_kernel/tiling_key_radius.h` 与血统包**逐字节相同**。
- 本地验证脚本：`build/v1883_c4probe/verify_trigger.py`（新建，不改任何既有 `build/` 脚本）。

## 2. 唯一变量（具体到行）

`op_kernel/radius.cpp` **L1847–L1862**（插在 L1846 的 `int size=RadiusCellRows<DD,FP16>(...)` 之后、
L1863 的 `for (int first=0; ...)` 之前）：

```cpp
if constexpr (DD == 2 && !FP16) {
    if (a.n >= 16384 && a.m >= 10000 && a.k >= 64) {
        if (size == -999999) { a.o0[0] = (int64_t)size; }   // 零成本保险，见 §4
        continue;
    }
}
```

**两道门的来历（第二道是本地门禁逼出来的，必须写清）**：

| 条件 | 作用 | 依据 |
|---|---|---|
| `DD == 2 && !FP16` | 排除 c3（fp16）、c5（fp16 + D=3） | `§0.3` 形状表 |
| `n >= 16384` | 排除 c1/c2/c6/c7/c8 | c4 `n ∈ [16384, 24576)`（`v534-nruler`） |
| `m >= 10000` | 排除 c5（`m ≈ 5.1e3`，`v438-pchunk`）与全部 µs 格 | `§0.3` |
| **`k >= 64`** | **排除 `_suite_cells.py` 的 `cells-ign-k16`（`m=n=20000, D=2, fp32, ignSame, k=16`）** | 该用例同时满足前三道门 ⇒ 不加这道，`_suite_cells` / `v1032_pc` 只能 7/8。c4 的 `K≥64` 普查位 = 1（`§0.3`） |

- **没用 `!a.ignSame` 当第二道门**：c4 的 `ignore_same_index` **未测**（`§0.3`），若它恰好为真，`!ignSame` 会让本包**不触发**、
  读数变回 551.7 而被误读；`k >= 64` 与 `ignSame` 正交，风险更小。
- 门是**形状类**判定，不是"只认 c4 的 magic number"：`n/m/k/DD/dtype` 五条都是题面级形状特征，
  与 `v534` 的 `n` 分箱、`v438` 的 `m` 分箱同一套判据 ⇒ 换数据不会失效。

## 3. 为什么它能且只能影响 c4（`AGENTS §9 ⑳`：门禁全跑 `bn=1`，必须另跑 `bn=40`）

进臂路由（父包 L2090–2095）：`!SMALL_US` → `armWorth > 0 && bx==1 && by==1` → `RadiusQueryCells`
⇒ µs 四格（`SMALL_US==true`）**结构化不受影响**（cells 臂根本不编译进那条实例）。
`build/v1032_pc.py v1883-c4probe 40`（判题拓扑）与 `_suite_cells.py`（`bn=1`）都是 **8/8**。

`verify_trigger.py` §5 的判据矩阵（`bn=40`，逐形状实测 `g_n_rows` / `g_n_grp`）：

| 形状 | n | m | D | k | dtype | `g_n_grp` | 触发 |
|---|---|---|---|---|---|---|---|
| **c4 形状** | 20480 | 12000 | 2 | 64 | f32 | 0 | **是** |
| `m<10000` | 16384 | 9999 | 2 | 64 | f32 | >0 | 否 |
| `n<16384` | 16383 | 12000 | 2 | 64 | f32 | >0 | 否 |
| `k<64` | 20480 | 12000 | 2 | 32 | f32 | >0 | 否 |
| `D=3` | 20480 | 12000 | 3 | 64 | f32 | >0 | 否 |
| `fp16` | 20480 | 12000 | 2 | 64 | f16 | >0 | 否 |
| `cells-ign-k16` | 20000 | 20000 | 2 | 16 | f32+ign | >0 | 否 |
| `c5like f16 d3` | 61440 | 5100 | 3 | 64 | f16 | >0 | 否 |

## 4. 防死码消除（**实测与下发时的假设不同，这一节改了结论**）

`RadiusCellRows` 的全部输出只写进 UB 的 `u.rows`（`GetValue` 从不读它、也不落 GM）⇒ 跳过 `Group` 后若 `size`
不被消费，编译器有理由把整段（`DataCopy` / `CompareScalar` / `GatherMask`）判为死码，
**读数就变成"只量了 `t0`"**，比不触发更误导。下发的指令要求用一条不可达 GM 写保活：

```cpp
if (size == -999999) { a.o0[0] = (int64_t)size; }
```

**本地实测：这句在 `-O2` 下被值域折叠成空** —— `size` 是 `found ∈ [0, length]`、`length ≤ 65536`，
编译器能证明 `size != -999999`，于是连比较带写一起消失（探针汇编里 `-999999` 命中 **0** 处；
把它换成裸 `continue` 的阴性对照汇编只差 **9 B**）。⇒ **它运行期零成本，但它不是保障。**

真正的保障是**结构性的**：`size` 仍流进其后的
`for (int first=0; first<size; first+=512) { RadiusCellGroup<DD,FP16>(...); }`
—— 循环体里有 GM 写（`RadiusCellPut` 写 `a.o0/a.o1`），编译器无法证明循环不执行，**必须求出 `size`**
⇒ `RadiusCellRows` 的调用与 6 次 slab `DataCopy` 全在。（若将来把这个 `continue` 挪到循环之后、连 `Group` 一起删，
这条结构保障就没了 ⇒ 那时必须换成 `volatile` 或写进一个不可折叠的地址。）

`verify_trigger.py` §4 的三条证据（同 `g++ -O2`）：

1. **最小模型三列**（`noinline` 函数只写本地缓冲并返回个数，`n` 有界非常量）：
   `NONE`（返回值真的没人要）⇒ **work 被整段删除**；`KEEPALIVE`（只加 `size == -999999`）⇒ **仍被删除**；
   `LIVEUSE`（`size` 流进带 GM 副作用的循环上界）⇒ **work 留下**。
2. **探针 vs 阴性对照的 `-O2` 汇编**：`-999999` 0 处、两者只差 9 B ⇒ 该句确实没生成指令。
3. **插桩计数**（§5.2）：`g_n_rows = 80`、`yload = 480 = 6×rows`、`gmsk = 480`、`dcCalls = 480`（父包 1280）
   ⇒ `RadiusCellRows` 的 6 次 GM→UB `DataCopy`（`length=12000`、`slab=2048`）**一次不少**。

⚠️ 两条老实边界：① 本机 shim 的计数器是"可观察副作用"，会让按计数构建的二进制更不容易被删
（观察者效应）⇒ 第 3 条证明的是"运行期确实执行了"，不是"没有保活也不会被删"；后者靠第 1/2 条的编译期证据。
② 真机 `ccec`（Clang 系）的死码判据本机无法复现，**`[UNVERIFIED]`**；保守做法是保活句留着（反正零成本）。

## 5. 门禁（全绿，2026-11-28）

1. `python -X utf8 -B build\_suite_vec.py v1883-c4probe` ⇒ **29/29 逐字节一致**（`RESULT: PASS`）。
2. `python -X utf8 -B build\_suite_cells.py v1883-c4probe` ⇒ **8/8**（含 `cells-ign-k16`，见 §2 的 `k>=64`）。
3. `python -X utf8 -B build\_suite_seg.py v1883-c4probe` ⇒ **13/13**（seg 分支逐查询标量，只钉参考输出）。
4. `python -X utf8 -B build\v1032_pc.py v1883-c4probe 40` ⇒ **bn=40 判题拓扑 8/8**。
5. `python -X utf8 -B build\_prefire_check.py ops\radius\v1883-c4probe --parent=ops\radius\v1791-small-direct-gm`
   ⇒ `差分：新增/改动 16 行`、**0 err / 0 warn**、`RESULT: PASS（可发）`。
6. `python -X utf8 -B build\v1883_c4probe\verify_trigger.py` ⇒ **RESULT: PASS（26 条断言，失败 0 条）**，
   即 §3 的判据矩阵 + §4 的三条 DCE 证据 + §5.2 的计数全部成立。日志留在 `build/v1883_c4probe/gate_*.log`。

### 5.2 `verify_trigger.py` 的读数（c4 形状，`bn=40`，本地语义桩）

| 量 | 父包 v1791 | 本包 v1883 |
|---|---|---|
| `g_n_rows`（`RadiusCellRows` 调用数） | 80 | **80**（逐值相同 ⇒ 没被跳过） |
| `g_n_yload`（y 的 GM 装载次数） | 480 | **480**（= 6 slab × rows） |
| `g_n_grp`（`RadiusCellGroup` 调用数） | **80** | **0** |
| `dcCalls`（GM→UB `DataCopy`） | **1280** = Rows 480 + Group 800 | **480**（Rows 段一个不少） |
| `cmp`（`CompareScalar`） | **14504** | **1704**（少掉的是 Group 的逐 slab 比较） |
| `gmsk`（`GatherMask`） | **14880** | **480**（Rows 里每 slab 一次） |
| B 列 vs A 列（标量链参考） | **逐字节相同** | **不同**（故意 WA：153.6 万个 token 不一致） |
| `o0[0]` 首个 token | — | `768000`（≠ `-999999` ⇒ 保活分支运行期不可达） |

⇒ `各量 = 6 × rows` 全部吻合（`length=12000` ⇒ `ceil(12000/2048)=6` 个 slab），且 `g_n_grp == 0`
**证明 `Group` 与它内部的 `Exact` 一次都没跑**、`Rows` 的每一次 `DataCopy` 都发生了。

## 6. 读数怎么用（两套口径并列；判据按 §0 的修正口径）

记 `X` = 本包判题机 c4 读数（= `t0(40) + Rows`）。`t0(40) ≈ 12.36 µs`（`v623`/`v579` 的**跨窗口**估值，`t0(20)=5.090`、
`t0(40)−t0(20)=7.267`，`sid 6b08453f85ad43bbe088bde3`）⇒ 只给量级，**不许当精确项**。

**（甲）按 `§0` 修正后的口径（推荐）**

```
Rows  ≈ X − t0(40)                     … 本包直接给
Group = 建候选(51 ~ 78) − Rows          … 建候选上界来自 v733 的窗口 A/B（ms-gap §2）
Exact ≥ 488 (= 585 − 非Exact ≤ 97)      … ms-gap §2；占 c4 的 ≥83%
```

- **`X ≤ ~90 µs`** ⇒ `Rows` 小、与 ms-gap 的 `≤78` 自洽 ⇒ 主线仍然是 **`Exact`**（`Group` 只值 10~30 µs，不值得单独开炮）。
- **`X ≥ ~200 µs`** ⇒ **ms-gap §2 的 `≤78` 上界被推翻**（这是本包最有价值的一类读法）⇒ 重新解剖 `Rows`
  （`nc=80` 格 × 6 slab × `CompareScalar` + `DataCopy`；注意 `Rows` 是**对 m 条查询全扫**、`Group` 是**对 n 个点全扫**，
  两者都随 `n` 走，成本比不是常数）。
- **`X ≈ 551.7`（≈ 父包全值）** ⇒ **门没命中** ⇒ `§0.3` 的 c4 形状估计（`n≈20480` / `m≥10000` / `k≥64`）有错
  （最可能是 `m < 10000` 或 `k < 64`），先把门放宽到"`DD==2 && !FP16 && n>=16384`"再发一发。

**（乙）按老口径（`Rows + Group = 355.8`）** —— 只作对照，**已被 §0 撤回，不要用它下决策**：
`Rows = X − t0`、`Group = 355.8 − X + t0`、`Exact = 551.7 − 355.8 ≈ 196`（跨窗口 + 含 198 µs 探针自造写回）。

## 7. 边界与未验项（老实说）

- **本包只给 c4 一格的一个数**，c5–c8 会被平台标 `Skipped`（不是回归证据）。**它不能当规则包/提速包用。**
- `t0(40)`、c4 的 `m`/`k` 都是**跨窗口或未测**量（`§0.3`/`§0.5`）⇒ §6 的减法只到"量级"；精确分解必须在**同一发**里
  再带一个已知参照（例如同时发 `v833` 形态的探针），本包单独发做不到。
- **判题机读数本身仍缺**：本机无 NPU/ccec ⇒ 以上全部是**语义 + 计数**证据，µs **`[UNVERIFIED]`**。
- 若 c4 真的 `m < 10000` 或 `k < 64`，本包读数为 551.7 级别，**那也是一个有效结论**（形状普查错），见 §6 第三条。

---

## 8. 判题机真机读数与结论（2026-11-28 18:4x 回填）

- **sid**：`6b0aaf4885ad43bbe001ffcc`
- **状态**：**8/8 Pass (`prec = 1.0`)**
- **逐格 µs**：`8.517 / 7.070 / 74.071 / 554.791 / 220.127 / 388.571 / 8.900 / 7.513`
- **判决（命中 §6 第三条，见 `FACTS.md §65`）**：`c4` 100% 进 `RadiusQueryCells`（`v833` 铁证）且满足 `DD==2 && !FP16 && n>=16384 && k>=64`，本发却 8/8 Pass 且 `c4 = 554.791` 纹丝不动 ⇒ **直接证明 `c4` 未过 `a.m >= 10000` 门（`m(c4) < 10000`）**！全仓长期引用的 `m(c4) ≈ 22 272` 与 `FEASIBLE.md §7` 的「`c4` 物理不可行 2.53×」口径正式作废。

