# v202-faithful 冷眼审计：题面 L470–L605 × 代码逐行

审计对象（只读，审计时的字节即下表 MD5）：

| 文件 | 行数 | MD5 |
|---|---|---|
| `ops/radius/v202-faithful/op_kernel/radius.cpp` | 332 | `747C4F980C3046AFF3A94E1DAA0FB836` |
| `ops/radius/v202-faithful/op_host/radius.cpp` | 128 | `F7C2757B5FD9BF91AF56F943F950F74E` |
| `ops/radius/v202-faithful/op_kernel/radius_tiling.h` | 20 | `500DA3238C8F7E409D1BE9A6F48967DA` |
| `ops/radius/v202-faithful/op_kernel/tiling_key_radius.h` | 13 | `617ECDA0A215F355F7493123EB2FEFC3` |

四个文件都是 LF（`\r\n` 计数均为 0）。

## ⚠️ 先说行号（不是代码偏差，但会影响你按 L470 去 grep）

`data/statements.md` 里有 989 个 CRLF，其中 **926 行的行尾是 `\r\r\n`**（多一个裸 CR）。

- 按通用换行读（`io.open(..., encoding='utf-8')`，裸 CR 也算换行）⇒ 全文 1915 行，Radius 段在 **L470–L605**。`build/_lead_stmtmap_check.py` 第 47 行走的正是 `io.open(...).read().split('\n')`，所以它 PASS。
- 按原始字节 / 本会话的 read 工具读（只认 LF、CRLF）⇒ 全文 989 行，Radius 段在 **L242–L310**（L311 是空行，L312 是分隔线）。

两套行号指向**同一段原文**，逐字内容一致。下表用你指定的 **L470–L605**，并在括号里给原始字节行号，方便任何工具复核。

## 结论

合法输入下 **未发现偏差**。合法输入 = `Bx=By≥1`、`ptr[0]=0`、`ptr` 单调不减、`ptr_x[Bx]=N`、`ptr_y[By]=M`、`D∈{2,3}`、`K≥0`。
逐条见 §1；不是偏差、但我不敢下结论的三处见 §3。

## 1. 逐条表

