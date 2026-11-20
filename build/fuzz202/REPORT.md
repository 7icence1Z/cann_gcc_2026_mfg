# 04 Radius `v202-faithful` —— 随机对拍验证报告

> 生成时间 `2026-11-18 10:49:47`；本报告由 `python build/fuzz202/fuzz202.py` 自动生成，写入时断言 LF-only、无控制字符。

## §1 方法

### 1.1 被测对象与工具（全部 md5）

| 角色 | 路径 | md5 |
|---|---|---|
| 被测 kernel | `ops/radius/v202-faithful/op_kernel/radius.cpp` | `747C4F980C3046AFF3A94E1DAA0FB836` |
| IO 通路（未改动，私有副本） | `tools/radius_hostsim.py` | `F4F99CBFB0B6487509D80886DB162AD6` |
| 金标（本次扩展） | `build/fuzz202/ref_x.py` | `A654C4CFFB2F2ED3898D5C3D168FBC5A` |
| 题面独立复核参照（只读） | `build/stmtfresh/fresh_ref.py` | `0584EF4C9274E4DE3DF8DFE701C01083` |
| 用例/输出序列化（只用 IO，不用其语义） | `tools/radius_ref.py` | `7451A646E7C85C8993F1444273626FF2` |
| 编出来的私有 exe | `build/fuzz202/io/v202/build/radius_io.exe` | `D6FE582D87BE0D9312B11EEAF00DBF79` |
| 由 kernel 抽出的 CORE 源 | `build/fuzz202/io/v202/build/radius_io.cpp` | `67409E372FB082A4293A60168DDF2082` |

`[v202]` 在抽出的 CORE 源里存在 ⇒ 编出来的 exe 确实是本 kernel（不是别的变体/旧产物）。

⚠️ 两条身份口径：**exe 的 md5 不能跨次比较**——MinGW 的 PE 头带链接时间戳，同一个源重编一次 md5 就变（本次会话里同一份 CORE 源编出过 `E8FC99C7…`/`CB10B495…`/`3D48FA63…`，而 CORE 源 md5 始终不变）；**可比的身份是 CORE 源 md5**（`67409E372FB082A4293A60168DDF2082`），它由 kernel 源逐字抽出。另：`tools/radius_ref.py` 在本会话期间被别的 agent 改过多次（逐次 md5 见各次运行输出，本次为 `7451A646E7C85C8993F1444273626FF2`）；本脚本只用它的 `dump_case`/`load_out` 两个 IO 函数（不用其语义），且每次运行按当次版本重新 dump 用例⇒ 一次运行内部自洽。

### 1.2 命令逐字

编译（一次，`cwd=D:\cann_gcc_2026_mfg`，env 见下）：

```
set RADIUS_SEG=1
set RADIUS_BXMODE=1
set RADIUS_POLICY=suffixlocal
python build/fuzz202/io/v202/tools/radius_hostsim.py ^
  --kernel ops/radius/v202-faithful/op_kernel/radius.cpp ^
  --io-case build/fuzz202/io/cases/00000_A1_000.txt ^
  --io-out  build/fuzz202/io/v202/_build_out.txt --io-bn 1 --keep
```

每条用例（直接跑 exe，bn 可控）：

```
build/fuzz202/io/v202/build/radius_io.exe <case.txt> <out.txt> <bn>
```

总驱动：

```
python build/fuzz202/ref_x.py        # 金标自检
python build/fuzz202/fuzz202.py      # 全量网格
```

**为什么必须显式设 `RADIUS_SEG=1`/`RADIUS_BXMODE=1`**：`tools/radius_hostsim.py --all` 不带 `--seg` 时 `a.seg` 不按 `(bx>1)` 置位，所有 `if (a.seg)` 门控代码变成死代码（症状正是"两个包读数一模一样"）；另外 IO 模式下 `a.bx/a.by` 由 `G_SEG` 决定，`RADIUS_SEG=0` 会让 `a.by` 被写成 `c.B`（= bx），bx≠by 的用例会被静默改写。

**为什么用私有目录**：hostsim 的 `ROOT = dirname(dirname(__file__))`、`BUILD = ROOT/build`，把 `radius_hostsim.py` 复制到 `build/fuzz202/io/v202/tools/` 后exe 落在 `build/fuzz202/io/v202/build/radius_io.exe`，共享的 `build/radius_io.exe`全程未被读写（并发串味风险归零）。

