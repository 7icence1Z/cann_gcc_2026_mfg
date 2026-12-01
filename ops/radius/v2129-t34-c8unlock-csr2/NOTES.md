# v2129-t34-c8unlock-csr2 —— T34：`v2125` 全部 + `v2126` 的两行（严格正交合成）

- **sid = 未发**（本包从未提交判题平台；文中任何时间/分数一律是模型账或本机 CPU 桩读数，标 `[UNVERIFIED]`）。
- **血统**：
  - 祖父 = **`v2122-t32-clean-c3c4c5`**（T32 基线，8/8 Pass）。
  - 父包 = **`v2125-us4-c8unlock-div32`**（T32 + c8 64 B→32 B 薄路径解锁 + `qa` `{1,2,4}` + `SMALL_US` int32 除法 + host `tiling->spin = 0u`；**不含** `v2123` 的 `multiB`）。
  - 正交输入 = **`v2126-csr-l1l2l5`**（同样以 `v2122` 为父），**只取其中 2 行代码**（见 §1）。
- 本包 = 父包**整目录复制** + 上述 2 行；`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` **逐字节不动**。
- 完整血统链 md5 锚点（供 `_prefire_check.py` A5/A8 对账，`v2116-t29-combo`）：
  `op_kernel/radius.cpp` = `f215457a977a5f2d7104b04cf551a31f`。

## 0. 提交口径：4 文件体积 / md5 / 行号

| 文件 | 字节 | md5 | 行数 | CRLF |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | **305 963** | `E098FB9C163EF041C3B26843DDA4ABF0` | 5 626 | 0 |
| `op_host/radius.cpp` | 22 801 | `3A9117F4CBEC71B55C9DC38203ABCD38`（同父） | 313 | 0 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618`（同父） | 28 | 0 |
| `op_kernel/tiling_key_radius.h` | 3 430 | `AFADA4AE46BF3485043760DD0BD40BDE`（同父） | 57 | 0 |

- 四份上传文件合计 **333 756 B < 390 000 B**；全部 `CRLF = 0`；`workspace` 仍为 0（host 未再改）。
- 父包 `v2125` 的 kernel md5 = `6489D70D9C40D9DDD39C5E8E82B34CA3`（306 022 B，5 627 行）；本包 = 删 1 行 + 改 1 行。
- 参考（未被本包改动的）两包 kernel：
  `v2122` = `5F2BAD9A18C3EB974B464F77CD4FDF79`（299 528 B）；
  `v2126` = `C24CC8AFC1B81CFFDB32B495358C27C4`（302 678 B）。

## 1. 唯一变量：`v2126` 的 2 行（`op_kernel/radius.cpp`）

### 1.1 删 1 行：`RadiusGlobalCSR` 里 bbox 后的冗余 `syncAll(); // #1b`

- 父包 `v2125` L4078（本包删除后，`PipeBarrier<PIPE_ALL>()` 在本包 L4077、`if (bad)` 变成 L4078）：

```
    PipeBarrier<PIPE_ALL>();
-   syncAll();                                    // #1b
    if (bad) { return false; }                    // 退化网格：40 核一致回退
```

- 语义依据（`v2126` NOTES §3.2 已逐字论证）：`#1`（本包 L4042）到该点之间全是纯本地标量
  （`DataCopyPad(u.hrow, gBB, …)` 读共享表 → `gmn/gmx/cs/iv/gn/bad`），**没有任何 GM 写进入共享缓冲**；
  `gBB` 只在同一栅栏前写/读，`gPH/gQH` 的基址在 `hB = 1280 + 320·C` 之后，与 `gBB` 的 `[0,1280)` 不重叠。
  `bad` 只由 `gBB` 的 40 行（同址同值）+ tiling 标量决定，无核号、无本地 UB 态 ⇒ 40 核逐位同结论。
- `syncAll()` 计数：父包 **8** → 本包 **7**（`#1/#2/#2b/#3/#4/#5` 6 道 + `#6` kW 专属 1 道）。

### 1.2 改 1 行：`RadiusGlobalCSR` 内批内槽宽 `as` 的对齐粒度 256 → 64 lane

