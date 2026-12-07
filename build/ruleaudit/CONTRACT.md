# 04 点云计算：Radius —— 赛题契约逐条读死（raw-LF 行号）

> 作者 `ruleaudit`；基线 `ops/radius/v2552-us4all`（kernel md5 `e39bace169823f9a09a3918fc3637869`）。
> 本文件只做一件事：把 `data/statements.md` **04 Radius 段（raw-LF L242–L310）** 里与实现有关的每句原文
> 抄下来，拆成「它禁止什么 / 它不禁止什么」。**不含未标源的外部情报。**

## 0. 口径与一条勘误（**先读，否则整表错位**）

`data/statements.md` 换行是 `\r\r\n`，同一份文件两套行号：

| 读法 | 04 Radius 段 | 用不用 |
|---|---|---|
| `read` / `grep` / `open(..., newline='')`（**raw-LF**） | **L242–L310** | ✅ 本文件全用这套 |
| `io.open(...).read()`（universal newline，裸 CR 也断行） | L470–L604 | ❌ 禁用 |

**实测核对**（`evidence/_map.py` 输出，raw 990 行 / universal 1916 行）：

| 内容 | raw-LF | io.open | 差 |
|---|---|---|---|
| BallQuery 的禁止事项（六条） | **L239** | L466 | **+227** |
| `收满 max_num_neighbors 后停止…` | **L255** | L494 | +239 |
| `维度约束：N, M ∈ [1, 1000000] …` | **L271** | L526 | +255 |
| Radius 的禁止事项（四条） | **L310** | L604 | +294 |

### ⚠️ 勘误 1：`L467` 口径那条锚点不是 Radius 的

任务里给的四个锚点（io.open 口径 **L467 / L495 / L527 / L605**，各自偏一行，实为 466/494/526/604）
里的第一个 —— **「禁止回退到 CPU，禁止改成按距离排序的最近邻 TopK，禁止把严格小于改成小于等于…」**
—— 属于 **03 点云计算：BallQuery**（该段 raw-LF L165–L241），**不是 04 Radius**。逐字证据：

- `grep '^## \d\d '`：`165: ## 03 点云计算：BallQuery`、`242: ## 04 点云计算：Radius`；
- 那六条禁止事项里的词是 **`nsample`**、**`严格小于`**（BallQuery 用 `<`），而 Radius 用的是
  **`max_num_neighbors`**、**`d2 <= r*r`**（含等号）。两套语义**方向相反**，直接照抄会把
  「`<` 不许改成 `<=`」错安到「判定式本来就是 `<=`」的 04 上 —— 正好是 C05 要防的反向错误。

**04 自己的禁止事项在 L310（四条）**，且 04 段里**不存在**「不能靠固定输出、跳过参考点或漏掉部分查询
来缩短时延」这句话（那是 BallQuery L237）。Radius 的等价约束只能由 **L255 + L269 + L271** 三句合成（见 C13）。

---

## 1. 逐条契约表（全部出自 L242–L310）

「禁止」= 违反即语义错（索引输出要求与 golden **逐位一致**，L291）。
「不禁止」= 原文**没有**禁、因而属于合法设计空间。**推断处标 `[推断]`；非题面来源标 `[平台]`。**