### 1.3 金标

`build/fuzz202/ref_x.py` = `build/stmtfresh/fresh_ref.py` 的**扩展**（未改原文件）：

- 语义仍是题面字面读法：查询 `i` 用 `ptr_y` 二分定批 `b`（含空批，`max{b: ptr_y[b] <= i}`），扫 `[ptr_x[b], ptr_x[b+1])` 半开窗、升序、`d2 <= r*r`（含等号）、按扫描序取前 K、`row0=i`、`row1=` 全局 `j`、未命中 `(-1,-1)`、`ignore_same` 为真时剔全局 `j == i`。
- X1 增加了 `beyond=` 参数（`bx != by` 时题面未定义）：`empty` = 该查询整段 `(-1,-1)`；`clamp` = 扫最后一个 x 批。`fresh_ref` 在这种输入上直接 `IndexError`，判题机的 numpy 金标也会崩 ⇒ 这种输入**要么不存在于判题集，要么它的金标是 clamp 的**。
- X2 `r <= 0 ⇒ 整查询无命中`（题面 L271「r = 0 时无命中」+ 契约卡），`fresh_ref` 只按 L254 的 `d2 <= r*r` 会吐出重合点 —— 这是已知 T8 冲突，本报告用参数区分、并单独量化，**不计入不一致**。
- X3 第二套独立实现（对 j 向量化）：**3518/3518 用例逐元素相同**，不一致 0 条。
- 与 `fresh_ref` 的交叉验证（在 `fresh_ref` 有定义的域 `bx>=by` 且 `r>0` 上跑）：**1649/1649 用例逐元素相同**，不一致 0 条。

### 1.4 用例家族

| 家族 | 含义 | 是否进判决 |
|---|---|---|
| `A_bxeqby` | `bx == by`（题面自洽的多批核心） | 是 |
| `B_bxgtby` | `bx > by`（多出来的 x 批不可达，语义全定义） | 是 |
| `C_bxltby_defined` | `bx < by` 但 `ptr_y[bx] == M`（无查询落在越界批） | 是 |
| `S_special` | 手工构造（命中数 == k / k+1、空批、`m>n`、`n>m`、单批、`d2 == r*r`、`r=0`、`k>n` …） | 是 |
| `D_bxltby_beyond` | `bx < by` 且有查询落在 `b >= bx`（题面未定义） | 否（只测行为） |
| `E_bx1_bygt1` | `bx == 1` 且 `by > 1`（题面未定义） | 否（只测行为） |
| `F_ptr0_offspec` | `ptr_x[0] > 0`（题面钉死 `[0,N]`，违约输入） | 否（只测行为） |

### 1.5 夹具功率自检（变异对照，positive control）

零差结论只有在"夹具本来能看见错"时才有意义（AGENTS.md 8.3：本项目最危险的读数是两个包读数一模一样）。做法：把同一个 kernel 逐条打断**一个**语义点（每次只改一行），重新编私有 exe，在同一批 390 条用例（`A/B/C/S` 抽样：全部 `S` + 每 9 条取 1）上跑。

| 变异（只改这一处） | 预期 | 检出用例 | 逐元素差 | 变异后 exe 的 md5（本次运行指纹） |
|---|---|---|---|---|
| `suffix_xe_n` — window right end px[b+1] -> n  (the v115 suffix window) | 应被抓到 | **110/390** | 11966 | `C24530F597FEB5AC1B3BC8BB2D9C2732` |
| `fullscan_window` — window always [0,n) => pool = all points (the v169 full scan) | 应被抓到 | **157/390** | 24315 | `399FBE044C7897FE1E7F38C57E09E7D6` |
| `tiling_seg_off` — SetTiling: args_.seg = (bx>1) -> false  (kernel line 283) | 本地看不见 | **0/390** | 0 | `B5F0EB48D2723AF96F123155F0618F02` |
| `row1_local_j_minus_xb` — row1 = j - px[b]  (the v198/v191 "batch-local index" hypothesis) | 应被抓到 | **97/390** | 5084 | `FDFA5EF93400251F942C6D7BE0F6A993` |
| `r_strict_lt` — d2 <= r*r  ->  d2 < r*r   (the "<" reading; only boundary cases can see it) | 应被抓到 | **38/390** | 1127 | `B8C7BFD189E86C6936396231354C826D` |
| `fill_zero` — unfilled slot marker (-1,-1) -> (0,0)  (the "never write -1" classic) | 应被抓到 | **304/390** | 61816 | `14473D53098F2679BEBAA600B675494F` |
| `beyond_clamp` — query with b >= bx: empty window -> clamp to the last x batch | 应被抓到 | **4/390** | 24 | `ADB0A1EB426B7194C251F2523EB6268D` |