| # | 条款（题面行号 + 原文片段） | 代码位置（文件:行） | 判定 | 依据（代码原文） |
|---|---|---|---|---|
| 1 | L489（raw 252）`对每个查询点 y[i]（按 i 升序）` | `op_kernel/radius.cpp:208`、`306–307` | 符合 | `for (int64_t i = a.q0; i < a.q1; ++i) {`；`args_.q0 = m * bid / bn; args_.q1 = m * (bid + 1) / bn;`。查询是唯一并行轴，槽位按 `i*k` 互不相交 ⇒ 分核并行与“按 i 升序”等价 |
| 2 | L491（raw 253）`按 j = x 批内起始序号升序扫描` | `radius.cpp:195–207`、`226–230` | 符合 | `b` 由 `py` 二分：`if (a.py[mid] <= a.q0) { lo = mid; }`；`if (b < a.bx) { xb = a.px[b]; ... xe = a.px[b + 1]; }`。窗口左端 = 本批 `px[b]` |
| 3 | L601（raw 308）/L605（raw 310）`batch 边界要避免跨 batch 配对` / `禁止跨 batch 配对` | `radius.cpp:230–234` | 符合 | `xe = a.px[b + 1];`；`} else { xb = 0; xe = 0; }`（`b≥Bx` 时整段不扫） |
| 4 | L491（raw 253）`d2 = ‖x[j]-y[i]‖²（float32 计算）` | `radius.cpp:92–114`、`63–89` | 符合 | `float a0 = p[0] - y0; float a1 = p[1] - y1; float d2 = a0 * a0 + a1 * a1;`；fp16 先过 `RadiusHalf2Float`（对 0x0000–0xFFFF 全 65536 个位型与 numpy 逐位对拍 0 不一致） |
| 5 | L493（raw 254）`若 d2 <= r*r`（含等号） | `radius.cpp:137,145,153,161,172` | 符合 | `if (q0 <= r2) {` … `if (d2 <= r2) {`：4 点展开 4 处 + 标量尾段 1 处，共 5 处全是 `<=` |
| 6 | L493（raw 254）`剔除条件 = x 的全局序号等于查询全局序号 i`；L543（raw 279）`跳过 j == i 的索引对` | `radius.cpp:138,146,154,162,173`；`284` | 符合 | `if (!(ignSame && (j + 0) == i)) {` … `if (!(ignSame && j == i)) {`；`args_.ignSame = (td.ignoreSame != 0u);`。`j`、`i` 都是全局号；**没有**额外加“x/y 同一块内存”门控 |
| 7 | L495（raw 255）`收满 max_num_neighbors 个后停止`、`first-K 截断…不是按距离取最近 K` | `radius.cpp:141–142,150,158,166,177` | 符合 | `++cnt; if (cnt == k) { goto radius_done; }`；尾段 `if (cnt == k) { break; }`。按 `j` 升序、无排序、无距离比较 |
| 8 | L497（raw 256）`写入其专属槽位区间 [i·max_num_neighbors, (i+1)·max_num_neighbors)`（扫描序排列） | `radius.cpp:126`、`132–180` | 符合 | `const int64_t slot = i * k;`；`o0[slot + cnt] = i;`，`cnt` 随扫描序严格 +1 |
| 9 | L499（raw 257）`out[0, s] = 查询索引 i，out[1, s] = 参考索引 j` | `radius.cpp:139–140,147–148,155–156,163–164,174–175` | 符合 | `o0[slot + cnt] = i; o1[slot + cnt] = j + 0;` … `o1[slot + cnt] = j;`（全局号） |
| 10 | L499（raw 257）/L605（raw 310）`未命中槽位填充 (-1, -1)` / `禁止未命中槽位填充 (-1, -1) 以外的值（含 0）` | `radius.cpp:184–187` | 符合 | `for (int64_t c = cnt; c < k; ++c) { o0[slot + c] = -1; o1[slot + c] = -1; }` |
| 11 | L501（raw 258）/L523（raw 269）`总槽位 M×max_num_neighbors 与数据无关` / `E = M×max_num_neighbors` | `radius.cpp:285`、`126` | 符合 | `args_.o1 = args_.o0 + args_.m * args_.k;`；`slot = i * k`（槽位总数不依赖实际命中数） |
| 12 | L527（raw 271）`D ∈ {2, 3}` | `radius.cpp:311–317`、`99–102`、`109–112` | 符合 | `const bool d3 = (td_.d == 3u);` 后分派 `RadiusRunRange<3,…>` / `<2,…>`；`if (DD == 3)` 是编译期常量 |
| 13 | L527（raw 271）`r = 0 时无命中，该查询槽位全为 (-1,-1)` | `radius.cpp:129`；`op_host/radius.cpp:68` | 符合 | `if (r > 0.0f \|\| r2 > 0.0f) {`；`tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;`。`r≤0` 不进扫描，直接尾填 `-1` |
| 14 | L527（raw 271）`允许空 batch（ptr 相邻元素相等）` | `radius.cpp:210`、`226–233` | 符合 | `while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }`；`xb = a.px[b]; xe = a.px[b + 1];`。x 空批 `xb==xe` ⇒ 不扫；y 空批没有 `i` |
| 15 | L519–L521（raw 267–268）`ptr_* … 单调不减且 ptr_x[Bx] = N` | `radius.cpp:200`、`210`；`op_host/radius.cpp:36–39` | 题面没规定 | 这是“输入数据约束（结构化张量生成要求）”，不是算子必须校验的条款。代码只假设成立：`if (a.py[mid] <= a.q0)`、`a.py[b + 1] <= i`，未做单调性校验 |
| 16 | L527（raw 271）`ptr_x/ptr_y 为必选输入` | `op_host/radius.cpp:106–113` | 符合 | `this->Input("ptr_x").ParamType(REQUIRED)...`；`ptr_y` 同 |
| 17 | L515–L523（raw 265–269）`x (N,D)`、`y (M,D)`、`ptr_x (Rx)`、`ptr_y (Ry)`、`out (2,E)`；`x/y float32/float16`、`out int64` | `op_host/radius.cpp:33–37`、`98–117`；`radius.cpp:311–317` | 符合 | `n = shape_x...GetDim(0); d = ...GetDim(1); m = shape_y...GetDim(0); bx = shape_px...GetDim(0) - 1; by = shape_py...GetDim(0) - 1;`；`.DataType({ge::DT_FLOAT, ge::DT_FLOAT16})`（x、y 各两档）；`out` 两档都是 `ge::DT_INT64`；kernel 用 `isFp16` 分派 |
| 18 | L539–L543（raw 277–279）`r=1.0`、`max_num_neighbors=32`、`ignore_same_index=False` | `op_host/radius.cpp:48–53`、`118–120` | 符合 | `float r = (attr_r != nullptr) ? *attr_r : 1.0f;`；`int64_t k = (attr_k != nullptr) ? *attr_k : 32;`；`bool ignore_same = (attr_ign != nullptr) ? *attr_ign : false;`；OpDef 同步 `.Float(1.0)/.Int(32)/.Bool()` |
| 19 | L575–L587（raw 295–301）功能示例 | 全路径；hostsim 实跑 | 符合 | `PASS 题面样例: out=[[0,0],[0,1]] 期望 [[0,0],[0,1]]` |
| 20 | L605（raw 310）`禁止回退到 CPU；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；禁止未命中槽位填充 (-1, -1) 以外的值` | `radius.cpp:132–180`、`184–187`、`230` | 符合 | 无 CPU 路径；`for (; j + 4 <= xe; j += 4)` / `for (; j < xe; ++j)` 严格升序；闭窗；尾部 `-1` |
| 21 | L523（raw 269）`out (2, E)` 的输出形状 | `op_host/radius.cpp:86–91`、`114–117` | 题面没规定（由框架分配） | `static graphStatus InferShape(...) { return GRAPH_SUCCESS; }` 不设置输出维度。题面只规定 shape，没规定由算子 infer 还是框架预分配。详见 §3-3 |
| 22 | L527（raw 271）`N, M ∈ [1, 1000000]`、`M × max_num_neighbors ≤ 4000000` | `op_host/radius.cpp:33–39`、`57–62` | 题面没规定 | 同样是输入生成约束；host 不校验，按 `uint32_t` 存 `n/m/k`（合法范围内不溢出） |
| 23 | L527（raw 271）`ignore_same_index 用于 x 与 y 为同一点集时剔除自身配对` + L543 的 `j == i` | `radius.cpp:138…173`；`op_host/radius.cpp:64` | 符合 | L543 给的是无条件定义；代码不判断“x/y 是否同一点集”，与 L493/L543 字面一致（“用于”是用途说明，不是门控）。若 golden 私自加了“同一块内存”门控，只会在 `ign=1 且 x≠y` 时不同；题面字面不支持那种门控 |

