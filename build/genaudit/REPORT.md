# 04 Radius：通过用例 2 之后的下一道墙

> **审计对象**：`ops/radius/v115-suffixlocal`（当前"用例 1 稳定 Pass、用例 2 从未到 1.0"的那一版），
> 对照组 `ops/radius/v198-localj`（只把 5 处 `row1` 写成批内号）。
> **纪律**：没有 `git commit`、没有 submit/上机；产物**只**写在 `build/genaudit/` 下；
> `ops/radius/**` 与 `tools/**` 一个字节都没改（全部以 `--kernel` / importlib 只读方式调用）。
> **时间**：2026-11-17 23:0x。**本报告所有数字都能用 §5 的命令当场重跑。**

## 0. 口径与结论速览

### 0.1 题面行号口径（读引文前先看这条）

`data/statements.md` 是 61456 字节、**989 个 LF / 989 个 CRLF / 1915 个 CR**，即每行以 `\r\r\n` 结尾。
⇒ 同一份文件有三种编号，本报告**一律**用 `str.splitlines()` 口径（= `data/STATEMENT_MAP.md` 的口径，
也是 `build/_lead_stmtmap_check.py` 断言的口径）：**Radius 段 = `L470`–`L605`**。

| 口径 | Radius 标题行号 | 备注 |
|---|---|---|
| `str.splitlines()` / `read_text().splitlines()` | **L470** | ✅ 本报告用这个 |
| `s.split('\n')`、以及本会话 `read` 工具的 offset | **L242** | 仓库里 20+ 份旧文档的 `L2xx` 就是这个口径 |

复核：`python build/_lead_stmtmap_check.py` → `RESULT: PASS (27 条断言)`（每条原文串在**新行号**处逐字存在）。

### 0.2 三句话结论

1. **数值不是墙。** `D=3`、`fp16`、`K∈{64,128,256}`、`M/N=1`、`N≫M`、`M≫N`、`M·K=4e6` 这 7 类
   共 15 条用例，逐元素差**全部为 0**，且 `bn∈{1,3,7,40}` 输出完全相同、越界/漏写计数全 0。
2. **墙在"批语义的第二层"。** 5 条实测失败用例，4 条由同一个开关 `bx>1`（`radius.cpp:275`）打开：
   一个是**窗右端写成了 `n`**（`radius.cpp:223`），一个是**剔除比的是批内偏移**（`radius.cpp:133/141/149/157/168`）。
3. **唯一"修窗修剔也修不掉"的类**是 `r` 极小：`op_host/radius.cpp:68` 的 `r*r` 在 float32 下溢 ⇒
   `r2=0` ⇒ `radius.cpp:124` 整段不扫，而题面 `d2 <= r*r` 会命中重合点（实测 2 元素差）。

## 1. 16 条合同 × 代码位置 × 本地证据

`实现了？` 只判"代码与题面字面是否一致"，不判"平台 golden 是否这么想"（后者只有一次 `precision=1.0` 能裁）。
代码位置一律 `ops/radius/v115-suffixlocal/...`。