| # | 行号 | 原文（逐字） | 禁止什么 | 不禁止什么 |
|---|---|---|---|---|
| C01 | L247 | 「本算子与 pyg_lib.ops.radius 对应（邻居成员语义一致）；输出顺序由赛题扫描序契约定义，见维度约束。」 | 禁止拿 pyg-lib 的实际顺序当依据（它 `sorted=false` 且是 KD-tree） | 只要求**成员集合**与 pyg-lib 一致；**顺序**由本题自定契约接管 |
| C02 | L252 | 「对每个查询点 y[i]（按 i 升序）：」 | 「按 i 升序」是**输出槽位**的语义（查询 i 独占槽位区间） | 查询之间**互相独立** ⇒ 物理执行顺序、核划分、并行度**任意**（C14 明说可并行写） |
| C03 | L253 | 「按 j = x 批内起始序号升序扫描，d2 = ‖x[j] - y[i]‖²（float32 计算）」 | ① 选点顺序必须**升序**；② 距离必须 **float32** 算（fp16 输入也要先转 f32） | 升序约束的是**命中序列**，不是"必须逐点串行"；分块/向量化/片上复用被 L308 逐字许可 |
| C04 | L253 | 同上（`d2 = ‖x[j] - y[i]‖²`） | 禁止换范数（L1/L∞）、禁止省掉平方、禁止先把 x 变换到别的域再比（改变末位即改变 `<=` 的边界判定） | 允许 D=2/3 分开的乘法链（9 次乘加 = 明示的算法模型） |
| C05 | L254 | 「若 d2 <= r*r 且未被 ignore_same_index 剔除，收集 (i, j)；剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）」 | ① 改成 `<`（漏边界）；② 用**批内**下标判自身；③ 在 x、y 非同一物理点集时乱剔 | 单批且 x==y 时剔 `j==i` 是唯一合法剔除；`d2 == r*r` **必须收**（等号在公式里） |
| C06 | L255 | 「收满 max_num_neighbors 个后停止（first-K 截断；命中数超过 max_num_neighbors 时按扫描序保留前 K——不是按距离取最近 K）」 | ① 按距离取前 K（**算错**）；② 改了"前 K"的口径 | **收满即停是被要求的**（能停不停只是慢，不是错）；K 之后不再扫，合法且必要 |
| C07 | L256 | 「查询 i 的索引对写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)（扫描序排列）」 | 禁止跨查询共享/重排槽位；禁止把第 t 个命中写到非 t 槽 | 槽位互不重叠 ⇒ 可任意核划分、可直接并行写、可整段预填（C20） |
| C08 | L257 | 「out[0, s] = 查询索引 i，out[1, s] = 参考索引 j；未命中槽位填充 (-1, -1)」 | 禁止填 0/哨兵/残留；禁止两行错位（同一 s 必须配对） | 行 0/行 1 可分开写（只要配对正确） |
| C09 | L258 | 「（定槽位输出：每查询命中数 ≤ max_num_neighbors，总槽位 M×max_num_neighbors 与数据无关）」 | 禁止按实际命中数收缩输出（E 与数据无关） | 槽位总数恒定 ⇒ 允许"先整块填 (-1,-1) 再覆盖前缀" |
| C10 | L263–L266 | 「x \| (N, D) \| float32/float16 \| 参考点集」「y \| (M, D) \| float32/float16 \| 查询点集」 | 禁止假设 dtype 单一；禁止 fp16 用半精度阈值（C03/平台编译面） | f32/f16 两档都要对；同一次调用 x/y dtype 相同（题面只给这两档） |
| C11 | L267 | 「ptr_x (Rx) int64，x 的 batch 边界，Rx = Bx+1，单调不减且 ptr_x[Bx] = N；单 batch 传 [0, N]」 | ① 假设端点可省（必选输入）；② 非单调；③ **单批时假设 `ptr_x[0] != 0`**（端点被钉死） | 多批时只需 `ptr_x[0]=0`、`ptr_x[Bx]=N`；中间可相等（空批，C13） |
| C12 | L268 | 「ptr_y (Ry) int64 … 单调不减且 ptr_y[By] = M；单 batch 传 [0, M]」 | 同上（查询侧） | 同 C11；`By` 与 `Bx` **可以不等**（c8 就是 bx=1,by>1） |
| C13 | L269 | 「out \| (2, E) \| int64 \| 定槽位索引对，E = M×max_num_neighbors（查询 i 独占槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)）：row 0 = 查询索引，row 1 = 参考 x 索引；未命中槽位 = (-1, -1)」 | 禁止输出 float/其他宽度；禁止行列互换；禁止 E 随数据变 | — |
| C14 | L271 | 「维度约束：N, M ∈ [1, 1000000]，M × max_num_neighbors ≤ 4000000（输出槽位上界），D ∈ {2, 3}，r ≥ 0（r = 0 时无命中，该查询槽位全为 (-1,-1)）。ptr_x/ptr_y 为必选输入，允许空 batch（ptr 相邻元素相等）；输出契约：查询 i 的命中写入其专属槽位区间、批内按 x 扫描序（升序）截断，未命中槽位为 (-1, -1)，与 golden 参考实现逐位可比（该扫描序为赛题确定性契约；pyg-lib CPU 内核为 KD-tree 检索且 sorted = false，不保证此顺序）。ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对。」 | ① 越界 N/M/D；② **`r=0` 仍收点**（`d2=0<=0` 会收同点！必须整段 `-1`）；③ 空 batch 崩；④ 指望"参考库也是这个序" | ① `r=0` 是显式特例，**即使 `ignore_same_index=False`** 也只填 `(-1,-1)`；② 空 batch 必须产出（空批不产生配对，但查询槽位仍归它）；③ D=2/3 两套；④ 扫描序是本题自造契约 |
| C15 | L277–L279 | 「r \| float \| 1.0 \| 搜索半径」「max_num_neighbors \| int \| 32 \| 每个查询点最多收集的邻居数」「ignore_same_index \| bool \| False \| 跳过 j == i 的索引对」 | 默认值不许改；不允许把 K 写死成 32 | 「跳过 `j == i`」再次钉死为**全局同号**（与 C05 括号互证）；实际 K 由用例给 |
| C16 | L283 | 「CSR 类输入（indptr/rowptr/ptr_*）必须单调不减且末位等于对应张量长度」 | 禁止把非法 ptr 当常态（但仍要能跑合法输入） | 空批 = 相邻元素相等，是合法 ptr |
| C17 | L291 | 「参考实现以 numpy 编写（`radius.py` 的 `impl`），float32/float16 原生支持；bfloat16 用例由测试框架以 float32 golden 做精度转换后比对。索引类输出（int64）要求与 golden 逐位一致。」 | 禁止"数值近似"式对索引输出（无 atol/rtol 豁免） | fp16 输入 == 转 f32 后按 C03 算，与 numpy f32 golden 逐位同 |
| C18 | L295–L302 | 「x = [[0,0],[1,0],[5,5]]，y = [[0,0]]，r = 1.5，max_num_neighbors = 2，ptr_x = [0,3]，ptr_y = [0,1]」→ 输出 `[[0 0][0 1]]` | 这是**最小可执行判据**：`d(0)=0 ≤ 2.25` 收、`d(1)=1 ≤ 2.25` 收、`d(5)=25` 不收 ⇒ 2 命中 = K ⇒ **无填充槽** | 同时证明"收满即停"后不再看第 3 点也不影响结果 |
| C19 | L306 | 「针对不同 shape 维度，设计算子逻辑，保证算子精度正确（结果满足测试用例中规定的 atol / rtol；索引类输出需逐位一致）。」 | 禁止只对 8 个固定 shape 正确（评审会看泛化） | **允许按 shape 分档**：不同 shape 走不同编译实例，只要各自与 golden 逐位一致 `[推断：附录 A 的真机先例即如此]` |
| C20 | L308 | 「充分发挥系统带宽能力和并行计算能力，算子性能更优。算力压力主要在 O(M·N) 距离计算（D=3 时每对 9 次乘加），N, M ≤ 1e6 需分块复用 x/y 的片上驻留与向量化距离计算；first-K 截断允许早退；定槽位输出（每查询专属槽位区间）可按查询直接并行写，无需原子写或两段式；batch 边界要避免跨 batch 配对。」 | ① 跨 batch 配对；② 放弃早退（不是错，但放弃了题面明许的收益） | **逐字许可**：片上驻留、向量化、早退、按查询并行写、**无原子/无两段式**、以及"每对 9 次乘加"这个算法模型 |
| C21 | L310 | 「**禁止事项**：禁止回退到 CPU；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；禁止未命中槽位填充 (-1, -1) 以外的值（含 0）。」 | 四条硬红线（含"填 0 被点名禁"） | 与 C06/C07/C08/C20 呼应；"按距离排序"再次被禁 |

