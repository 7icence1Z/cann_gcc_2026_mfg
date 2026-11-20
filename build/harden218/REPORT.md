# v218-wrapscan 健壮性审计（harden218）

审计对象（只读，未改动任何 package 文件）：

| 文件 | 字节 | 行数 | md5 |
|---|---|---|---|
| `ops/radius/v218-wrapscan/op_kernel/radius.cpp` | 15040 | 335（LF=335, CRLF=0） | `B2B1D4F8AA337BFDFD45E0F6627F824A` |
| `ops/radius/v218-wrapscan/op_host/radius.cpp` | — | 128 | `F7C2757B5FD9BF91AF56F943F950F74E` |
| `ops/radius/v218-wrapscan/op_kernel/radius_tiling.h` | — | 20（40 B 的 tiling 结构，10 个字段） | — |
| `ops/radius/v218-wrapscan/op_kernel/tiling_key_radius.h` | — | 只注册 `C_DT_FLOAT`/`C_DT_FLOAT16` | — |

行号口径：`read` 工具 / `grep` / raw-LF（与 `AGENTS.md` 顶部「题面行号口径」同一套）。
**没有跑 `tools/radius_hostsim.py`**（它会写 `build/radius_*`，越出我的写域；且 `--io-case` 在 `:693-702` 拒收 `D ∉ {2,3}`）。

审计方法：我**不用**仓内任何模拟器，而是从 `radius.cpp` 里抽出 `[CORE-BEGIN]…[CORE-END]` 之间的纯 C++ 内核体
（`:39`-`:257`，不含任何 CANN 头），配一个 7 行文本 IO 驱动用 `g++ -O1 -std=c++17` 编译成 EXE 真跑，
再与 `tools/radius_ref.py` 的**两个不同参照**逐元素对比：

- `CELL_OWN` = `wrap-attrlocal-global-scan`（= v218 自己声称的语义格，用来证明 harness 没歪）；
- `CELL_STMT` = `dict(window=wrap, excl=global, jframe=global, order=scan, batch=py)`
  （**题面字面口径**；注意语义矩阵里**没有**这个格，只能手搭等价格，见 `run_tests.py:CELL_STMT`）。

证据文件（全部由我生成，UTF-8/LF）：

| 文件 | 内容 |
|---|---|
| `build/harden218/h218.py` | 内核抽取 + 编译 + 7 行 IO 驱动 + `--padn/--padval` 读越界哨兵；自动识别 `float r;` 决定要不要 `H218_HAS_R`（这样同一套驱动能跑 v218..v225） |
| `build/harden218/run_tests.py` | A–H 八组（基线 / d=4 / d=1 / 小 r / ignore_same / bx≠by / 退化 / K 边界） |
| `build/harden218/TESTLOG.md` | A–H 全部输出（136 行） |
| `build/harden218/run_probe2.py` | P1 `r²` 下溢边界、P2 v222 定长栈、P3 剔除基准随 `bx` 翻转 |
| `build/harden218/PROBE2LOG.md` | P1–P3 输出 |
| `build/harden218/run_probe3.py` | Q1 fp16 解码全 65536 位型穷举、Q2 fp16 端到端（inf/NaN/次正规） |
| `build/harden218/PROBE3LOG.md` | Q1–Q2 输出 |
| `build/harden218/DIFF_VARIANTS.md` + `diff_variants.py` | v218..v225 逐变体差异事实（上一轮） |

复现命令（三条都能独立跑，互不依赖）：

```
python build\harden218\run_tests.py       → build\harden218\TESTLOG.md
python build\harden218\run_probe2.py      → build\harden218\PROBE2LOG.md
python build\harden218\run_probe3.py      → build\harden218\PROBE3LOG.md
```

---

## §1 一句话结论

**在题面 `D∈{2,3}`、`r=1.0`、`bx==by`、`K≤32` 这四条本地已被钉死的假设之外，v218 有且只有三处会让它在 cases 3–8 上死掉：
①`by > bx` 时整段查询静默留空（`:231-238`）；②`ignore_same_index` 的剔除基准写成"批内号相等"而不是"全局号相等"，且它的行为随 `bx` 翻转（`:142/150/158/166/177` + `:228` + `:286`）；
③`d ∉ {2,3}` 时静默按 2 维算距离、`d==1` 时步长错并真读越界（`:314-320`）——三条**没有一条会崩**，全是静默算错/静默留空。**

按"严重度 × 触发概率"排序（三条都已在本地真跑出来，不是推演）：