| # | 合同（题面行号） | 代码位置(file:line) | 实现了？ | 本地有测试证据？（命令 + 结果） |
|---|---|---|---|---|
| 1 | 遍历顺序：`i` 升序（L489） | `op_kernel/radius.cpp:298-299`（`q0=m*bid/bn`、`q1=m*(bid+1)/bn`）+ `:121`（`slot=i*k`） | 是 | `python build/genaudit/audit.py --run` → 27 条用例在 `bn∈{1,3,7,40}` 下输出**逐元素全同**（结果列 `bn=ok`） |
| 2 | 扫描起点 `j = px[b]`（L491） | `op_kernel/radius.cpp:222`（`xb = a.px[b]`）+ **`:223`（`xe = a.n`）** | **否**（左端对、右端错；应为 `px[b+1]`） | `cases/E_empty_first.txt` → `diff=24`；`tools/contract_oracle.py --strict` → `#14 c4_xempty_mid` **FAIL** |
| 3 | `d2` 用 float32 算（L491） | `op_kernel/radius.cpp:90-111`（`RadiusDist2`）、`:59-87`（fp16 位变换）、`:233-243` | 是 | `A_d3_mix`/`A_d3_neg`/`B_f16_d2`/`B_f16_d3`/`B_f16_scale` → `diff=0`；oracle 分组 8（c8_fp16_d2/d3、c8_f32_d3）3/3 PASS |
| 4 | 命中判据 `d2 <= r*r`（含等号，L493） | `op_kernel/radius.cpp:132/140/148/156/167`（5 处 `<=`） | 是 | `D_r_small`（d2=1e-8 命中、d2=1 不命中）→ `diff=0`；oracle 分组 10（c10_eq/c10_eq_r11/c10_d3/c10_fp16）4/4 PASS |
| 5 | 剔除条件 = x **全局**序号 == 查询全局序号 `i`（L493，权威定义 L543） | `op_kernel/radius.cpp:133/141/149/157/168`（`(j - xb) == (i - yb)`） | **否**（比的是批内偏移） | `cases/F_ign_pxne_py.txt` → `diff=14`，且 8 模型网格里**只有 `suffix+local` 能对上**（=机械证明就是这一处）；oracle `#36 ex_ign_localdiff` **FAIL** |
| 6 | first-K 按扫描序截断，不按距离（L495） | `op_kernel/radius.cpp:137/145/153/161/172`（`cnt == k` 即停） | 是 | `C_k64_sat`/`C_k128_sat`/`C_k256_sat`（候选 150/200/300 ≫ K）→ `diff=0`；oracle `c9_overflow_k` PASS |
| 7 | 槽位区间 `[i·K,(i+1)·K)`（L497） | `op_kernel/radius.cpp:121`、`:134-135`、`:277`（`o1 = o0 + m*k`） | 是 | `I_k256_e32k`（E=32000）→ `diff=0` 且 `CAN=0 UNW=0`；`I_mk4e6`（E=**4,000,000**）→ hostsim PASS |
| 8 | `out[0,s]=i`、`out[1,s]=j`、未命中 `(-1,-1)`（L499） | `op_kernel/radius.cpp:134-135/169-170`（`o0=i`、`o1=j` 全局号）、`:179-182`（补 -1） | 是（与 L499 字面一致） | 全部 `diff=0` 用例 + `UNW=0`；⚠️ 平台侧 `row1` 命中率只 41%（`§0.0②`），那是 **golden** 的行为，不是代码偏离原文 |
| 9 | `E = M×K`，与数据无关（L501） | `op_kernel/radius.cpp:121`、`:277` | 是 | oracle `c2_k0`/`c3_m0`（E=0）→ 整块缓冲**零写入**（含两端哨兵）PASS；`I_k256_e32k` diff=0 |
| 10 | 形状/类型：`x(N,D)`/`y(M,D)`/`ptr(R)` int64/`out(2,E)`（L515-523） | `op_host/radius.cpp:33-37`（`n=D(0)x`、`d=D(1)x`、`m=D(0)y`、`bx=Rx-1`、`by=Ry-1`） | **存疑** | 28 条用例 hostsim `loadfail=0`（形状搬运全对）；但 `ptr[0] != 0` 与 `D=1/4` 两种输入**本地从未跑过**，见 §2 第 13/14 行 |
| 11 | `D ∈ {2,3}`、`r ≥ 0`、r=0 ⇒ 无命中（L527） | `op_host/radius.cpp:68`（`r2=(r>0)? r*r : 0`）+ `op_kernel/radius.cpp:124`（`if (r2 > 0)`）+ `op_host:34`/`kernel:304`（D **不校验**，`d3=(d==3)`） | **部分**（r=0 对、大 r 对、**r 极小错**、`D∉{2,3}` 静默按 2 维） | `D_r0_dup`/`D_r0_dup_ign`/`D_r_huge` → `diff=0`；**`D_r_tiny_dup` → `diff=2`**（最小反例见 §3.2） |
| 12 | 允许空 batch（`ptr` 相邻相等，L527） | `op_kernel/radius.cpp:220-228`（只判 `b < a.bx`，**不看** `px[b]==px[b+1]`） | **否** | `E_empty_first` → `diff=24`；`E_empty_mid` → `diff=12`；`E_empty_tail` → 0（**碰巧**，见 §3.2 第 2 条） |
| 13 | 禁止跨 batch 配对（L527/L601/L605） | `op_kernel/radius.cpp:223`（`xe = a.n`） | **否** | `E_empty_first` 的 got：y 批 0 的查询 0/1 拿到了 **x 批 1** 的点 `j=0,1,2`，y 批 1 的查询 2/3 拿到了 **x 批 2** 的点 `j=3,4,5`（各批合法窗全是空的，见 §3.2(b) 全文） |
| 14 | 未命中槽只能填 `(-1,-1)`，禁 0（L605） | `op_kernel/radius.cpp:179-182` | 是 | 27 条用例 `UNW=0`（漏写槽计数器）与 `CAN=0`（越界写）全 0；oracle `c9_zero_hits` PASS |
| 15 | 参考实现 numpy、int64 逐位一致（L567） | `op_kernel/radius.cpp:120`（`__gm__ int64_t *o0,o1`）、`radius_tiling.h` 全 uint32 | 是 | 对拍容差 = **0**（`np.count_nonzero(g != want)`），28 条用例全部按位比，无一处用近似 |
| 16 | 属性默认值 `r=1.0`/`K=32`/`ignore_same_index=False`（L539-543） | `op_host/radius.cpp:51-53` | 是 | 代码逐行（`attr_r ? *attr_r : 1.0f` 等）；⚠️ 判题机是否真不传这两个属性**未验证**（无 API 可读 case 的 attrs） |