**应当被抓到的 6 个变异，6 个全部被同一批用例抓到**（未变异基线在这批上 0 条不一致）。
⇒ 上面的零差**不是**"夹具看不见差别"造成的：窗（后缀/全量）、`row1` 坐标系、`(-1,-1)` 填充、越界批的夹取、以及 `d2 <= r*r` 与 `<` 的差别，各自打断一行都会被同一批用例抓到。

⚠️ 有一个变异**故意**是本地看不见的：`args_.seg = (td.bx > 1u)`（`radius.cpp:283`，在 `SetTiling` 里）。因为 `tools/radius_hostsim.py` 的 IO 驱动**根本不调用 `SetTiling`/`Process`**，它自己拼 `RadiusCoreArgs` 再直接调 `RadiusRunRange`（`radius_hostsim.py:326-349`，`a.seg = (a.bx > 1)` 在 `:345`）⇒ 这一行在本地**永远不会执行**。这正是必须显式给 `RADIUS_SEG=1` 的原因，也是 §4 第 12 条那条未覆盖项。

## §2 覆盖统计

总用例 **3518** 条（判决域 2798 条 + 探针域 720 条）。

| 统计项 | 值 |
|---|---|
| 用例总数 | **3518** |
| `bx` 直方图 | 1:1143 2:687 3:690 4:426 5:231 7:341 |
| `by` 直方图 | 1:766 2:914 3:623 4:338 5:291 7:586 |
| `bx != by` | **2298** / 3518 |
| `bx > by` | 896 |
| `bx < by` | 1402 |
| `n != m` | **3450** |
| `n > m` | 2622 |
| `m > n` | 828 |
| `ptr_x != ptr_y` | **3506** |
| fp16 用例 | **1738** |
| fp32 用例 | 1780 |
| `ignore_same=True` | 1722 |
| `D=2` / `D=3` | 1760 / 1758 |
| `k` 直方图 | 1:499 2:542 3:478 4:511 7:1 8:501 15:1 16:472 31:1 32:506 64:2 128:2 256:2 |
| `r` 直方图 | 0:679 0.5:772 1:703 1.5:7 100:613 2:1 2.5:739 3:1 5:3 |
| 含空批（`ptr` 相邻相等）的用例 | 2166 |
| x 侧有全空批 | 915 |
| y 侧有空批 | 1741 |
| 单批（`bx==by==1`） | 433 |
| `k > n`（每查询槽位多于点数） | 474 |
| `r = 0` | 679 |
| bn 扫（`{1,3,7,40}` 输出逐字节比对） | 207 条用例，0 条不一致 |

`(bx, by)` 联合分布（只列出现过的）：

```
  bx=1 by=1 :  433   
  bx=1 by=2 :  340   <-- bx != by
  bx=1 by=3 :  115   <-- bx != by
  bx=1 by=5 :   60   <-- bx != by
  bx=1 by=7 :  195   <-- bx != by
  bx=2 by=1 :  134   <-- bx != by
  bx=2 by=2 :  214   
  bx=2 by=3 :  235   <-- bx != by
  bx=2 by=4 :    3   <-- bx != by
  bx=2 by=5 :  101   <-- bx != by
  bx=3 by=1 :  109   <-- bx != by
  bx=3 by=2 :  148   <-- bx != by
  bx=3 by=3 :  170   
  bx=3 by=4 :  103   <-- bx != by
  bx=3 by=7 :  160   <-- bx != by
  bx=4 by=1 :   90   <-- bx != by
  bx=4 by=2 :  111   <-- bx != by
  bx=4 by=3 :    3   <-- bx != by
  bx=4 by=4 :  132   
  bx=4 by=7 :   90   <-- bx != by
  bx=5 by=2 :    1   <-- bx != by
  bx=5 by=3 :  100   <-- bx != by
  bx=5 by=5 :  130   
  bx=7 by=2 :  100   <-- bx != by
  bx=7 by=4 :  100   <-- bx != by
  bx=7 by=7 :  141   
```