| # | 致命点 | 行号 | 一句话后果 | 触发条件 | 本地证据 |
|---|---|---|---|---|---|
| 1 | 批号只由 `by` 前进、却拿去索引 `bx` | `radius.cpp:216` + `:231-238` | `by > bx` 时 `b ∈ [bx, by)` 的**全部查询整段 `(-1,-1)`**，不崩、静默 | `ptr_y` 的批数比 `ptr_x` 多 | `F1`：`18` 条查询里 `6` 条全空 |
| 2 | 剔除基准是批内号而非全局号，且 `seg=(bx>1)` 单变量同时控制"起批"与"剔除基准" | `:142/150/158/166/177`、`:219`、`:228`、`:286` | 漏剔自配对 `(i,i)` + 剔掉不该剔的点；**同一份 `x/y/ptr_y` 只改 `ptr_x` 划批，答案就变** | `ignore_same_index=1` 且 `px[b] != py[b]` | `P3a` 自配对 `0` → `P3b` 自配对 `10`；`F3` `72/144` 元素与本包自称的格不符 |
| 3 | `d3=(d==3)`，非 3 一律走 `DD=2` | `:314-320`（源头 `op_host:34`） | `d≥4`：只用前 2 维算距离 ⇒ 命中集合全错；`d==1`：步长当 2、**真读越界** | 判题给出 `D∉{2,3}` | `B3`：`6/12` 元素错（`got row1=[0,2,4,-1,…]` vs 真值全 `-1`）；`C1/C2`：`READ-OOB` |

**并列观察（不进 top-3，但要知道它们存在）**：

- **超时模型**：`seg` 打开时 pass 0 = `[px[b], n)`、pass 1 = `[0, px[b])`，**两段并集就是整个数组** ⇒ 每条查询最坏扫满 `n` 个点 ⇒ 总代价 `O(M·n)` 且**与批数无关**。
  命中稠密时 `cnt==k` 早退（`r=1.0` 的用例 1/2 就是这种情况，所以只有 µs 级）；**`r` 很小 + `n` 大 + `M` 大**时会退化成"每查询全表扫"。按题面 L271 的上界（`M·K ≤ 4e6`、`n ≤ 1e6`），`M·n` 最坏可达 `4e12` 量级（`K=1`）⇒ **cases 3–8 里只要有一条"大 n + 小 r"就必然 TLE**，而它与三条语义缺陷完全独立、修语义也救不回来。
- **`r²` 下溢**（`:125` 门控用 `r2` 而非 `r`）：`0 < r ≤ 2.6e-23` 时 `float32(r*r)=0` ⇒ 整段 `(-1,-1)`。机制成立、边界已实测（翻转点 `2.65e-23`），但**触发概率极低**。
- v218 血脉里的 v222 有 `kRadiusDistCap=128` 定长栈：`k≥129` 静默从"最近 K"退化成"扫描序前 K"（`P2`：`768/768` 元素差异）。**v218 本身没有这个限制**（`H` 组 `K=1/127/128/129/4096` 全 `0/0`）。
  ⚠️ `PROBE2LOG.md:32/34/38` 那三行把参照打印成了 `STATEMENT-LITERAL(wrap,excl=global)`，实际比的是 `CELL_DISTIDX`（`wrap` 的 distidx 格）——`run_probe2.py` 的 label 传参写错，**结论不受影响**（同一文件 `:39` 的汇总行是准的），但引用时别照抄那个 label。

---

## §2 硬假设表

排序 = 严重度 × 触发概率。`置信度`一栏写的是"我对这条结论本身的置信度"，不是触发概率。