### 红榜（存疑 / 未实现 = 6 条，落在 4 处代码上）

| 项 | 合同 | 根因代码 | 一句话 | 实测代价 |
|---|---|---|---|---|
| R1 | #2 / #12 / #13 | `radius.cpp:223` `xe = a.n` | 后缀窗：扫到数组末尾，不扫到批尾 | `E_empty_first` **24** 元素、`E_empty_mid` **12** 元素 |
| R2 | #5 / #5b | `radius.cpp:133/141/149/157/168` | 剔除比 `(j-xb)==(i-yb)`，题面要求 `j==i` | `F_ign_pxne_py` **14** 元素、`F_ign_pxeq_py` **8** 元素 |
| R3 | #11（r 极小） | `op_host/radius.cpp:68` + `radius.cpp:124` | `r*r` 在 fp32 下溢成 0 ⇒ 整段不扫 | `D_r_tiny_dup` **2** 元素（8 模型网格外，唯一"无一模型能对上"的类） |
| R4 | #10 / #11（`D`、`ptr[0]`） | `op_host/radius.cpp:34` + `radius.cpp:304` | `d` 不校验：`D=4` 会静默只算 2 维 | **未验证**（平台按 L527 不会给，见 §2） |

⚠️ R1 的存在理由是 `radius.cpp:208-215` 那段注释（"golden 确实跨批扫描"），它引据的三条读数
（v07/v11/v12）都是**单包单变量的中间值**，按 `AGENTS.md` §0 纪律 11 只能否证、不能证明方向；
**题目原文 L527/L601/L605 三处都明写禁止跨批配对**，R1 是文本层面的违约，不是"另一种合法读法"。

## 2. 雷单：本地从未跑过的 shape 类

"本地从没跑到"的依据全部来自 `build/covermatrix/REPORT.md`：旧 519 条用例里
**`bx == by` 519/519**（所以多批语义的每一格都没被独立覆盖）、**`K` 最大只有 32**（0 条 `K≥64`）、
`r ≥ 1e8` 仅 2 条、`r ≈ 1e-30` 0 条、`D=3` 少量、fp16 少量。
每行的"本地判据"都是**一条能当场跑出 0 或非 0 的命令**（§5 的第 3/4 条）。