家族分布：

```
  A_bxeqby            1000
  B_bxgtby             970
  C_bxltby_defined     740
  D_bxltby_beyond      300
  E_bx1_bygt1          320
  F_ptr0_offspec       100
  S_special             88
```

## §3 结论

### 3.1 判决域（家族 `A` + `B` + `C` + `S`，共 2798 条）

**判决域 2798 条用例（`A` + `B` + `C` + `S`）全部逐元素零差。**即：在题面自洽的输入域内（`bx == by`、`bx > by`、以及 `bx < by` 但无查询落在越界批），`v202-faithful/op_kernel/radius.cpp` 与我们按题面字面读法写的独立金标**完全一致，一处不同都没有**。

⇒ **没有发现实现 bug。** 输出契约（`row0=i`、`row1=` 全局 `j`、`(-1,-1)` 填充、`E = M*K` 定槽位、first-K 按扫描序截断、`d2 <= r*r` 含等号、`r=0` 整段无命中、`ignore_same` 剔全局 `j == i`、多批只扫本批闭窗）在这 2798 条用例上逐元素成立。

### 3.2 逐家族

```
  A_bxeqby           n=1000  bad=0     OK
  B_bxgtby           n=970   bad=0     OK
  C_bxltby_defined   n=740   bad=0     OK
  D_bxltby_beyond    n=300   bad=53    MISMATCH
  E_bx1_bygt1        n=320   bad=174   MISMATCH
  F_ptr0_offspec     n=100   bad=12    MISMATCH
  S_special          n=88    bad=0     OK
```

### 3.3 探针域的实测行为（题面未定义，不构成 bug 判决）

`b >= bx` 这一格题面没定义，判题机的 numpy 金标在同一输入上会直接 `IndexError`。这里把三种可能的读法都算出来，看 kernel 实际跟哪一种：

- `empty`：该查询整段 `(-1,-1)`（kernel 的 `else { xb = 0; xe = 0; }`）
- `clamp`：夹到最后一个 x 批 `[px[bx-1], px[bx])`
- `full`：整个数组 `[0, N)`（= 无批划分，`v169` 的读法）

| 家族 | `bx` | 有 `b>=bx` 查询 | 条数 | ==`empty` | ==`clamp` | ==`full` |
|---|---|---|---|---|---|---|
| `D_bxltby_beyond` | `bx==1` | 是 | 150 | 97/150 | 150/150 | 150/150 |
| `D_bxltby_beyond` | `bx>1` | 是 | 150 | 150/150 | 102/150 | 79/150 |
| `E_bx1_bygt1` | `bx==1` | 是 | 310 | 136/310 | 310/310 | 310/310 |
| `E_bx1_bygt1` | `bx==1` | 否 | 10 | 10/10 | 10/10 | 10/10 |
| `F_ptr0_offspec` | `bx==1` | 是 | 15 | 6/15 | 12/15 | 15/15 |
| `F_ptr0_offspec` | `bx==1` | 否 | 15 | 12/15 | n/a | 15/15 |
| `F_ptr0_offspec` | `bx>1` | 是 | 11 | 11/11 | 9/11 | 7/11 |
| `F_ptr0_offspec` | `bx>1` | 否 | 59 | 59/59 | n/a | 41/59 |

读法（与源码逐字一致）：`v202` 的批门控是 `args_.seg = (td.bx > 1u)`（`op_kernel/radius.cpp:283`）。`seg` 关（`bx == 1`）时窗口被硬写成 `[0, N)`（`:223-235`，`if (a.seg)` 整块跳过）⇒ **`bx == 1` 时无论 `by` 是几、无论批号算成几，它都全量扫**；`seg` 开（`bx > 1`）时 `b >= bx` 走 `else { xb = 0; xe = 0; }` ⇒ 整查询 `(-1,-1)`。上表就是这个论断的实测：