- 本包 L4685（父包 L4686）：

```
- const int32_t as = (int32_t)((al + 255u) & ~255u);
+ const int32_t as = (int32_t)((al + 63u) & ~63u);
```

- 唯一性已逐字核过：`RadiusGlobalCSR` 函数体（本包 L3788–L5186）内 `int32_t as` **恰 1 处**；
  全文件另一处 `as` 是 **`RadiusSmallDirect` L2401 的 `const uint32_t as = (al + 255u) & ~255u;`，本包未动**。
  全文件 `const int32_t as = (int32_t)((al + 63u) & ~63u);` 恰 1 处、`(al + 255u) & ~255u` 的 int32 形态 0 处。
- 为什么 64 合法（`v2126` NOTES §3.1）：真实约束只有三条，64 lane 全满足
  ① `as >= al`；② `as % 32 == 0`（掩码字下标 `(tq*as)/32` 须整数）；③ `nb*as = w <= pcap`。
  `c4` 的 `al = 192`（`al64` 已是 64 的倍数）⇒ 父包 `as = 256`（每批 25 % 纯填充）→ 本包 `as = 192`。

## 2. 为什么两条线严格正交

1. **代码区间不相交**：`v2125` 相对 `v2122` 的 17 个 kernel hunk 全部落在
   `RadiusSmallDirect`（L2321–L2724 一带）与 `[CORE-END]` 之后的模板实例化 / `radius()` 入口（L5191 以后）；
   `RadiusGlobalCSR` 函数体在 `v2122` 是 L3776–L5177 ⇒ **没有一条 hunk 落进该函数**。
   `v2126` 的 2 行则恰在 `RadiusGlobalCSR` 内（L4078 / L4686）。本包对父包的总 diff = **2 个 hunk**。
2. **执行路径不相交**：`v2125` 的新分支只在 `SMALL_US` 入口（`kAli`，即 `k % 8 != 0`）与 `RadiusSmallDirect`
   的 32 B 写回闸上生效（c8 是 `seg`）；`RadiusGlobalCSR` 的第一行就是 `if (a.seg || a.bn != 40) { return false; }`
   ⇒ c3/c4/c5/c6（`!seg ∧ bn == 40`）才进 CSR，两族路径互斥。
3. **没有 `v2123` 的 `multiB`**：本包从 `v2125` 整目录复制，`v2125` 的父包就是 `v2122`（兄弟包 `v2123` 的血统不经过它），
   本包也未引入任何 `multiB` 相关改动。
4. **只取 2 行代码，不搬 `v2126` 的注释块**：`v2126` 相对 `v2122` 的 4 个 hunk 里，另外 3 个是
   “L1 已否掉 / L5b 已否掉 / 已回滚”的说明性注释（纯 `//`），本包不复制，保证 diff 最小、可逐行审计。

## 3. 明确未动 / 明确否掉的东西

- **未动**：`op_host/radius.cpp`（含 `tiling->spin = 0u`）、`radius_tiling.h`、`tiling_key_radius.h`——三者与 `v2125` 逐字节相同（md5 同上）。
- **未动**：`RadiusSmallDirect` L2401 的 `as`（仍 255 对齐）；`RadiusGlobalCSR` 的 `o0/o1` 64 B 自检
  （`if (((uint64_t)a.o0 & 63u) != 0ull)`）仍在——它只在 `!SMALL_US` 的 ms 档编译。
- **否掉：把 `v2126` 的 L1（`bulk = ccnt & ~7`）搬进来**。`v2126` 已自证违反 32 B 按源 dtype 数的粒度律
  （`hPl` 是 half ⇒ 32 B = 16 half），已回滚；本包继承父包的 `bulk = ccnt & ~15` 原样。
- **否掉：把 `v2126` 的 L5b（读 cnt 提到 `#4` 之前 + 删 `#5`）搬进来**。`v2126` 已用 40 线程驱动实证
  A/B 逐次不可复现（阶段 6 的行区间向下取整、会读到邻核查询），已回滚；本包 `#4` 与 `#5` 与父包逐字相同。