| # | 文件:行号 | 假设 | 触发条件 | 后果 | 置信度 |
|---|---|---|---|---|---|
| H1 | `radius.cpp:216` `while ((b+1) < a.by && a.py[b+1] <= i) ++b;`<br>`radius.cpp:231-238` `if (b < a.bx) { xb=a.px[b]; xe=a.n; } else { xb=0; xe=0; }` | 查询批号 `b`（由 `ptr_y` 决定）可以直接索引 `ptr_x`，即 **`by ≤ bx`** 恒成立 | `ptr_y` 长于 `ptr_x`（`by > bx`）——**题面允许**：L267/L268 把 `ptr_x[Bx]=N`、`ptr_y[By]=M` 各自独立钉死，**从未要求 `Bx == By`**；但"查询属于哪个 x 批"在 `Bx≠By` 时**语义未定** | **静默**：`b ∈ [bx, by)` 的查询 `xb=xe=0` ⇒ `r2>0` 但两段长度都为 0 ⇒ `cnt=0` ⇒ 整段填 `(-1,-1)`。不崩、不 OOB | 高（代码路径确定 + `F1` 真跑） |
| H2 | `radius.cpp:142/150/158/166/177` `if (!(ignSame && ((j+0) - xb) == (i - yb)))`<br>`radius.cpp:219` `const int64_t yb = a.seg ? a.py[b] : 0;`<br>`radius.cpp:228`/`:286` `seg = (td.bx > 1u)` | 自剔除判据是 **批内号相等** `(j−px[b]) == (i−py[b])`，且等价于题面的全局 `j == i` | `ignore_same_index=1` 且存在 `b` 使 `px[b] != py[b]`。**题面 L271 原文：「`ignore_same_index` 用于 x 与 y 为同一点集时剔除自身配对」**——x/y 是两个独立输入、`ptr_x`/`ptr_y` 各自独立 ⇒ "同一点集但划批不同"是**合法输入** | **静默算错**：该剔的 `(i,i)` 漏剔（`d2=0 ≤ r²` 必命中，占一个槽）+ 一个不相干的 `j` 被错误剔除；**同一输入随 `bx` 变答案** | 高（`P3` 单变量实测 + 5 处代码一致 + **`radius_tiling.h:17` 自己的注释写的是"剔除 x **全局序号** == 查询**全局序号** 的配对"**，内核实现与自家注释不符） |
| H2b | 同上（pass 1 那一半） | `j < xb` 时 `(j−xb) < 0` 而 `(i−yb) ≥ 0` ⇒ 判据在第二段永远为假 | 任何 `xb > 0`（即 `seg` 打开且 `b ≥ 1`）且 `ignore_same=1` | **静默算错**：第二段 `[0, xb)` 里的自配对**结构上永不剔除** | 高（纯代数，`E1` 的 `got` 里能直接看到 `(2,2)…(5,5)` 四个自配对） |
| H3 | `radius.cpp:314-320` `const bool d3 = (td_.d == 3u); … if (d3) <3,..> else <2,..>` | `d ∈ {2,3}`；非 3 就按 2 维处理是"安全的兜底" | `d ≥ 4` 或 `d == 1`；`d==1` 的来路是 `op_host:34` `d = (GetDimNum()>1) ? GetDim(1) : 1` | `d≥4`：**静默算错**（第 3、4 维坐标完全没进 `d2`）；`d==1`：`RadiusDist2` 用 `p[j*2]` 取点 ⇒ **真读越界**（读出 `x` 之后的内存）+ 输出错 | 高（`B`/`C` 两组真跑，OOB 由 pad 哨兵证实） |
| H4 | `radius.cpp:125` `if (r2 > 0.0f) {`<br>`op_host:68` `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;` | 门控可以用 `r²` 代替 `r` | `0 < r ≤ 2.6e-23`（`r*r` 在 fp32 下溢为 0） | **静默算错**：整段 `(-1,-1)`，而真值应是"恰好重合的点命中" | 高（机制 + 边界实测 `2.6e-23 → 0`、`2.65e-23 → 1.4013e-45`） |
| H5 | `radius.cpp:286` `args_.seg = (td.bx > 1u);` | `bx` 一个变量可以同时决定"从哪起扫"和"用哪个坐标系剔除" | `bx == 1 && by > 1` | `seg=false` ⇒ `yb` 恒 0、`xb=0` ⇒ 该形状下"批内剔除"与"环绕起点"**双双失效**，语义静默退回全量升序 | 高（`F3` 实测 `72/144` 与本包声称的格不符；`P3` 是它的最小单变量证明） |
| H6 | `op_host:38-39` `if (bx<0) bx=0; if (by<0) by=0;` | `ptr_x`/`ptr_y` 至少 1 个元素 | `ptr_x` 或 `ptr_y` 形状为 `(0,)` | `bx=by=0` ⇒ `Process` 里 `b=0`、`seg` 关 ⇒ 一切按全局；**不会崩**（`by=0` 时 `:201` 的二分被跳过、`:216` 的推进被 `(b+1)<by` 挡住） | 中（未构造 `(0,)` 的 ptr；但代码路径可静态推导，且 `m=0` 同路径已实测 `G2` 干净） |
| H7 | `op_host:86-91` `InferShape`/`InferDataType` 是**空函数**，只 `return GRAPH_SUCCESS` | 输出 `(2, E)` 的 shape 由调用方给，不靠 InferShape | 判题框架若依赖 InferShape 分配 `out` | 若真依赖 ⇒ 输出为空/未分配 ⇒ 写越界或读回全 0 | 低（用例 1/2 在真机上读出了正确元素 ⇒ 现实里 `out` 是外部给的；但这条**从未被本地任何测试覆盖**，属结构性裸奔） |
| H8 | `tiling_key_radius.h` 只注册 `C_DT_FLOAT`/`C_DT_FLOAT16` | x 一定是 fp32/fp16 | 判题给 `bfloat16` | 图构建期失败（`ACLNN` 选不到 kernel），**不是内核问题**，该用例直接 0 | 中（没实跑，只是把 OpDef `:100/:104` 的 `DataType` 列表与 tpl 对了一遍） |

**以下是我没有发现的、且已经证伪/确认为安全的假设**（写出来是为了让下一个人别重挖）：

- `int32` 溢出：`slot = i*k`（`:122`）、`o1 = o0 + m*k`（`:288`）、`q0 = m*bid/bn`（`:309`）全是 `int64`；**而且题面 L271 把上界钉死了：「`M × max_num_neighbors ≤ 4000000`（输出槽位上界）」⇒ `E ≤ 4e6`、`2E` 个 `int64` = 64 MB** ⇒ 溢出**连理论可能都没有**。
- 32 B 写粒度 / `PipeBarrier` / `SyncAll` / UB 对齐：**v218 全程是纯标量 GM 读写，没有一条向量 API**。`Select-String` 实测：`DataCopy=0, PipeBarrier=0, Duplicate=0, TBuf/LocalTensor/GlobalTensor/AllocTensor/__ubuf__/SetAtomic/Mmad=0`，`SyncAll=1` 但那是 `:16` 的注释。⇒ 四条真机硬规则里，⑦⑧ 两条对它**不适用**，这是它比 v169..v208 那批"更安全"的地方。
- 1.5 KB 标量栈：v218 **没有**定长栈数组（`H` 组 `K=4096` 也 `0/0`），这条风险只属于 v222。
- `m=0` / `k=0`：`:300` 提前 return，不写任何字节（`G2`/`G3` 干净）。
- `n=0` / 空 x 批 / 空 y 批：`G1`/`G6`/`G7` 全 `0/0`，环绕两段的并集严格覆盖 `n` 个点。
- `r=-1` / `r=0` / `r=1e30`（`r²=+inf`）：`G4`/`G5` + `Q2-f16-r3e+38` 全 `0/0`，与题面 C3 一致。
- fp16 解码：`RadiusHalf2Float`（`:67-87`）**全 65536 个位型逐位等于 numpy float16，非 NaN 差异 `0/63490`，NaN 位型 `2046/2046` 仍是 NaN**；端到端把 `±inf`/`NaN`/最小次正规/`65504` 塞进 x、y 也 `0` 差（`Q1`/`Q2`）。