- `E`（`bx == 1, by > 1`）：==`clamp` **320/320**、==`full` 也 320/320（`ptr_x[0] == 0` ⇒ clamp 与 full 同窗）⇒ 全量扫确认。
- `D` 里 `bx == 1` 那 150 条：同样 ==`clamp` 150/150。
- `D` 里 `bx > 1` 那 150 条：==`empty` **150/150** ⇒ 空窗确认。
- `F`（`ptr_x[0] > 0`，违约输入）：`bx > 1` 全部 ==`empty`（窗就是 `[px[b], px[b+1])`，前缀点本来就不进窗）；`bx == 1` 则 ==`full` **30/30**——而 ==`clamp` 只在"有 `b>=bx` 查询"的子集里有 12/15（余下 15 条 `bx==by`，`clamp` 那一栏是 `n/a`），因为 `px[0] > 0` 让 clamp 少了 `[0, px[0])` 那段前缀点。这就是"`bx==1` 等于扫全数组、而不是等于 clamp"的直接反例。

⇒ **同一份 kernel 在 `b >= bx` 这一格上有两套互不相容的行为**（`bx==1` ⇒ 全量扫、`bx>1` ⇒ 直接空）。它在 `bx == by` 的题面自洽域内永远不触发（所以判决域零差），但在 `bx != by` 时是一个真实的结构性不一致；是否算 bug 取决于题面（题面无定义，而判题金标大概率直接崩），故**不计入 §3 的判决**。

## §4 零差 ≠ 全对：仍然**没有覆盖**的输入组合

诚实清单（每一条都说明"为什么没覆盖"，不是"应该没事"）：

1. **`D = 1` 与 `D = 4` 全部没测。** 题面 L271 限定 `D ∈ {2, 3}`，kernel 也只实例化 `<2, *>` / `<3, *>`（`radius.cpp:311-317`），`RadiusDist2<DD,...>` 的步长就是模板参数 `DD`（`:95/:105`）；`tools/radius_hostsim.py` 的 IO 驱动对 `D ∉ {2,3}` 直接 `return 2`（编不出来也跑不了）。⇒ 若判题机真发 `D = 4`，kernel 会用步长 2 而算错 —— 但这在题面外，**这不是 bug，是未定义输入**。`D = 1` 同理。
2. **`N, M` 的量级没测到真机尺度**：本次 `n ≤ 5000`（8 条 `> 500`）、`m ≤ 200`（4 条 `> 60`）、`k ≤ 256`、`E ≤ 6400`。判题集可能到 `N = 1e6`、`E = 4e6`，`m*bid/bn` 分核、40 AIV 上的写粒度、GM 标量读的缓存行为都在那个尺度上，本地 hostsim（单进程、模拟 32 B 写粒度）测不到。
3. **`bn > 1` 只做了抽样**：207 条用例对 `bn ∈ {1,3,7,40}` 逐字节比对（0 条不一致）。真机 `blockDim` 与查询均分的关系仍只在这 207 条上被验证过。
4. **`bx < by` 且存在 `b >= bx`（家族 D）是题面未定义域**：我们只能测"kernel 干了什么"，不能判对错。判题机的 numpy 金标在同一输入上会 `IndexError`，所以这类形状**理论上不会出现在判题集**——除非判题机的实现是 clamp 的。
5. **`ptr_x[0] > 0` / `ptr_x[-1] != N` 这类违约输入**（家族 F）只做了 100 条探针；题面 L267 把单批形式钉死为 `[0, N]`，故不进判决。
6. **`k = 0` 与 `m = 0`（`E = 0`）没测**：kernel 在 `Process()` 里 `m<=0 || k==0` 直接 `return`（`radius.cpp:297-299`），而 hostsim 的 `run_kernel` 不走 `Process()`。`E = 0` 的输出是空文件，判题也不会有这种用例（`M ≥ 1`、`max_num_neighbors` 默认 32）。
7. **`x` 与 `y` 是同一块 GM 缓冲（`x == y` 指针）时没测**：hostsim 恒给两块独立缓冲；真机 host 侧 `ignSame` 还带"同一块显存"的门控。本 kernel 的 `ignSame` 只看属性（`radius.cpp:284`），所以在"同一点集但两块缓冲"时行为与题面一致，但"同一块缓冲"这条真机判据无法在本地复现。
8. **`r` 的极端值与 `r2` 下溢没测**：本报告只用 `r ∈ {0, 0.5, 1.0, 2.5, 100}`。`radius.cpp:129` 的门控是 `r > 0 || r2 > 0`，[v202] 专门加了 `r` 字段来救 `r2` 下溢；但 hostsim 的 IO 驱动**从不写 `a.r`**（`run_kernel` 只赋 `a.r2`），所以"`r > 0` 但 `r*r` 下溢为 0 ⇒ 必须仍然扫描"这条路径在本地**无法被执行到**，只能靠读代码确认（`r=1e-25` 这种输入不会出现在判题集）。
9. **bf16 没测**：题面说 bf16 用例由测试框架自行转 fp32 golden，kernel 侧没有 bf16 分支（只有 fp16/fp32 两条实例化）。
10. **`d2` 恰好并列（tie）时的顺序**：随机浮点几乎不出 tie；本次只有手写用例（`S7_edge_*`）覆盖了 `d2 == r*r` 的边界，板块内多条等距点的"扫描序 tie"由 `S11_dense_*`、`S12_allx_same` 覆盖（全重合点）。要更彻底需要专门的整数坐标网格。
11. **判题机真实形状仍然未知**：本报告只证明"实现 = 题面字面读法"，不证明"题面字面读法 = 判题机 `radius.py`"。后者是另一件事（见 §5）。
12. **`SetTiling` 与 `Process` 这两段（`radius.cpp:269-317`）在本地一次都没执行过。**`tools/radius_hostsim.py` 的 IO 驱动自己拼 `RadiusCoreArgs` 再直接调 `RadiusRunRange`（`radius_hostsim.py:326-349`），所以：`args_.seg = (td.bx > 1u)`（`:283`）、`args_.ignSame`（`:284`）、`args_.o1 = o0 + m*k`（`:285`）、`Process()` 的`m<=0 || k==0` 早退（`:297-299`）、`bn/bid` 合法性检查（`:302-304`）与`d3 = (td.d == 3u)` 分派（`:311-317`）**全部只被读过、没被执行过**。§1.5 的 `tiling_seg_off` 变异（把 `:283` 改成 `false`）在同一批用例上**检出 0 条**，正是这段代码没进 IO 通路的实证。⇒ 这些字段的正确性只能靠人工读代码（本次读法：与题面一致），本地无法给出执行级证据。