**统计**：04 段共 69 行（L242–L310），与实现有关 21 条，其中**含显式禁止语义**的只有 C05/C06/C08/C14/C15/C21。

---

## 2. 由契约表直接推出的合法空间（激进特化的边界就在这里）

**明文合法**（原文写得最松的地方）：

1. **查询维任意并行、任意核划分、无原子写**：C02 + C07 + C20「可按查询直接并行写，无需原子写或两段式」。
2. **收满即停**：C06 + C20「first-K 截断允许早退」+ C18 的实测含义。
3. **片上复用 / 向量化**：C20 逐字许可。
4. **按 shape 分档的编译期特化**：C19 只要求"不同 shape 都对"，没要求"一个实例覆盖全部"。
   ⚠️ 但 C19 是**概括性要求**，不是"允许硬编码 8 个 shape"的授权；合法线是
   「**通用路径 + 按形状域的编译期特化**」，判据 = 对**没写过的随机形状**仍逐位正确（本项目 `NOTES.md` 的自证要求）。
5. **空间索引/分块/网格**：C06 禁"按距离排序取最近 K"，C21 禁"改变扫描序输出契约"。
   只要①命中集合与朴素全扫**完全相同**，②第 t 个命中仍是**扫描序第 t 个**，③收满 K 后截断一致
   ⇒ 换枚举顺序不碰 C06/C21。`[推断；且实现方必须自证"集合 + 序"两条]`