| # | 雷（shape 类） | file:line 证据 | 为什么本地从没跑到 | 本地可执行判据（用例 → 期望 0） |
|---|---|---|---|---|
| 1 | `D = 3` | `radius.cpp:90-111`（`DD==3` 才读第 3 维）、`:304`（`d3=(td.d==3u)`） | 旧集里 `D=3` 占比极低，且都是小 case | `cases/A_d3_mix.txt`、`A_d3_neg.txt` → `diff=0` ✅ |
| 2 | `fp16` | `radius.cpp:59-87`（手写 half→float）、`:303` | 旧集 fp16 少、且不与 `D=3`/大值组合 | `B_f16_d2.txt`、`B_f16_d3.txt`、`B_f16_scale.txt`（含 `-1024`/`2048`/`0.5`）→ `diff=0` ✅ |
| 3 | **bf16** | `op_host/radius.cpp:100/104`（op def 只声明 `DT_FLOAT`、`DT_FLOAT16`）、`:63`（`isFp16 = (dtype==DT_FLOAT16)`） | **平台不会生成**：题面 L515/517 只写 `float32/float16`，`input_desc.datatype` 只有这两项 | 无法构造（框架按 `datatype` 建 numpy 数组）。**若平台破例给 bf16**：`:63` 会把它判成 fp32，`RadiusBitsToFloat` 把 16 位当 32 位读 ⇒ **必错**。结论：**平台不允许；若允许则必错** |
| 4 | 空 batch（首/中/尾） | `radius.cpp:220-228`（无 `px[b]==px[b+1]` 判据）、`:223` | 旧集 `bx==by` 且随机分点，几乎不产生空批；产生时空批也多半在末尾（后缀窗在末尾**恰好**退化成空） | `E_empty_first.txt`（**24**）、`E_empty_mid.txt`（**12**）、`E_empty_tail.txt`（0，碰巧）、`E_y_empty_mid.txt`（0） |
| 5 | `K ∈ {64,128,256}` | `radius.cpp:121`（`slot=i*k`）、`:179-182`（尾段填 -1）、`:277`（`o1=o0+m*k`） | **旧 519 条 `K` 最大 32**，0 条 `K≥64` ⇒ 大 K 的槽位算术从未执行 | `C_k64_sat.txt`/`C_k128_sat.txt`/`C_k256_sat.txt` → `diff=0` ✅（且 `UNW=0`） |
| 6 | `r = 0` | `op_host/radius.cpp:68`、`radius.cpp:124` | 旧集有 `r=0`，但**没有"r=0 且有完全重合点"**的组合 | `D_r0_dup.txt`（含 `(0,0)` 重合点，×2 行）→ `diff=0` ✅ |
| 7 | `r` 很大（全命中/饱和） | `radius.cpp:124`、`:132`（每查询必填满 K） | 旧集最大 `r=1e8` 只有 2 条 | `D_r_huge.txt`（r=1e9，5 点全中）、`C_k*_sat.txt`（r=1e9，候选 ≫ K）→ `diff=0` ✅ |
| 8 | `r` 很小（全不命中 / 下溢） | `op_host/radius.cpp:68`（`r*r` fp32）、`radius.cpp:124`（`r2 > 0` 门控） | 旧集 0 条 `r < 1e-8` | `D_r_tiny_empty.txt`（r=1e-30、无重合）→ 0 ✅；**`D_r_tiny_dup.txt`（r=1e-30、有重合）→ 2 ❌** |
| 9 | `M` 或 `N` = 1 | `op_host/radius.cpp:71-75`（`block_dim=min(cores,m)`）、`radius.cpp:298-301`（`q0>=q1` 早退） | 旧集有 `M=0`，`M=1` 的极少 | `G_m1.txt`(M=1,N=64)、`G_n1.txt`(N=1)、`G_m1n1.txt` → `diff=0` ✅ |
| 10 | `N ≫ M` / `M ≫ N` | `radius.cpp:298-299`（查询是唯一并行轴） | 旧集 N/M 比最高约 10²，没有 10³ 级 | `H_n_gt_m.txt`(N=2000,M=3)、`H_m_gt_n.txt`(M=2000,N=3) → `diff=0` ✅（**正确性 0 差；耗时未验证**，见 §2 注） |
| 11 | `ignore_same_index=true` 且**两个不同点集**（`px ≠ py`） | `radius.cpp:133-168`（批内偏移比较） | 旧集 `bx==by` 519/519 ⇒ 批内偏移与全局号**恒等**，这一维永远隐形 | `F_ign_pxne_py.txt`（`px=[0,4,6]`、`py=[0,2,6]`，同一份点集两套切分）→ **14 ❌**；对照 `F_ign_pxeq_py.txt`（px==py）→ 8（**差的是窗不是剔除**）、`F_ign_bx1.txt` → 0 |
| 12 | `M × max_num_neighbors` 近 4e6 | `radius.cpp:277`（`o1=o0+m*k`，int64 偏移）、`op_host:79-80`（workspace=0） | 旧集 `E` 最大约 2×10³，**差 3 个数量级** | `I_mk4e6.txt`（M=15625×K=256=**4,000,000**）→ hostsim **PASS**（`CAN=0/UNW=0`）；元素级枚举在 `I_k256_e32k.txt`(E=32000) → `diff=0` ✅ |