---

## §3 最小复现（每条都给命令 + 真实输出）

### T1（H1）`by > bx` ⇒ 整段静默留空 —— **造得出来，已真跑**

```
python build\harden218\run_tests.py       # F 组
```

`TESTLOG.md:83-87`：

```
F1-bx2-by3                 N=45    M=18    D=3  K=6     BX=2  BY=3  r=1.2        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
   bn=1 全空查询数 = 6 / 18
```

读法：`by=3 > bx=2` ⇒ `b=2` 那批 6 条查询 `xb=xe=0` ⇒ 全空。
它与 `CELL_OWN` 是 `0/0` 的原因是**参照格自己也这么干**（ref 的 `beyond='empty'`）⇒ 这说明的是"**题面没定义这个形状**"，
而不是"这个形状是对的"。`F2`（`bx=3, by=2`）同形状反向 `0/18` 全空 ⇒ **不对称，只在 `by>bx` 时触发**。

### T2（H2）剔除基准随 `bx` 翻转 —— **造得出来，已真跑，且是单变量**

```
python build\harden218\run_probe2.py       # P3 组
```

`PROBE2LOG.md:42-53`（**同一份 `x/y/ptr_y`，只改 `ptr_x`**）：

```
P3a-bx1-px[0,20]      BX=1  BY=2  r=0.01  ign=1
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 0/0
   bn=1 填充槽=0  其中 (row0==row1) 自配对槽=0 []
P3b-bx2-px[0,5,20]    BX=2  BY=2  r=0.01  ign=1
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 10/20
   bn=1 填充槽=10  其中 (row0==row1) 自配对槽=10 [(10, 10), (11, 11), ..., (19, 19)]
P3c-bx2-px[0,20,20]   BX=2  BY=2  r=0.01  ign=1
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 10/20
   bn=1 填充槽=10  其中 (row0==row1) 自配对槽=10 [(10, 10), ..., (19, 19)]
```

`r=0.01`、点是 20 个互不重合的点、`m=n=20`、`ptr_y=[0,10,20]` 固定不动。**只有 `ptr_x` 变了**：
`bx=1 ⇒ 自配对 0`，`bx=2 ⇒ 自配对 10`（`i∈[10,20)` 的自配对全部泄漏）。
`P3c` 把 `bx` 的第二批做成空批，结果与 `P3b` 逐位相同 ⇒ 证明差异**只来自"批号 b ≥ 1 ⇒ 剔除目标换成 `i−py[b]+px[b]`"**，与窗口/覆盖无关。

同一件事在"整包对整格"尺度上的表现（`TESTLOG.md:93-95`）：

```
F3-bx1-by3                N=45  M=18  D=3  K=6  BX=1  BY=3  r=1.2  ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 72/144  bn3 72/144  bn7 72/144  bn40 72/144
```

`bx==1` 时 `seg=false` ⇒ `yb=0` ⇒ 判据退化成全局 `j==i`；`bx==2` 时才是批内号。
⇒ **同一个 kernel 在"x 分 1 批/3 批"两种划法下用的不是同一套剔除语义，且两套里必有一套错。**

### T3（H2b）pass 1 的自配对结构上剔不掉 —— **造得出来，已真跑**

```
python build\harden218\run_tests.py       # E 组
```

`TESTLOG.md:73-80`：

```
E1-ign-wrap     N=10  M=6  D=2  K=4  BX=2  BY=2  r=2  ign=1
   vs wrap-attrlocal-global-scan       bn1 0/0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 4/4
   got 里 (row0==row1) 的自配对槽: [(2, 2), (3, 3), (4, 4), (5, 5)]
```

⚠️ 诚实标注：**这四个自配对同时也是 `CELL_OWN`（attrlocal 基准）的产物** ⇒ 单看这一格不能把它算作"比本包自称语义更多的 bug"。
它的独立价值在代数上：`j < xb ⇒ (j−xb) < 0 ≤ (i−yb)` ⇒ 第二段永不剔除（`xb>0` 时）。这一点 H2 的修法（全局号）**顺带**修掉。

### T4（H3）`d=4` 静默按 2 维算 —— **造得出来，已真跑**

```
python build\harden218\run_tests.py       # B 组
```

`TESTLOG.md:31-35`（`D=4`，构造上让第 3、4 维把距离推到 `r` 之外）：