## §5 附：对"用例 2 只有 0.16875"的机制判断

先摆事实（`build/shotlog.tsv`，2026-11-18 的 22 炮，逐字抄读数）：

| 时间 | 包 | 用例 1 | 用例 2 |
|---|---|---|---|
| 00:00 | `v215-bxby` | WA 0.013542 12.797u | Skipped |
| 00:31 | `v202-faithful` | Pass 52.120u | WA 0.16875 15.963u |
| 01:01 | `v195-nearestk` | Pass 43.028u | WA 0.325 11.500u |
| 01:31 | `v198-localj` | Pass 40.431u | WA 0.2875 10.990u |
| 02:02 | `v218-wrapscan` | Pass 35.653u | WA 0.7125 11.507u |
| 02:32 | `v219-wraplocal` | Pass 46.740u | WA 0.325 17.513u |
| 03:02 | `v221-wrapsorted` | Pass 49.902u | WA 0.3625 19.090u |
| 03:32 | `v203-equalbatch` | Pass 57.002u | WA 0.21875 15.460u |
| 04:02 | `v222-wrapdistidx` | Pass 61.048u | WA 0.21875 26.747u |
| 04:32 | `v226-pxbatch` | Pass 38.810u | WA 0.40625 11.053u |
| 05:02 | `v229-pystart` | Pass 45.480u | WA 0.4125 16.897u |
| 05:32 | `v224-wrapequal` | Pass 54.901u | WA 0.29375 14.190u |
| 06:02 | `v232-nextstart` | Pass 38.677u | WA 0.39375 11.383u |
| 06:32 | `v233-lastk` | Pass 45.277u | WA 0.25 18.017u |
| 07:03 | `v236-dgeneric` | Pass 47.093u | WA 0.55625 17.290u |
| 07:33 | `v235-bxfallback` | Pass 50.454u | WA 0.61875 17.500u |
| 08:03 | `v218-wrapscan` | Pass 39.310u | WA 0.53125 10.160u |
| 08:59 | `v240-rnoquad` | WA 0.73438 52.568u | Skipped |
| 10:12 | `v242b-nofix3` | Compile Error | Skipped |
| 10:23 | `v236-dgeneric` | Pass 51.524u | WA 0.33125 18.023u |
| 10:34 | `v245-strictlt` | Pass 47.818u | WA 0.6125 16.033u |
| 10:39 | `v246-equalbatch` | Pass 52.984u | WA 0.35625 16.050u |