6. **D=2/D=3 分开的乘法链**：C20 明写"D=3 时每对 9 次乘加"。

**明文禁止**（任何"激进"都必须绕开）：

- 按距离排序 / 按距离截断（C06/C21）；改扫描序（C21）；改填充或填 0（C08/C21）；
- 收满 K 前丢弃**未判定**的点（由 C03 的升序全程 + C14 逐位可比合成）`[推断]`；
- CPU 兜底（C21）；fp16 低精度比较（C03 的 float32 + 平台编译面）；跨 batch 配对（C20/C21）；
- `r=0` 收同点（C14）；按实际命中数收缩输出（C09）；单批 ptr 端点假设（C11/C12）。

**契约没写、因此不能拿契约当依据**（来源在别处，用错会自欺）：
`workspace=0`、四文件、< 390 KB、`PRINTF`/`getenv`、32 B 写粒度、`PipeBarrier`、AICore 禁 `unsigned↔float`
—— 全部是**平台/编译器/真机面**（`AGENTS.md` §3/§4），**不是题面契约**。写设计时不要把这两类混在一张表里。

---

## 3. 附录 A —— 真机先例里「编译期 shape 特化」长什么样（lead 点名要的）

> 源：本仓 `refs/others/code/`（同平台真实提交的样例，离线可查、逐字可引）。
> 先说结论：**这套写法本仓已经在用，而且是三轴三行；不是"host 里只有一个 m 判断"。**

**(A1) 轴声明**（`refs/others/code/op_kernel/tiling_key_linalg_pinv.h` L3–L14，逐字，**10 个轴**）：

```
ASCENDC_TPL_ARGS_DECL(LinalgPinv,
    ASCENDC_TPL_DATATYPE_DECL(DT_A, C_DT_FLOAT),
    ASCENDC_TPL_BOOL_DECL(COMPACT, 0, 1),
    ASCENDC_TPL_BOOL_DECL(TAIL, 0, 1),
    ASCENDC_TPL_BOOL_DECL(WAVE, 0, 1),
    ASCENDC_TPL_BOOL_DECL(LOCAL, 0, 1),
    ASCENDC_TPL_BOOL_DECL(GROUP, 0, 1),
    ASCENDC_TPL_BOOL_DECL(PIPELINE, 0, 1),
    ASCENDC_TPL_BOOL_DECL(WINDOW, 0, 1),
    ASCENDC_TPL_BOOL_DECL(CUBE, 0, 1),
    ASCENDC_TPL_BOOL_DECL(RECT, 0, 1),
);
```