## 2. 偏差清单

**未发现偏差。**

范围：合法输入 = `Bx=By≥1`、`ptr[0]=0`、`ptr` 单调不减、`ptr_x[Bx]=N`、`ptr_y[By]=M`、`D∈{2,3}`、`K≥0`。超出该范围的四类情况见 §3，它们都**不是**“合法输入下代码与题面字面相反”。

按你的口径已排除、我复核后也认为不是偏差的项：`args_.seg = (td.bx > 1u)`（`bx==1` 时闭窗本来退化为 `[0,N)`）；本地 harness 不填 `a.r`（NSDMI 兜底；`|| r2 > 0` 分句只有 harness 能触发，host 保证 `r≤0 ⇒ r2=0`）；`<= r2`；尾部 `(-1,-1)`；`slot = i*k`；`row1 = o0 + m*k`。

如果一定要问“哪种输入会不一样”，只有四种，且都不是题面合法输入下的字面偏差：① `Bx≠By`（§3-1，题面没给配对规则）；② `ptr` 非单调/首项非 0（§3-1 同类，代码不校验）；③ `d2` 恰好 == `r*r` 且 golden 用 float64 算 `r²` 或编译器把 `a0*a0 + a1*a1` 收缩成 FMA（§3-2）；④ 框架依赖算子自己 `InferShape` 来分配输出（§3-3）。

## 我拿不准的三处

### 3-1. Bx 与 By 不相等时，“禁止跨 batch 配对”到底配谁