两条与本次对拍直接相关的读数：

- **用例 2 的非零读数 19 条，其中 19 条落在 `1/160` 网格上**（`p×160 ∈ ℤ`，本脚本现场核过），⇒ 分母稳定、跨炮可比；但 `v218-wrapscan` 同一份代码两次读到 `0.7125` 与 `0.53125`，⇒ **用例 2 的 shape 每次提交都重随机**，中间值只能否证、不能跨炮排序（AGENTS 纪律 2）。
- **至今没有一次 `1.0`**；最低读数 `0.16875`（`v202-faithful`），就是本节要解释的那个数。

**机制 1（最可能）：`0.16875` 是"池太小"的读数，不是实现缺陷。**

条件推理（前提写在明处，我不做绝对槽数换算）：

- **前提 P1**：用例 2 上 golden 的填充率 ≈ `159/160`（来源 `v186-fillrate` 读 `1/160`，按 `build/audit186` 的口径只取"比例"，且带它列出的 C1/C2 两个前提）。
- **前提 P2**：`bx == 1` ⇒ `args_.seg = (bx > 1) = false` ⇒ `xb = 0, xe = n`（`radius.cpp:222-235`）⇒ 此时 kernel = 全量扫。
- 在 P1+P2 下，若该 shape 是 `bx == 1`，则我们的候选池 ⊇ golden 的候选池 ⇒ `u ≥ 159/160` 且 `e ≈ 0` ⇒ `p = (u + r + 2e)/(2E) ≥ 0.4969`。
- 实测 `p = 0.16875 = 27/160` **远低于 0.4969** ⇒ 在 P1 下反证 P2 的前提为假 ⇒ **该 shape 满足 `bx ≥ 2`**（这把"用例 2 是多批"从推断变成硬结论；本条与"`by₂ ≥ 2`"独立）。
- `seg` 开着 ⇒ 闭窗只覆盖 `1/bx` 量级的点 ⇒ 代入 `p = 0.16875`、`e/E = 1/160` 得 **`u ≈ 0.325`**（这正是 `build/why325`/AGENTS 🔵 块对 `v202` 的定标），也就是"池只有 golden 池的 1/3"。

⇒ 结论：**在"实现 = 题面"这一点上，`0.16875` 与 §3 的零差不矛盾**——实现忠实于题面的闭窗，而判题机的 golden 在每个查询上看到的候选点**显著多于一个 x 批**（否则它的槽不可能有 2/3 我们填不上）。这与题面 L271/L308/L310「禁止跨 batch 配对」直接冲突 ⇒ **问题在"题面 vs 判题金标"，不在 kernel 代码**。

**机制 2（不分先后，只是另一条活着的解释）：我们对"查询落批"的映射与它不同。**

§3.2 的 `B_bxgtby`（970 条）与 `S_special` 里的空批用例证明 `searchsorted(py, i, right) - 1` 这一读法与"题面字面"逐元素一致，所以我只能保证"实现 = 题面"；**如果判题机的落批是 `i*By//M` 或别的**，它的池边界会与我们的闭窗错位 ⇒ 同样能压低 `u`。这条在本地无法区分（题面没有第三套口径可对），而 `v192-equalbatch`/`v203-equalbatch` 的实测（`0.21875`）也没到 `1.0`。

**看不出来的部分（诚实）**：`n`、`m`、`k`、`bx₂`、`by₂`、以及 golden 的"落批 + 扫描序 + `row1` 坐标系"这几项在本地都只能"照题面猜"，判题机不给。所以：**"这段代码有没有把题面实现错"我能给定论（没有）；"为什么判题机只给 0.16875"只能给上面两条候选机制，定案要靠一发打到 `1.0` 的炮。**