补充 4 行（题面 L527 的边界外，但一旦平台"破例"就是墙）：

| # | 雷 | file:line 证据 | 本地判据 / 结论 |
|---|---|---|---|
| 13 | `ptr_x[0] != 0` 或 `ptr_y[0] != 0` | `radius.cpp:190-202`（对 `py` 二分的下界取 0）、`:203-207` | 题面 L519/521 只保证"单调不减 + `ptr[B]=N`，单 batch 传 `[0,N]`" ⇒ `ptr[0]>0` 属**违约输入**。**未验证**：`radius.cpp:195` 用 `py[mid] <= q0` 隐式假设 `py[0]=0` |
| 14 | `D = 1` / `D = 4`（`D∉{2,3}`） | `op_host/radius.cpp:34`（`d` 直接取 `Dim(1)`）、`radius.cpp:304`（`d3=(d==3)`） | 题面 L527 明写 `D ∈ {2,3}` ⇒ 违约输入。但**没有任何断言拦截**：`D=4` 会静默按 `D=2` 算 ⇒ **若平台给就必错** |
| 15 | `K = 0` / `E = 0` / `M = 0` | `op_host/radius.cpp:54`（`k<0 ⇒ 0`）、`radius.cpp:289`（`m<=0 || k==0` 早退） | oracle `c2_k0`/`c3_m0`/`c3_n0` 5 条 PASS（整块缓冲零写入，含哨兵）✅ |
| 16 | **时间墙**（M 小、N 大、r 小 ⇒ 早停失效） | `radius.cpp:298-299` + `op_host:71-76`（`block_dim=min(cores_aiv,m)`）+ `radius.cpp:203-244`（无空间索引，逐点扫） | 扫描量 = `Σ_b |x_b|·|y_b|`；`bx==1` 时 `seg=false` ⇒ 直接退化成 `M×N`。题面 L527 的 `M×K ≤ 4e6` **完全约束不到 `M×N`** ⇒ `M=4e3,K=32,N=1e6` 是合法输入却要 4e9 次标量 GM 比较。**未验证**（本地无时钟；`I_mk4e6` 只证明不越界、不证明够快） |

## 3. 真编译、真跑的逐元素差数

### 3.1 方法（两把独立的尺子，互为交叉验证）

* **尺子 1（逐元素枚举）**：`tools/contract_oracle.py` 的 `gen_harness` 把 kernel 的
  `[CORE-BEGIN]`…`[CORE-END]` 原样抽出来，配 `DRIVER`（逐字段照 `op_host/radius.cpp:57-68` 填 tiling），
  g++ 编译后按 `bn∈{1,3,7,40}` 跑，打印 `CASE/BN/E/CAN/UNW/OUT(2E 个数)` ⇒ Python 侧与
  `oracle(c,'batch','global')`（题面 L489-499/L527 的逐字实现）逐元素比。**容差 0。**
* **尺子 2（官方的 `run_matrix` 机制）**：`tools/radius_hostsim.py` 的 `ref_run`（C++ 版参考，policy `spec` = 同一条题面语义）
  + `build/covermatrix/run_matrix.py` 的 `LOADER`（读同一批 `.txt`）⇒ 逐元素 PASS/FAIL，`bn∈{1,3,7,40}`。
  用于 `E=4e6`（打印 8×10⁶ 个数不现实）与**交叉验证**尺子 1。
* 两把尺子对同一批 28 条用例的判决**完全一致**（§3.3 表），且 `SELFCHECK` 报 `CAN=1 UNW=7`（哨兵自检通过）。