- 题面：L519/L521 只分别定义两个 `ptr`，L601/L605 只说“禁止跨 batch 配对”，**没有写 `Bx == By`**，也没写不相等时配对哪个 x 批。
- 代码（`radius.cpp:222–234`）：批号 `b` 由 `ptr_y` 二分（195–207），x 窗取 `px[b]`；`b >= bx` 时 `xb=xe=0` ⇒ 整段 `(-1,-1)`。
- 会不一样的输入：
  - `Bx==1 && By>1`：代码 `seg=false`，对每个 y 批都扫全 x `[0,N)`。若 golden 认为 y 批 b 配唯一的 x 批 0，这恰好对；若认为 `b>0` 应空，则差 `(By-1)` 个批的全部命中。你说过这类另案。
  - `Bx>1 && By==1`：代码只扫 x 批 0。若 golden 让唯一的 y 批扫全 x（或末批），差 `(Bx-1)` 个 x 批的全部命中。
  - 一般 `Bx<By`：`b≥Bx` 的查询全空；`Bx>By`：x 的尾批永不参与。
- 我不敢判定的原因：题面没给配对规则；我也不能替题面认定 `Bx=By` 是隐含硬约束。

### 3-2. d2 贴边时 r² 的舍入宽度 / FMA 收缩

- 题面：L491 只写“d2 = …（float32 计算）”，L493 只写“d2 <= r*r”，**没写 `r²` 用 float32 还是 float64 舍入，也没写 d2 的加法顺序、是否允许 FMA 收缩**。
- 代码：host 第 68 行 `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;`（float32 乘）；kernel 第 98/101/108/111 行 `float d2 = a0 * a0 + a1 * a1;` / `d2 = d2 + a2 * a2;`。这个顺序与 numpy `((x - y) ** 2).sum(-1)` 对 3 元素的前缀和一致。
- 会不一样的输入：`d2` 与 `r*r` 只差 1 个 float32 ULP 的贴边点。若 golden 侧 `r` 是 Python float、`r*r` 在 float64 里算，或设备编译器把 `a0*a0 + a1*a1` 收缩成 FMA（一次舍入而不是两次），`d2 <= r2` 可能翻转 ⇒ 命中数差 1 个邻居，该查询后续槽位整体平移。
- 本地测不到：hostsim 的 `boundary` 用例（`x=(1,0)/(1.0000001,0)/(0.9999999,0)`、`r=1`）在 float32 下 d2 精确为 `1.0`，不触发 ULP 分歧；g++/x86-64 无 `-mfma` 不会生成 FMA。真机 ccec 是否收缩，我离线无法确认。

### 3-3. 输出 shape `(2, E)` 由谁设置

- 题面：L523 规定 out 形状 `(2, E)`、`E = M×max_num_neighbors`。
- 代码：host 的 `InferShape` 与 `InferDataType` 都是空实现，只 `return GRAPH_SUCCESS;`（host:86–91），不设置输出维度；OpDef 只声明 out 的 dtype。
- 会不一样的输入：所有输入都受影响。若判题框架依赖算子自己 `InferShape` 分配输出，out 维度未设置 ⇒ 硬失败；若框架按用例 spec 预分配 `(2, M*K)`，则无碍。
- 我不能判定：题面只规定 shape，没规定“由算子 infer 还是框架给”。间接证据：本包 host 与 `v115-suffixlocal` 的 host `git diff --numstat` 为 **0 行**，而 v115 在判题上拿到过 precision 读数 ⇒ 该框架看起来是按 spec 预分配；但这只是框架事实，不等于题面要求。

## 4. 旁证（都不具权威性，只用来查实现 bug）

- `RADIUS_SEG=1 RADIUS_BXMODE=1 python tools/radius_hostsim.py --kernel ops/radius/v202-faithful/op_kernel/radius.cpp --all`：**519 用例 0 处不一致；fp16 位变换 0/65536 不一致；题面样例 PASS**。注意 hostsim 的参考实现与 kernel 共享“闭窗 + 全局 `j==i`”这层解释，所以它只能查实现 bug，不能证明解释对。
- `git diff --no-index` 对照 v115：host 0 行、tiling 0 行、kernel 18/10 行；diff 内容恰好是闭窗（`xe = a.px[b + 1]`）、剔除改全局 `j == i`、门控改看 `a.r` 三处，没有第四处改动。
- 4 个提交文件均 LF-only（`\r\n` 计数为 0）。

**声明：本次审计没有改动 `ops/` 下任何文件；只新建了本报告 `build/audit202/REPORT.md`。**