**(A2) 关键写法**：`ASCENDC_TPL_SEL` 里放**多行 ARGS_SEL**，每行只钉一部分轴，其余用"枚举多值"一次覆盖；
行尾 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)`（kernel 类型的唯一有效通道）。例（L19，逐字节选）：

```
ASCENDC_TPL_ARGS_SEL(… ASCENDC_TPL_BOOL_SEL(COMPACT, 1), ASCENDC_TPL_BOOL_SEL(TAIL, 0, 1),
                     … ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),),
```
L16–L25 共 10 行；`TAIL, 0, 1` 表示"该 key 下两位都允许"，`GROUP=1` 行的 `PIPELINE, 0, 1` 同理。

**(A3) host 怎么选**（`refs/others/code/op_host/linalg_pinv.cpp`）：

- L315：`ASCENDC_TPL_SEL_PARAM(context, DT_A, COMPACT, TAIL, WAVE, LOCAL, GROUP, PIPELINE, WINDOW, CUBE, RECT);`
  —— **顺序与 ARGS_DECL 逐字一致**（位置配对，错一位即错 key）。
- L303–L310 逐字：`if(GROUP && PIPELINE && CUBE && !WINDOW && !WAVE && t->m==t->n && t->cols==200 && uint64_t(t->batch)*13<=platform.GetCoreNumAiv() …) { t->stride=456; context->SetBlockDim((t->batch*13+1)/2); WAVE=1; }`
  ⇒ **真实提交里就有 `cols==200` 这种按 shape 钉死的分支**，`SetBlockDim` 也按形状算。
- L311–L314：`… t->cols >= 64 && t->cols <= 208 && t->cols % 8 == 0) TAIL = 1;` —— 形状区间 + 8 对齐决定一个编译期轴。

**(A4) 本仓现状**（`ops/radius/v2552-us4all/op_kernel/tiling_key_radius.h` L32–L57）：

```
ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
    ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1),
);
ASCENDC_TPL_SEL( 3 行： (SMALL_US,USE_CSR) = (1,0) / (0,0) / (0,1) × {FLOAT,FLOAT16} );
```

- 轴 2 `SMALL_US` 由 `wide_axis = (n>=8192) || (m*k>=65536)` 选出（host L64–65）；
- 轴 3 `USE_CSR` 由 host L104–113 的**十一条形状门**镜像 kernel 静态门选出；
- **故意不写笛卡尔积**（`SMALL_US=1 ∧ USE_CSR=1` 语义不可能，头注释 L25–L27）；
- 每轴都挂 `if constexpr` 把另一实例整族裁掉；头注释 L16–L19 给出真机读数 `69.7 → 77.6 µs`
  作为「同 CU 内联预算」的依据。

⇒ **写法答案**：`ARGS_DECL` 声明轴 + `SEL` 里按子集写多行 `ARGS_SEL(..., TPL_KERNEL_TYPE_SEL(...),)`
+ host 用形状算轴值后 `SEL_PARAM` **按同序**传出；能共用的轴用 `0, 1` 展开，不能共用的不许写进同一行。
我们缺的不是"写法"，是"第 4 个轴值不值"（见 `ROUTE_VERDICT.md` §2 的算术）。

**(A5) 网上补充源**：`https://gitcode.com/channels/cann` 抓取结果见 `evidence/web_fetch_gitcode.txt`
（HTTP 200 / 380 660 B，但正文是 AtomGit 的 JS 应用壳，**无算子源码**）；两次检索也未命中
`ASCENDC_TPL_*` 的 gitcode 页面。**无新增收获** —— 同平台真实样例本仓已有（A1/A3），不再花时间。

---

## 4. 契约的可执行自证（5 条退化用例 + 1 个变异）

跑法：`python -X utf8 -B build/ruleaudit/contract_cases.py v2552-us4all`
（脚本 `build/ruleaudit/contract_cases.py`，golden = `tools/radius_ref.py` 朴素全量扫，与判题口径同源；
用例刻意与 `run_suite` 的 34 条**不重叠**，只打 34 条抓不住的退化点）