### 3.2 反例全文（非 0 即给出完整最小输入）

**(a) R3 / 契约 #11：`r` 极小 ⇒ `r*r` 在 fp32 下溢** — `cases/D_r_tiny_dup.txt`，`E=2`，差 **2** 元素

```
D=2 K=2 r=1e-30 ign=0 fp16=0
px=[0, 2]
py=[0, 1]
x=[(0.0,0.0), (1.0,0.0)]
y=[(0.0,0.0)]
want row0=[0,-1]  row1=[0,-1]      # 题面：d2=0 <= r*r=0 ⇒ 命中 j=0
got  row0=[-1,-1] row1=[-1,-1]     # host 把 r*r 算成 0.0f，kernel:124 `if (r2 > 0)` 判假 ⇒ 整段不扫
```
> 为什么这不是"数值精度"问题：`1e-30 × 1e-30 = 1e-60` 在 float32 里直接变 `0`（最小正规数约 `1.18e-38`），
> 而题面写的是 `d2 <= r*r`，`d2=0` 时**必须命中**。修法是判 `r > 0` 而不是 `r2 > 0`（`radius.cpp:124` 是唯一门控点）。

**(b) R1 / 契约 #2+#12+#13：空批在前 ⇒ 后缀窗跨到别的批** — `cases/E_empty_first.txt`，`E=24`，差 **24** 元素

```
D=2 K=4 r=1.5 ign=0 fp16=0
px=[0, 0, 3, 6]        # x 第 0 批为空
py=[0, 2, 4, 6]
x=[(0,0),(0.5,0),(1,0),(100,100),(100.5,100),(101,100)]
y=[(0,0),(0.5,0),(100,100),(100.5,100),(200,200),(200.5,200)]
want: 24 槽全 (-1,-1)   # 6 个查询按题面窗口全空：批0窗 [0,0)、批1窗 [0,3)、批2窗 [3,6) 都没有 d2<=r² 的点
got r0=[0,0,0,-1, 1,1,1,-1, 2,2,2,-1, 3,3,3,-1, ...]
got r1=[0,1,2,-1, 0,1,2,-1, 3,4,5,-1, 3,4,5,-1, ...]
```
> 错配方向：查询 0/1（y 批 0，合法窗是**空批** `[0,0)`）拿到的是 **x 批 1** 的 `j=0,1,2`；
> 查询 2/3（y 批 1，合法窗 `[0,3)`，而那三个点离 `(100,100)` 约 100 远 ⇒ 本该全空）拿到的是 **x 批 2** 的 `j=3,4,5`。
> 这正是题面 L605 禁止事项里那句"**禁止跨 batch 配对**"。`radius.cpp:223` 的 `xe = a.n` 是唯一原因。
> 同一份数据只把空批挪到中间（`E_empty_mid.txt`，`px=[0,3,3,6]`）差 **12** 元素；挪到末尾（`px=[0,3,6,6]`）差 **0** ——
> **这就是"本地从没发现它"的原因**：空批在末尾时后缀窗 `[6,6)` 恰好也是空的。

**(c) R2 / 契约 #5+#5b：`px≠py` 时按批内偏移剔除** — `cases/F_ign_pxne_py.txt`，`E=24`，差 **14** 元素

```
D=2 K=4 r=2.0 ign=1 fp16=0
px=[0, 4, 6]           # x 切成 2 批
py=[0, 2, 6]           # y 切成 2 批（同一点集，不同切分）
x = y = [(0,0),(0.5,0),(1,0),(1.5,0),(2,0),(2.5,0)]
want r1=[1,2,3,-1, 0,2,3,-1,  4,5,-1,-1,  4,5,-1,-1,  5,-1,-1,-1,  4,-1,-1,-1]
got  r1=[1,2,3, 4, 0,2,3, 4,  5,-1,-1,-1, 4,-1,-1,-1, 4,5,-1,-1,  4,5,-1,-1]
```
> 两处独立错误：查询 2（y 批 1，窗是 `[4,6)`）—— 真正的自配对 `j=i=2` 本来就不在窗里，
> 但 kernel 的 `(j-4)==(i-2)` 在 `j=4` 处成立，**平白剔掉一个合法邻居**（want `[4,5]` → got `[5]`）；
> 查询 4（y 批 1，`yb=py[1]=2`）—— 自配对 `j=i=4` 在窗里，`(j-4)==(4-2)` 要到 `j=6` 才成立 ⇒ **该剔的没剔**
> （want `[5]` → got `[4,5]`）。一个是假阴性、一个是假阳性，方向相反，正是"坐标系错位"的指纹。
> 对照组 `F_ign_pxeq_py.txt`（`px==py`）证明**这条剔除公式在 `px==py` 时是对的**，错的是"拿批内偏移当名字"。