```
B3-d4-confined             N=6     M=3     D=4  K=8     BX=2  BY=2  r=0.5  ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 6/12
   got row1(bn=1) = [0, 2, 4, -1, -1, -1, -1, -1, 1, -1, -1, -1, -1, -1, -1, -1, 4, 0, 2, -1, -1, -1, -1, -1]
   want(CELL_OWN) = [-1, -1, ...]（全空）
```

`B1`/`B2` 是 `53/53`、`66/66`（随机 `d=4` 全错）⇒ 不是边界噪声，是**第 3、4 维根本没读**。

### T5（H3）`d=1` 真读越界 —— **造得出来，已真跑**

```
python build\harden218\run_tests.py       # C 组
```

`TESTLOG.md:38-43`：

```
C1-d1   N=12  M=4  D=1  K=6  BX=1  BY=1  r=0.8  ign=0
   vs wrap-attrlocal-global-scan       bn1 18/27  bn3 18/27  bn7 18/21  bn40 18/21
   x-past-end read: READ-OOB
C2-d1-multi  N=40  M=13  D=1  BX=2  BY=2  r=0.8  ign=1
   vs wrap-attrlocal-global-scan       bn1 38/49  ....  44/67
   x-past-end read: READ-OOB
```

`READ-OOB` 的判据：我在 `x` 之后追加 `--padn` 个哨兵（`padval=424242`），跑两次只改哨兵值，**输出变了** ⇒ 证明读到了 `x` 之外。
`A` 组同结构（`d=2/3`）全是 `clean` ⇒ 哨兵本身没误报。

### T6（H4）`r²` 下溢 —— **造得出来，已真跑，边界已钉死**

```
python build\harden218\run_probe2.py      # P1 组
```

`PROBE2LOG.md:14-19`（`x[0]` 与 `y[0]` 完全重合 ⇒ 真值一定有 1 个命中）：

```
P1-r2p6em23    r=2.6e-23   float32(r*r)=0            r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r2p65em23   r=2.65e-23  float32(r*r)=1.4013e-45   r2>0 ? True   kernel row1=[0, -1, -1, -1]
```

⇒ **翻转点在 `r ≈ 2.6e-23`（= 2⁻⁷⁵）**，与 `sqrt(FLT_MIN)` 的理论值 `1.084e-19` 不同（因为 `r*r` 落在次正规区而不是下溢到 0），已实测确认：

- `r ≤ 2.6e-23` ⇒ `r2 = 0` ⇒ 门控关 ⇒ 全空（错）；
- `r ≥ 2.65e-23` ⇒ `r2 = 1.4013e-45`（最小次正规） ⇒ 门控开 ⇒ **对**（`0/0`）。

### T7（H1/H5 的上界）`bx != by` 的其余组合 —— **造得出来，已真跑**

- `bx=3, by=2`（`F2`）：`0/18` 全空，`0/0` vs 参照 ⇒ 安全（`b` 最大到 1 < 3）。
- `bx==by` 任意值（`A3`/`A4`/`A5`/`A6`，`BX=BY=2/3/4`）：全 `0/0`。
⇒ **只有 `by > bx` 这一支坏**，`bx > by` 与 `bx == by` 都是对的。

### T8（Q1）fp16 解码穷举 —— **造得出来，已真跑**

```
python build\harden218\run_probe3.py      # Q1 组
```

`PROBE3LOG.md`：

```
## Q1  RadiusHalf2Float 全 65536 位型逐位对比 numpy float16
   非 NaN 位型中不一致个数        = 0 / 63490
   NaN 位型(2046 个)中解码也是 NaN = 2046 / 2046
   最小次正规 0x0001 -> 0x33800000 (5.960464478e-08)
   最大正规 0x7bff -> 0x477fe000 (65504)
   +inf        0x7c00 -> 0x7f800000 (inf)
```

⇒ 手写次正规循环（`:67-87`）**没有 bug**，这条风险彻底关闭，不用再挖。

### 造不出来的（并说明为什么）

| 项 | 为什么本地造不出来 |
|---|---|
| `bfloat16` 输入（H8） | `op_host:100/:104` 的 `DataType` 列表与 `tiling_key_radius.h` 都只含 `DT_FLOAT/DT_FLOAT16`。要造它必须先改 OpDef，而我的写域只有 `build/harden218/`。且它失败在**图构建期**，不是内核行为，用 C++ 抽取法看不到。 |
| 真 32 B 粒度 / 真机栈 / TLE | 我抽出来的是纯标量 C++，没有向量单元、没有 UB、没有多核时序 ⇒ 真机行为只能真机验（好在 v218 **零向量 API**，见 §2 的证伪项，风险面很小）。 |
| `ptr_x`/`ptr_y` 形状为 `(0,)`（H6） | `radius_ref.gen_case` 硬性要求 `ptr_*` 至少 2 个元素（`ValueError: ptr_x/ptr_y need at least 2 entries`）。要造只能手搓 7 行 IO 文件、跳过 ref 的 `dump_case`；我判断**收益不值得**（`m=0` 同一路径已实测干净，且 `:201`/`:216` 都有 `by>0` 守卫）。要用 det 方式确认的话，这是给下一个人的最小任务。 |
| cases 3–8 的真 shape | 只有提交才知道（判题遇首个失败即停 ⇒ 现在全是 `Skipped`）。**这是本报告最大的不确定性来源**，见 §6。 |