| 用例 | 打哪条 | 为什么 34 条抓不住 | 基线 |
|---|---|---|---|
| `ct-r0-same-ign0-f32` | C14 `r=0` 特例 | 34 条只有 `same=False` 的 `r0-*`；随机点几乎不可能恰好 `d2==0`，缺 `r=0` 守门也能蒙过 | **PASS** b1/b40 |
| `ct-r0-same-ign1-f16` | C14 + C15 + C03 | fp16 + `k=13`（∉8 倍数）下同一特例 | **PASS** b1 |
| `ct-k13-by2-d3-f32` | C12 + C07 | `by>1` 与 `k∉8倍数` 两条从未在同一用例里同时出现（行步长非 32 B 整倍 + 查询分两批） | **PASS** b1 |
| `ct-nohit-d3k5` | C06/C08 | D=3、`k=5` 的全无命中 | **PASS** b1 |
| `ct-k1-d2` | C07/C09 | `max_num_neighbors=1` 的最小槽位边界 | **PASS** b1 |

**总计 `FAIL=0 / 6` 次运行**（全文 `evidence/contract_cases_baseline.txt`）。

### 变异自证（`build/ruleaudit/mutation_proof.py`，全文 `evidence/mutation_proof.txt`）

做法：把基线整包复制到 `ops/radius/v2565-legalspec`（本审计的允许命名空间），把 `canScan` 的判据
`>` 改成 `>=`（**1 个字符**，唯一语义方向：让 `r=0` 也去扫），跑用例，然后按原始字节复原、复跑、删副本。

| 变异点 | 位置 | `ct-r0-same-ign0` b1 | b40 | 判 |
|---|---|---|---|---|
| A0 | L457 `RadiusRunRangeBlocked` | PASS | PASS | 未抓到 |
| A1 | L592 `RadiusVecGateScanHalf`（fp16 门控臂） | PASS | PASS | 未抓到（换 fp16 用例 `ct-r0-same-ign1` 也未抓到，见文末交叉验证） |
| **A2** | **L828 `RadiusGridScan`** | **FAIL `2054 tok / q0..1024`** | **FAIL** | **✓ 抓到** |
| B | L212 `RadiusScanQuery` | PASS | PASS | 未抓到 |
| — | 复原后 | PASS | PASS | ✓ 复绿 |
| — | 基线 md5 | `e39bace169823f9a09a3918fc3637869` 不变 | | ✓ 未触碰 |

首差异逐字：`q0[s0] got(0,0) gold(-1,-1); q1[s0] got(1,1) gold(-1,-1)` ⇒ 缺 `r=0` 守门时真的会收自身。

**⚠️ 只声明 A2 一条**：A0/A1/B 三处同形守门**没被抓到，不是守门更强，而是这 5 条用例根本不进那三条臂**
（`RadiusRunRangeBlocked` L457 / fp16 门控臂 `RadiusVecGateScanHalf` L592 / 标量尾 `RadiusScanQuery` L212）。按本仓纪律（AGENTS §9 ⑳「只认插桩执行计数」），
**这三条臂的 `r=0` 语义属于"本机零覆盖"**，不许当成已验证。

## 5. 附录 B —— 证据文件

| 文件 | 内容 |
|---|---|
| `build/ruleaudit/evidence/baseline_run_suite.txt` | 基线 34/34 PASS 全表（含两行 `csr-c6-* … csr=40`） |
| `build/ruleaudit/contract_cases.py` | 5 条契约退化用例（脚本；`--` 之后可传名字子串过滤） |
| `build/ruleaudit/evidence/contract_cases_baseline.txt` | 上表 5 条用例在基线包上的全绿读数 |
| `build/ruleaudit/mutation_proof.py` + `evidence/mutation_proof.txt` | `>`→`>=` 单字符变异自证（含 A0/A1/B 未抓到的诚实记录） |
| `build/ruleaudit/evidence/score_math.py` | 四步法打分脚本（逐格两列 + 门槛反解） |
| `build/ruleaudit/evidence/_map.py` | §0 行号换算的取证脚本（raw 990 / universal 1916） |
| `build/ruleaudit/ROUTE_VERDICT.md` | 三条特化路线逐条裁决 + Δ 表 + 预登记判据 |
| `build/ruleaudit/evidence/web_fetch_gitcode.txt` | gitcode 频道页抓取（无正文） |