### 3.3 实测表（`v115-suffixlocal` vs numpy 字面参考）

| 类别 | 用例数 | 与 numpy 参考的最大差数 | 结论 |
|---|---|---|---|
| D3（`D=3`） | 2 | **0** | 过。`D=3` 不是墙。 |
| FP16（`d2`/`d3`/大幅值） | 3 | **0** | 过。fp16 手写解码与 `RadiusDist2` 都对。 |
| KBIG（`K=64/128/256` 饱和） | 3 | **0** | 过。大 K 槽位算术与 first-K 截断都对。 |
| REXT（r=0 / 1e-3 / 1e9 / 1e-30） | 6 | **2** | **1 条会错**：`r=1e-30` 且有重合点（R3）。r=0/大 r 都对。 |
| EMPTYB（空 x 批 首/中/尾 + 空 y 批） | 4 | **24** | **2 条会错**：空批在首/中（R1）。末尾空批**碰巧**为 0。 |
| IGN_LOCAL（`ign=1`、`px≠py`） | 3 | **14** | **2 条会错**：`px≠py`（R2，其中 8 元素那条其实是窗的错）。`bx=1` 对照为 0。 |
| M1N1（`M=1` / `N=1` / 皆 1） | 3 | **0** | 过。`block_dim` 钳位与 `q0>=q1` 早退都对。 |
| NSHAPE（`N≫M` / `M≫N`） | 2 | **0** | 过（**只有正确性**；耗时未验证，见 §2 第 16 行）。 |
| BOUND（`M·K` = 32000 / 4e6） | 2 | **0** | 过。`E=4e6` 无越界写、无漏写槽；`E=32000` 逐元素 0 差。 |
| **合计** | **28** | **24** | **5/27 条与题面字面参考有差（22 条 0 差 + 1 条 hostsim-only 0 差）** |

同一批用例对 `v198-localj`（`row1` 改批内号）：差数 **24 / 16 / 12 / 10 / 6 / 2**，共 **6/27 条失败**
（比 v115 多一条 `E_empty_tail`）⇒ **`row1` 局部号这个方向在本地更差，不是解**。

### 3.4 两把尺子的交叉验证

| 尺子 | v115 | v198 | 一致性 |
|---|---|---|---|
| 尺子 1（oracle harness，逐元素枚举） | 5/27 有差：`D_r_tiny_dup 2`、`E_empty_first 24`、`E_empty_mid 12`、`F_ign_pxeq_py 8`、`F_ign_pxne_py 14` | 6/27 有差（+`E_empty_tail 6`） | 两条尺子的**失败集合完全相同** |
| 尺子 2（hostsim `ref_run` policy=`spec`，28 条全跑） | `files=28 passed=23 failed=5 loadfail=0` | `files=28 passed=22 failed=6 loadfail=0` | ✅ |
| 尺子 2'（policy=`suffixlocal`=16，即 v115 的语义） | `passed=27 failed=1`（只 `D_r_tiny_dup`） | `passed=23 failed=5` | **机械证明 v115 == 后缀窗+批内剔除**，无第三个隐藏差异 |

## 4. 如果用例 2 明天过了，最可能死在哪个用例上