---

## §4 补丁建议（只有 diff 草稿 + 行号，**我没有改任何 package 文件**）

> 每条都标了「零成本/有成本」和「会不会影响用例 1/2 的现有读数」。
> **关键前提**：用例 1 是 `bx₁ = by₁ = 1`（`v215-bxby` 实测 `matched=65`）⇒ 任何在 `bx==1 && by==1` 下退化为"`xb=0, yb=0, seg=false`"的补丁，对用例 1 **逐位不变**。
> 用例 2 是 `bx₂ ≥ 2 且 by₂ ≥ 2`（`v202` 的 `by>1` 门控确实打开过），但**两者是否相等未知** ⇒ 下面凡是动批数关系的补丁，对用例 2 都是"可能变"。

### P-A（修 H3，最小、零成本）—— 让 `d ∉ {2,3}` **失败得响亮**，而不是静默算错

`op_host/radius.cpp:34` 之后插入：

```diff
         int64_t d = (shape_x->GetStorageShape().GetDimNum() > 1) ? shape_x->GetStorageShape().GetDim(1) : 1;
+        // d=1 会让 kernel 用 DD=2 的步长读 x（真读越界）；d>=4 会丢掉第 3、4 维的坐标。
+        // 题面 L271 只承诺 D in {2,3}；越界时宁可让图构建期失败，也不要静默算错。
+        if (d != 2 && d != 3) {
+            return ge::GRAPH_FAILED;
+        }
```

- 成本：**零**（图构建期一条比较，内核一行没动）。
- 用例 1/2：**逐位不变**（`d∈{2,3}` 必经；且这一步在 `GetTilingData` 之前，连 tiling 都没写）。
- 门禁：**S6 不受影响**（内核字面零改动 ⇒ 仍是 `wrap-attrlocal-global-scan` 逐元素全等）。
- 局限：它把"静默错"换成"该用例 0 分"，**分数上等价**；价值在于诊断（能区分"我们算错了"和"我们直接没跑"）。

### P-A′（真支持 d=4）—— 有成本，只在你想吃 `D=4` 时做

改 4 处：`:91` 加 `float y3` 形参、`:107-110` 后加 `if (DD == 4) { float a3 = p[3] - y3; d2 = d2 + a3*a3; }`（fp16 分支同理，`:97-100` 后加一段）、`:117-121` 加 `float y3` 形参、`:240-254` 加 `y3` 读取、`:314-320` 加 `d==4` 两路分派。

- 运行期成本：**DD∈{2,3} 路径逐位相同且零额外指令**（`DD` 是编译期常量，`if (DD==4)` 被完全消掉）。
- 成本只有：多 2 个模板实例（`.text` 变大，但本包才 15 KB，离 390 KB 悬崖极远）+ `Process()` 里多一条 `d==4` 比较（每核一次）。
- 用例 1/2：**不变**（`d=3` ⇒ `d3` 为真 ⇒ 走原分支）。
- ⚠️ 但按 `AGENTS.md` 10:06 新规，**S6 必须与语义矩阵某一格逐元素全等**；`radius_ref` 没有 `d=4` 的维度格（它只算 `D∈{2,3}`）⇒ 这个补丁会让门禁"无法证明"，得先决定口径。

### P-B（修 H2 + H2b，5 处 × 1 行，零成本且**更快**）

```diff
--- a/op_kernel/radius.cpp
@@ :142 @@
-                if (!(ignSame && ((j + 0) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 0) == i)) {
@@ :150
-                if (!(ignSame && ((j + 1) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 1) == i)) {
@@ :158
-                if (!(ignSame && ((j + 2) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 2) == i)) {
@@ :166
-                if (!(ignSame && ((j + 3) - xb) == (i - yb))) {
+                if (!(ignSame && (j + 3) == i)) {
@@ :177
-                if (!(ignSame && (j - xb) == (i - yb))) {
+                if (!(ignSame && j == i)) {
```

配套：`:117-121` 的 `int64_t yb` 形参变成未用（建议直接删形参 + 改 `:255` 的调用点，或加 `(void)yb;`），`:219` 的 `yb` 可留可删。

- 依据：题面 **L279**「`ignore_same_index` … 跳过 `j == i` 的索引对」——**全局号**，不是批内号（`AGENTS.md` §0 顶部已把 L254 括号那条歧义钉死为全局号）。
  第二条独立依据：**本包自己的 `radius_tiling.h:17` 注释就写着「1 = 剔除 x **全局序号** == 查询**全局序号** 的配对」** ⇒ 这是实现偏离自家契约，不是"两种读法都行"。