- **否掉：整包覆盖为 `v2126` 或叠加 `multiB`**。前者会丢掉 c8 解锁（本包的目的），后者是 `v2123` 的变量、不在本包。

## 4. 预登记判据（先写判据，再看读数）

### 4.1 本机门禁（CPU 桩：只证语义/门控，**不是性能证据**）

1. `python -X utf8 -B build/_prefire_check.py v2129-t34-c8unlock-csr2`
   ⇒ 必须 `RESULT: PREFLIGHT OK (err=0 warn=0)`。
2. `python -X utf8 -B build/v2129_verify.py`（import 复用 `build/v2125_verify.py` 与 `build/v2126_verify.py`，
   不修改任何既有脚本）：
   - **0 门（本包静态）**：对 `v2125` 的 kernel diff 恰 2 个 hunk / 1 删 1 改；host 与两个 tiling 头逐字节同父；
     `syncAll()` = 7（父 8）；`as` 63 对齐恰 1 处且在 `RadiusGlobalCSR` 体内；`RadiusSmallDirect` 的 255 对齐仍在；
     4 文件 LF-only、合计 < 390 000 B。
   - **1 门（复用 `v2125` harness）**：静态门全绿 + 入口级 **74 格**（c8 形状 × `m∈{28,30,75}` ×
     `k∈{13,20,24,26,28,30}` × `bn∈{1,14,20,40}`，另含 c1/c7 对照）**逐字节 `diff = 0`**。
   - **2 门（复用 `v2126` harness）**：40 线程真同步 CSR（判题拓扑 `bn=40`），
     c3/c4/c5/c6 共 37 例：进 CSR 者 **`ok = 40/40`**、A/B 两列 **`A == B`**、`unwritten = 0`、`viol = 0`、**`Σnq == m`**；
     c6 该回退的 13 例 **`ok = 0/40` 全核一致、`A == B`**。
   - **3 门（复用 `v2126` 29 用例矩阵）**：31 条 `_suite_vec` 用例 × `bn ∈ {1,40}` ⇒ **58/58 逐字节 PASS**。
3. `CRLF = 0`、4 文件合计 < 390 000 B、零冻结文件被改、零 git 写操作（`add/commit/merge/rebase/push` 一律未执行）。

### 4.2 实机预期与反证条件（**`sid = 未发`；全部 `[UNVERIFIED]` 模型估计**）

| 格 | 预期 | 依据 | 反证条件 |
|---|---|---|---|
| c4 | 略好（`as` 256→192，批量臂 lane −25 %） | L1b：`spOK` 批量臂 `Adds/Mul/Add/CompareScalar/Duplicate` 按 `w = nb·as` 铺 | c4 完全不动 ⇒ `spOK` 未命中该格或 `as` 不在热路径 |
| c3 | 不变~略好 | `al64` 已是 64 倍数时 `as` 收紧；否则只拿 1 道屏障 | 明显变慢 ⇒ 体积/UB 布局移位（须与同夜 `v2122`/`v2125` 重交对照） |
| c5 | 不变~略好 | c5 走 `qsArm`，`as` 不在热路径；只拿到 1 道屏障 | 明显变慢 ⇒ 屏障语义被改坏 |
| c6/c1/c2/c7/c8 | 不变 | 两处改动都在 `RadiusGlobalCSR` 内；c6 走 kW 专属或回退，c1/c2/c7/c8 不进 CSR | 任何抖动 ⇒ 体积税/UB 布局移位 |

- 预登记的反悔条款：若 c8 因 `v2126` 的两行出现任何变化，先复核“c8 是否真的不进 `RadiusGlobalCSR`”
  （入口条件 `a.seg || a.bn != 40`），再决定是否把两行拆成单独一发。
- `v2125` 与 `v2126` 自身都从未提交 ⇒ 没有任何判题机读数可引用，本包也不以任何旧分数为基准。

## 5. 提交禁令

**本包不提交。`tools/cannjudge.py submit` 由 `lead` 在审计后统一执行。**
本 agent 未运行过 `submit`，也未做任何 git 写操作。