我的答案是**条件式**的，因为"用例 2 怎么过的"直接决定下一道墙在哪 —— 但两种分支下都能指到具体行。
如果用例 2 是靠**把窗改闭（`radius.cpp:223` 的 `xe = a.n` → `px[b+1]`）+ 剔除改全局（`radius.cpp:133/141/149/157/168` 的
`(j-xb)==(i-yb)` → `j==i`）**过的，那么本地 5 条失败用例里有 4 条会**一起**变绿（`E_empty_first`/`E_empty_mid`/`F_ign_pxne_py`/
`F_ign_pxeq_py` 在 8 模型网格里的正确出口就是 `batch+global`），此时用例 3–8 里**唯一还会错**的是 **`r` 极小的用例**：
`op_host/radius.cpp:68` 把 `r*r` 算在 float32 里，`r=1e-30` 直接下溢成 `0.0f`，`op_kernel/radius.cpp:124` 的 `if (r2 > 0.0f)`
于是整段不扫，而题面 L493 写的是 `d2 <= r*r`、`d2=0` 的完全重合点**必须命中** —— 这是本地 8 模型网格里**唯一"八个模型全对不上"**
的类（其余 4 条都能在网格里找到正确出口），实测 2 元素差，最小输入只有 `x=[(0,0),(1,0)]`、`y=[(0,0)]`、`r=1e-30`。
**如果用例 2 是靠"把窗放宽"过的**（全量窗 `/v169`/`v12` 那条路，能 Pass 用例 1），那下一道墙会立刻提前、且比现在更隐蔽：
放宽后的窗**必然跨批配对**，正撞题面 L527/L601/L605 三处都明写的禁止项，`E_empty_first`（y 批 0 的两个查询拿到了
**x 批 1** 的点 `j=0,1,2`，而它们的合法窗是空批 `[0,0)`，24 元素差）就是它的精确反例，而这类错在 `bx==1` 的用例上（含已 Pass 的用例 1）**完全隐形**。
两条分支都救不掉的第三条是**时间墙**：查询是唯一并行轴（`radius.cpp:298-299` + `op_host/radius.cpp:71-76` 的
`block_dim = min(cores_aiv, m)`），扫描量是 `Σ_b |x_b|·|y_b|`、`bx==1` 时直接退化成 `M×N`，而题面 L527 的
`M × max_num_neighbors ≤ 4e6` **只约束 `M·K`、完全不约束 `M·N`** ⇒ `M=4e3, K=32, N=1e6` 是合法输入却要 4×10⁹ 次标量 GM 比较；
这一条本地没有任何时钟可证（`I_mk4e6` 只证明了不越界、不漏写），必须标**「未验证」**。按实测排序，
`D=3`/`fp16`/`K=64..256`/`M=N=1`/`N≫M`/`M≫N`/`E=4e6` 这 7 类共 15 条用例**逐元素差全 0**，可以放心排除 ——
**下一道墙不是数值精度，是"`r` 判据"与"批语义"这两处语义，加上一条未验证的时间墙。**

## 5. 复现命令（全部只读 `ops/`、`tools/`，产物只落 `build/genaudit/`）

```powershell
cd D:\cann_gcc_2026_mfg
$env:PYTHONIOENCODING='utf-8'

# 0) 题面行号本报告口径的复核（PASS = 27 条断言）
python build/_lead_stmtmap_check.py

# 1) 仓库自带的最严本地入口（37 条用例，8 模型网格）
python tools/contract_oracle.py --kernel ops/radius/v115-suffixlocal/op_kernel/radius.cpp `
  --strict --workdir build/genaudit/oracle_work `
  --json build/genaudit/oracle_v115.json --md build/genaudit/oracle_v115.md

# 2) 只造用例（28 条 -> build/genaudit/cases/*.txt，含 index.tsv）
python build/genaudit/audit.py --gen

# 3) 尺子 1：真编译真跑，逐元素枚举（27 条，E=4e6 那条自动跳过）
python build/genaudit/audit.py --run

# 4) 尺子 2：官方 run_matrix 机制交叉验证（28 条 × 2 个包 × 2 个 policy）
python build/genaudit/audit.py --hostsim
```

产物：`build/genaudit/cases/*.txt`（28 条 + `index.tsv`）、`build/genaudit/results.json`（含每条用例的
`diff/CAN/UNW/bn_ok/8 模型归属`）、`build/genaudit/work/{v115,v198,hs_v115,hs_v198}/`（生成的 `.cpp` 与 `.exe`）、
`build/genaudit/oracle_v115.{json,md}`。