- 成本：**负成本**（少一次减法，5 个热路径点）。风险面：`xb`/`yb` 从剔除判据里彻底消失 ⇒ 剔除语义不再受 `bx`/`by` 影响（这正是要的）。
- 用例 1：**逐位不变**（构造性：`bx₁=by₁=1 ⇒ seg=false ⇒ xb=0, yb=0 ⇒ (j−0)==(i−0)` 恒等于 `j==i`）。已用 `A` 组 + `E1` 双层验证（改前 `0/0` vs `CELL_OWN`，改后应变成 `0/0` vs `CELL_STMT`）。
- 用例 2：**若 `ignore_same_index=0` 则逐位不变；若 =1 则读数会变**——这正是本补丁的目的。`AGENTS.md` 已记 `ign` 在用例 2 上只值 `0.006`（`v169` vs `v185`）⇒ 预期变化很小，**风险低但非零**。
- ⚠️ 门禁：语义矩阵里**没有** `wrap + excl=global` 这一格（只有 `wrap-attrlocal-global/local-scan`）⇒ 按 10:06 新规这条补丁会 **S6 FAIL**。要么先补格（`tools/radius_ref.py` 已冻结，需单独评估），要么按 10:06 的先例（`v242b-nofix3`）**退掉这处修复再发**。

### P-C（修 H5，1 行，零成本）

```diff
@@ :286
-        args_.seg = (td.bx > 1u);
+        args_.seg = (td.bx > 1u || td.by > 1u);
```

- 效果：`bx==1 && by>1` 时 `seg` 打开 ⇒ `xb = px[0] = 0`（题面 L268 钉死单批传 `[0,N]`）⇒ **扫描窗不变**，唯一变化是 `yb = py[b]` 不再是 0 ⇒ 剔除目标变成 `i−py[b]+0`。也就是说这条补丁**只动剔除基准，不动窗口**，是打 H5 的单变量刀。
- 用例 1：**逐位不变**（`bx₁=by₁=1` ⇒ 两个条件都假 ⇒ `seg=false` 不变）。
- 用例 2：`bx₂>1` 时逐位不变（本来就 `seg=true`）；**若 `bx₂==1 && by₂>1` 则会变读数**（窗不变、只动 `ign`）。
- 与 P-B 的关系：**二选一，不要叠加**。P-B 是"照题面改全局号"（彻底、但与矩阵格不符）；P-C 是"让批内号在 `bx==1` 时也生效"（保守、但仍是批内号，题面 L279 不认）。我推荐 **P-B**，P-C 留作"如果 P-B 门禁过不去"的后备。

### P-D（修 H1，2 行，零成本，二选一）

D1「诊断式」：`op_host/radius.cpp:39` 后插入 `if (bx != by) { return ge::GRAPH_FAILED; }`
D2「兜底式」：`:231-238` 里把 else 分支改成复用最后一个 x 批

```diff
@@ :232-238
         if (a.seg) {
             if (b < a.bx) {
                 xb = a.px[b];
                 xe = a.n;
             } else {
-                xb = 0;
-                xe = 0;
+                // by > bx：题面对"y 批多于 x 批"没有定义。宁可复用最后一个 x 批，也不要静默留空。
+                xb = a.px[a.bx - 1];
+                xe = a.n;
             }
         }
```

- `a.bx >= 1` 由 `op_host:38` 的钳位保证（`bx<0` 时置 0，但 `bx` 的来源是 `Dim-1`，`Dim≥1` 时 `bx≥0`… ⚠️ 若 `bx` 真的为 0 则 `a.px[-1]` 越界 ⇒ D2 必须写成 `xb = a.px[(a.bx > 0) ? (a.bx - 1) : 0];`）。
- 用例 1：**逐位不变**（`b < bx` 恒成立，else 分支不可达）。
- 用例 2：**若 `bx₂ == by₂` 则逐位不变；否则变读数**。由"用例 2 的 `u ≈ 1`（填满 `99.375%`）⇒ 不存在整段空批 ⇒ `by₂ ≤ bx₂`"这条反推，**大概率不变**（顺带说：`by₂ > bx₂` 时 `u` 会掉一大块，`0.7125` 的读数与 `u≈1` 就不自洽了）。
- 门禁：`radius_ref` 的 `beyond` 只有 `empty`/`clamp` 等档，**这个"复用末批"的口径不在 v218 那一格里** ⇒ **S6 会 FAIL**，同 P-B 的处置。

### P-E（修 H4，4 行，零成本，**不动共享 tiling 头**）

`radius_tiling.h` 里 `float r;`（`:19`）**本来就在**、`op_host:65` 也**已经在写** `tiling->r = r`，只是内核从不读它（`SetTiling` 里 `args_.r2 = td.r2;` 之后就没下文了）。所以：

```diff
--- a/op_kernel/radius.cpp
@@ :39-57（RadiusCoreArgs 里）
     bool seg = false;
+    bool rPos = false;      // r > 0（用 r 而不是 r2 判"要不要扫"，见 P-E）
@@ :280（SetTiling）
     args_.r2 = td.r2;
+    args_.rPos = (td_.r > 0.0f);
@@ :120-121（RadiusScanQuery 形参）
                                        float r2, int64_t k, bool ignSame,
+                                       bool rPos,
                                        __gm__ int64_t *o0, __gm__ int64_t *o1) {
@@ :125
-    if (r2 > 0.0f) {
+    if (r2 > 0.0f || rPos) {
@@ :255
-        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
+        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.rPos, a.o0, a.o1);
```

- 关键点：`RadiusCoreArgs` 是**内核私有结构**（不在 `radius_tiling.h` 里）⇒ 不碰 4 个上传文件中的 tiling 头，`radius_tiling.h` 字节数不变。
- 语义正确性：`r>0 但 r²==0` 时门控打开、`r2=0` ⇒ 只有 `d2 <= 0`（精确重合）才命中 ⇒ 正好是"fp32 下 `d2 <= r*r`"的字面行为，**不引入额外命中**。
- 用例 1/2：**逐位不变**（`r=1.0 ⇒ r2=1>0` 且 `rPos=true`，短路第一项就够；只有当 `r2==0 && r>0` 时行为才变，`r=1.0`/`r=0` 都碰不到）。
- 成本：每条查询一次 `||` 比较，**零可测成本**。

### 不建议做的

- ❌ "为了避开 `by>bx` 就无条件把 `seg` 关掉"：那会连 `bx>1` 的批内剔除一起废掉，等于把 H2 的修复空间也一起埋了。
- ❌ "把 `xe` 从 `a.n` 改成 `px[b+1]`"：那是 v202 闭窗，实测 `0.16875`，已否。
- ❌ "在 `Process()` 里给 `d` 加 `d==1` 特判走 DD=1 模板"：`RadiusDist2` 的 `p[j*DD]` 会被实例化成 `p[j*1]`，但 `read p[1]`（第二维）仍然越界 ⇒ 必须像 P-A′ 那样把 `a1` 也挡掉，不能只改步长。

---

## §5 已经确认的边界（下一任别再挖）

1. 本地 `519` 条语料：`bx == by` **519/519**；`by > 1` 只有 **17** 条；`K ≤ 32`；`d = 3`；`r = 1.0`。（`build/covermatrix/REPORT.md`）
2. `workspace_bytes` 必须严格 `0`：`op_host:79-80` `currentWorkspace[0] = 0` **写对了**，本包没有任何 UB / `SyncAll`，不需要退。
3. 数值路径（`D=2/3`、`fp16/fp32` 解码、`d2 <= r2`）**已穷举/逐位验证完毕**（本报告 `T8`/`Q2`）：`RadiusHalf2Float` 全 65536 位型 `0` 差异；`±inf`/`NaN`/次正规端到端 `0` 差异。**不要再花时间在 fp16 解码上。**
4. `K` 无上界问题（`H` 组 `K=1/127/128/129/4096` 全 `0/0`）：v218 **没有** v222 那个 `kRadiusDistCap=128` 的定长栈。
5. 退化形状干净：`n=0`、`m=0`、`k=0`、空 x 批、空 y 批、`r=0`、`r=1e30`（`r²=+inf`）——`G` 组全 `0/0`，无崩、无 OOB。**注意其中一半不在契约范围内**：题面 L271 写的是 `N, M ∈ [1, 1000000]`、`r ≥ 0` ⇒ `n=0`/`m=0`/`r<0` 判题不会给，这几条属**防御性验证**，结论是"即使违约也不崩"，**不要再花时间加保护**。
6. `bx > by` 与 `bx == by` 都正确；`bx < by` 才有 H1。
7. 真机硬规则里的「32 B 写粒度」「`PipeBarrier<PIPE_V>`」「`SyncAll` 只在最外层」**对 v218 不适用**（零向量 API、零跨核通信），见 §2 证伪项。

---

## §6 建议派给别人验证的三件事（按价值排序）

1. **【最高价值】量 cases 3–8 的 shape（`d` / `K` / `Bx` / `By` / 是否 fp16 / `r`）**。
   本报告 top-3 的**触发概率**全部压在这些未知量上：`d∉{2,3}` 只在判题违背题面 L271 时才咬人；`by>bx` 和 `ignore_same` 只在批数/点云配置变化时才咬人。
   现在 cases 3–8 全 `Skipped`（判题遇首个失败即停），所以**任何一炮语义修复都到不了它们**。可行的量法：一发 `matched = 常量 + f(shape)` 的仪器炮（`v196/v197/v215` 的路子），或先从判题 API 的逐用例耗时反推规模。**注意我不许提交，这条只能别人做。**
2. **【交叉核对】v219..v227 是否继承了 H1/H2/H3**。我只对 v218 做了真跑；`DIFF_VARIANTS.md` 里已有逐变体差异，但**没有把"这三处硬假设 × 8 个包"做成表**。
   其中 H3（`d` 分派）与 H2（剔除式）是**逐字复制**的高危项，H1（`bx<by`）要看各包有没有改 `xe`。
   建议一个 agent 只做一张 grep 表（每包 3 个行号 + 是否原样），不做语义判断。
3. **【门禁口径】P-B / P-D 与"语义矩阵必须有对应格"的冲突**。
   10:06 新规要求 S6 = 与某一格逐元素全等，而 `wrap + excl=global`、`"by>bx 复用末批"` 都**没有格**。
   要么先在冻结的 `tools/radius_ref.py` 里补格（需单独评估），要么按 `v242b-nofix3` 的先例"退掉修复再发"。
   **这决定了 P-B/P-D 能不能变成一发真炮**，不是我一个只读 agent 能定的。

---

*本报告由 `harden218` 生成；所有数字都来自 `build/harden218/` 下可重跑的三个脚本；未修改 `ops/`、`tools/`、`data/`、`build/` 以外的任何文件。*
