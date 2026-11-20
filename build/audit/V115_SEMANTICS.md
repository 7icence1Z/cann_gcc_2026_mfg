# V115 语义事实表 —— `ops/radius/v115-suffixlocal/op_kernel/radius.cpp`

> 用途：给主 agent / 其他 agent 引用，杜绝"按注释推断语义"。
> **唯一权威来源是代码**，本文件每条事实都带 `file:line`；凡代码本身不能直接证明、只能由表达式代数推出的，标 **【推断】**。
> 审计对象锚点：`ops/radius/v115-suffixlocal/op_kernel/radius.cpp`，324 行，md5 `3D62A5844B0E1975D031AA4F318650DD`（2026-11-17 13:5x 采样）。
> 对照锚点：`ops/radius/v173-closedattrg/op_kernel/radius.cpp`，334 行，md5 `E2E32D07CBCC28B69DEA14ADFF2C6DCA`；
> `ops/radius/v115-suffixlocal/op_host/radius.cpp`（128 行，md5 `F7C2757B5FD9BF91AF56F943F950F74E`，与 v173 的同名文件**逐字节相同**）。
> 题面锚点：`data/statements.md:242-310`（04 Radius 段）。
> 本文件只写 `build/audit/`；未改动 `ops/**`、`tools/**`、`data/**`；未提交、未跑 git。

---

## 0. 先记住这三条（本仓历史上最容易被注释带偏的三条）

| # | 事实 | 反直觉之处 | 证据 |
|---|---|---|---|
| ★1 | v115 的剔除条件**不是**全局 `j == i`，而是批内号 `(j - xb) == (i - yb)`；**只有 `a.seg == false` 时**才因 `yb=0, xb=0` 退化成 `j == i` | 文件头 C4（L8-9）写的是"全局序号"，与代码相反 | L133/141/149/157/168（批内号）、L217（yb）、L218-219（xb=0）、L275（seg） |
| ★2 | v115 的 x 窗**不是**恒定后缀 `[px[b], N)`；`a.seg == false` 时是**全量** `[0, N)` | 文/注释只强调"后缀窗"，没说它被门控 | L218-219（默认值）、L220（`if (a.seg)` 才覆盖）、L275（`seg = bx > 1`） |
| ★3 | 槽基址与两行输出全是**全局号**：`slot = i*K`、`out[0]=i`、`out[1]=j` | "批内号"这个说法会在槽位/输出上被误用 | L121、L134-135、L169-170、L277 |

---

## 1. 语义事实表

「依赖变量」一栏：`a.*` = `RadiusCoreArgs` 成员（kernel 内运行期值），`td.*` = tiling（host 写入），`b` = 查询 i 的 batch 号（S09-S12）。
「生效条件」一栏写**该决策对输出真正起作用的前提**；该决策在别的条件下是死代码或退化形式。

### 1.1 参数装载（host → kernel）

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S01 | `a.m` = y 的行数 M | `args_.m = static_cast<int64_t>(td.m);` | radius.cpp:264；host `m = shape_y.Dim(0)` → `tiling->m = m` 见 op_host/radius.cpp:35,58 | `td.m` | 恒生效 |
| S02 | `a.k` = 每查询槽位数 | `args_.k = static_cast<int64_t>(td.k);` | radius.cpp:265；host 默认 32、`k<0→0` 见 op_host/radius.cpp:52,54 | `td.k` | 恒生效；`td.k==0` 时 Process 直接 return（L289） |
| S03 | `a.by` = y 的批数 = `Ry-1` | `args_.by = static_cast<int64_t>(td.by);` | radius.cpp:266；host `by = shape_py.Dim(0) - 1`、钳到 ≥0 见 op_host/radius.cpp:37,39 | `td.by` | 恒生效 |
| S04 | `a.bx` = x 的批数 = `Rx-1` | `args_.bx = static_cast<int64_t>(td.bx);` | radius.cpp:267；host 见 op_host/radius.cpp:36,38 | `td.bx` | 恒生效 |
| S05 | `a.n` = x 的行数 N | `args_.n = static_cast<int64_t>(td.n);` | radius.cpp:268；host `n = shape_x.Dim(0)` → `tiling->n = n` 见 op_host/radius.cpp:33,57 | `td.n` | **只在 `a.seg==true` 时被读**（L219/L223），见 S14-S17 |
| S06 | `a.r2` = r²（host 已把 r≤0 归一成 0） | `args_.r2 = td.r2;` | radius.cpp:269；host `tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;` 见 op_host/radius.cpp:68 | `td.r2` | 恒生效；r≤0 的正确性**由 host L68 保证**，kernel 本身没有 `r` 字段 |
| S07 | `a.seg` = 「x 是多批」 | `args_.seg = (td.bx > 1u);` | radius.cpp:275 | `td.bx` | 恒生效；是 v115 唯一的总开关，见 §3 |
| S08 | `a.ignSame` = 剔除开关 | `args_.ignSame = (td.ignoreSame != 0u);` | radius.cpp:276；host 默认 false 见 op_host/radius.cpp:53 | `td.ignoreSame` | 恒生效；`false` 时 S19 的剔除项短路 |
| S08b | row1 基址 = row0 + E | `args_.o1 = args_.o0 + args_.m * args_.k;` | radius.cpp:277 | `a.m`,`a.k` | 恒生效（E=M×K，对应题面 data/statements.md:269） |

### 1.2 查询 i → batch 号 b（只查 `ptr_y`，从不查 `ptr_x`）

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S09 | 本核首个查询 `q0` 的 b 用二分定初值：`b = max{ k ∈ [0, by-1] : py[k] <= q0 }`（即 `searchsorted(py,q0,'right')-1`） | `int64_t lo=0, hi=a.by-1; while(lo<hi){ mid=(lo+hi+1)>>1; if (a.py[mid] <= a.q0) lo=mid; else hi=mid-1; } b=lo;` | radius.cpp:188-202（`hi` L192、`mid` L194、判据 L195、赋值 L201） | `a.by`,`a.py`,`a.q0` | `a.by > 0`（L190）；`a.by==0` 时跳过二分、`b` 停在 0（L188）。本式成立依赖 `py` 单调不减且 `py[0] <= q0`（题面 data/statements.md:268/271）；若 `py[0] > q0` 则返回 0（不越界，只是批号偏小） |
| S10 | 之后每个查询按 i 单调推进 b | `while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }` | radius.cpp:205-207 | `a.by`,`a.py`,`i` | 恒执行（每查询一次） |
| S11 | **b 只来自 `ptr_y`，没有任何一处用 `ptr_x` 定批号** | 全文 `a.px` 只出现 1 次：`xb = a.px[b];` | radius.cpp:222（`a.px` 的唯一出现） | `a.py`（定 b）、`a.px`（定窗左端） | 恒成立；即 "b 是 y 的批号，却拿去索引 x 的 ptr 数组" —— 见 §2 结论 4 |
| S12 | `a.seg==false` 时 b 对输出**完全无影响**（纯 GM 读开销） | b 只用于 L205（推进）、L217（`a.seg ? a.py[b] : 0`）、L221-L222（`if (b < a.bx)` 内）；三者全在 seg 语义下才落地 | radius.cpp:217,220,221,222 | `a.seg` | `a.seg==false` 时 `yb` 取 0、窗取 `[0,N)`、不读 `px` ⇒ b 的值不影响任何写出 |
| S13 | for 循环上界：i 严格遍历 `[q0,q1)` | `for (int64_t i = a.q0; i < a.q1; ++i)` | radius.cpp:203 | `a.q0`,`a.q1` | 恒执行 |

### 1.3 x 扫描区间 `[xb, xe)`

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S14 | 默认值：**全量窗** `[0, N)` | `int64_t xb = 0;` / `int64_t xe = a.n;` | radius.cpp:218 / radius.cpp:219 | `a.n` | 恒先执行；只有 S15（L222/L223）与 S16（L225/L226）会覆盖它 |
| S15 | `seg==true ∧ b<bx` ⇒ **后缀窗** `[px[b], N)` | `xb = a.px[b];` / `xe = a.n;` | radius.cpp:222 / radius.cpp:223 | `a.seg`,`a.bx`,`a.px`,`a.n` | `a.seg==true`（L220）且 `b < a.bx`（L221） |
| S16 | `seg==true ∧ b≥bx` ⇒ **空窗** | `xb = 0; xe = 0;` | radius.cpp:225-226 | `a.seg`,`a.bx` | `a.seg==true` 且 `b >= a.bx` |
| S17 | `seg==false` ⇒ 无论 b 是多少都是全量窗（**不做 `b≥bx` 裁剪**） | `if (a.seg) { ... }` 整个块把 b 的裁剪包住了 | radius.cpp:220（块的起始）与 L218-219（块外默认值） | `a.seg` | `a.seg==false`，即 `bx <= 1` |
| S18 | 扫描严格升序、步长 1，覆盖 `[xb, xe)` 恰好一次 | 主路 `for (; j + 4 <= xe; j += 4)` + 路内 `j+0..j+3`；尾路 `for (; j < xe; ++j)` | radius.cpp:127-164（主）/ 165-175（尾） | `xb`,`xe` | 恒执行；覆盖性证明见 §1.7 |

### 1.4 剔除（`ignore_same_index`）

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S19 | **剔除条件是批内号相等**（5 处同构） | `if (!(ignSame && ((j + 0) - xb) == (i - yb)))` … `(j+1)`(L141) `(j+2)`(L149) `(j+3)`(L157)；尾路 `if (!(ignSame && (j - xb) == (i - yb)))`(L168) | radius.cpp:133,141,149,157,168 | `ignSame`,`j`,`xb`,`i`,`yb` | `ignSame==true`（否则 `&&` 短路，整条剔除失效） |
| S20 | `yb` 的来源 | `const int64_t yb = a.seg ? a.py[b] : 0;` | radius.cpp:217 | `a.seg`,`a.py`,`b` | `a.seg==true` 时 = `py[b]`（y 批的左端，**全局号**）；`a.seg==false` 时 = `0` |
| S21 | **`seg==false` 时剔除退化为全局 `j == i`**（属实） | `(j - xb) == (i - yb)` 代入 `xb=0`(L218) 与 `yb=0`(L217) ⇒ `j == i` | 证据行：radius.cpp:217、218、133 | `a.seg`,`xb`,`yb` | `a.seg==false`，即 `bx <= 1`。**这就是 §0 ★1 的机制** |
| S22 | `seg==true` 时剔除的是「x 批内号 == y 批内号」的点，其全局下标为 `j = i - py[b] + px[b]` | 由 `(j - px[b]) == (i - py[b])` 解出 | radius.cpp:222(xb=px[b]) + 217(yb=py[b]) + 133 | `a.px[b]`,`a.py[b]` | `a.seg==true ∧ b<bx ∧ ignSame`（`b≥bx` 时窗空，剔除不可达） |
| S23 | 由此得一条可直接对账的判据：**当 `px[b] == py[b]` 时（含单批 0==0），批内号剔除与全局 `j==i` 逐位等价** | 同上 | 同上 | `a.px[b]`,`a.py[b]` | 【推断】纯代数：两表达式在 `px[b]==py[b]` 时恒同 |
| S24 | 剔除发生在"命中判据之内"：先 `d2 <= r2`，再判剔除 | `if (q0 <= r2) { if (!(ignSame && ...)) { ... } }` | radius.cpp:132-139（以第 0 路为例） | — | 恒执行；等价于 `hit && !removed` |
| S25 | 被剔除的命中**不占槽、不递增 cnt、不消耗 K** | `++cnt` 只出现在剔除分支之后 | radius.cpp:136（第 0 路），同构 144/152/160/171 | — | 恒执行（剔除 == 视为未命中） |

### 1.5 输出布局与填充

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S26 | 槽基址 = **全局查询号** × K（不是批内号） | `const int64_t slot = i * k;` | radius.cpp:121 | `i`（全局）、`a.k` | 恒执行 |
| S27 | 写入 `out[0]` = 全局查询号 i | `o0[slot + cnt] = i;` | radius.cpp:134,142,150,158,169 | `i` | 命中且未被剔除 |
| S28 | 写入 `out[1]` = **x 全局号** j（不是批内号 `j-xb`） | `o1[slot + cnt] = j;`（主路 `j+0..j+3`） | radius.cpp:135,143,151,159,170 | `j`（全局） | 同上 |
| S29 | `(-1,-1)` 填充：从 `cnt` 填到 `K-1`（含 `cnt==K` 时零次） | `for (int64_t c = cnt; c < k; ++c) { o0[slot+c] = -1; o1[slot+c] = -1; }` | radius.cpp:179-182 | `cnt`,`a.k` | 每条查询**必然**执行一次（L177 标签之后无 return/continue） |
| S30 | 是否存在漏填路径：**无** | 见 §1.6 全覆盖论证 | radius.cpp:177-183 | — | 恒成立 |

### 1.6 早退 / r 分支 / 全覆盖论证

| ID | 决策 | 精确表达式 | 行号 | 依赖变量 | 生效条件 |
|---|---|---|---|---|---|
| S31 | `r=0` / `r<0` 的等价分支存在：**`r2 <= 0` ⇒ 整段不扫、全填 -1** | `if (r2 > 0.0f) { …扫描… }` 之后直接落到填充 | radius.cpp:124（门控）、177（标签）、179-182（填满） | `a.r2` | `r2 <= 0`（含 host 归一后的 r≤0）；`NaN` 也走这里（比较为假） |
| S32 | 注意：kernel **不判 r，只判 r²**；`r<0` 的正确性完全靠 host 的 `r>0 ? r*r : 0` | 同 S06/S31 | radius.cpp:124 + op_host/radius.cpp:68 | `td.r2` | 若 tiling 里塞进 `r2 = r*r > 0`（r<0），kernel 会**产生命中** |
| S33 | first-K 截断点（主路 4 处 + 尾路 1 处） | `if (cnt == k) { goto radius_done; }` ×4；`if (cnt == k) { break; }` | radius.cpp:137,145,153,161（goto）；172（break） | `cnt`,`a.k` | 收满 K 立即停 ⇒ 按**扫描序**保留前 K（不是按距离） |
| S34 | 早退后仍然会填满剩余槽位 | `goto` 跳到 L177 标签，接着 L179-182；`break` 落到 L175 之后同样进 L179-182 | radius.cpp:137→177→179；172→175→179 | — | 恒成立 |
| S35 | 每核处理区间 = `[m*bid/bn, m*(bid+1)/bn)`，无跨核通信 | `args_.q0 = m * bid / bn; args_.q1 = m * (bid + 1) / bn;` | radius.cpp:298-299；早退 L300-302；`m<=0 或 k==0` 早退 L289-291 | `td.m`,`td.k`,`GetBlockNum()`,`GetBlockIdx()` | 恒执行；`bid∈[0,bn)` 由 L294 保护 |
| S36 | 全覆盖：`i` 走遍 `[0,m)`，每 i 恰好一次 `RadiusScanQuery`，其末尾必填 | L203 循环 + L244 调用 + L179 填充 | radius.cpp:203,244,179 | — | 恒成立（⇒ S30） |
| S37 | `k==0` 的隐形依赖：若 `td.k==0` 而 m>0，L289 之前不 return 的话，L137 的 `cnt==k` 永假、`o0[slot+cnt]` 会越界写 | `if (m <= 0 || td_.k == 0u) { return; }` 是唯一保护 | radius.cpp:289、121、134、137 | `td.k` | 仅在 `td.k==0`；当前被 L289 挡住 |

### 1.7 4 路展开 vs 尾路：逐条等价性对比

| 维度 | 主路（4 点展开） | 尾路（标量） | 等价？ |
|---|---|---|---|
| 循环条件 / 覆盖 | `j + 4 <= xe` ⇒ 只处理 `j+0..j+3 < xe`（radius.cpp:127） | `j < xe`（radius.cpp:165） | ✓ 主路吃掉 `[xb, xb+4q)`，尾路吃剩下的 `[xe-rem, xe)`；**无重叠、无空洞** |
| 迭代步长 / 序 | `j += 4`，路内按 `+0,+1,+2,+3` 顺序判（radius.cpp:128-163） | `++j`（radius.cpp:165） | ✓ 都是全局 j 严格升序（S18） |
| 命中判据 | `q_m <= r2`，`<=`（radius.cpp:132,140,148,156） | `d2 <= r2`，`<=`（radius.cpp:167） | ✓ 同运算符、同精度（都是 float32 比较） |
| 剔除表达式 | `((j+m) - xb) == (i - yb)`（radius.cpp:133,141,149,157） | `(j - xb) == (i - yb)`（radius.cpp:168） | ✓ `j+m` 与 `j` 同值同类型（int64） |
| 写入内容 | `o0[slot+cnt]=i; o1[slot+cnt]=j+m;`（radius.cpp:134-135 等） | `o0[slot+cnt]=i; o1[slot+cnt]=j;`（radius.cpp:169-170） | ✓ |
| cnt 递增与满 K 判据 | `++cnt; if (cnt==k) goto radius_done;`（radius.cpp:136-137 等） | `++cnt; if (cnt==k) break;`（radius.cpp:171-172） | ✓ 判据同；`goto` 与 `break` 都离开扫描、落到 L177/L179 |
| 边界读 | 只读 `j+3 < xe` 的点 ⇒ 不越界（radius.cpp:127 的不变式） | 只读 `j < xe` | ✓ |
| **唯一差异** | 4 个 d2 **先算后判**：即使第 0 路已填满 K，`q1..q3` 的乘加/读 GM 仍已发生（radius.cpp:128-131 在 L132 之前） | 逐点算逐点判 | **语义等价**（只是多读了 ≤3 个**仍在窗内**的点，不改任何写出）；属性能问题不属语义问题 |

> 结论：4 路与尾路**语义严格等价**。等价性依赖三个前提：(a) `k>=1`（见 S37）；(b) `xe>=xb`（契约保证 `px` 单调，S15）；(c) int64 无溢出（`j<=N<=1e6`）。

### 1.8 数据类型/算术（对语义贴边的影响）

| ID | 决策 | 精确表达式 | 行号 | 生效条件 |
|---|---|---|---|---|
| S38 | 判据是**平方距离**与 r² 比较，含等号 | `a0*a0 + a1*a1 (+ a2*a2) <= r2` | radius.cpp:96,99(FP16 2D/3D)；106,109(FP32)；比较 L132 等 | 恒执行 |
| S39 | fp16 用**手写位变换**升 fp32，再全程 fp32 运算（可能逐位复现 numpy 的 fp16→fp32 转换，但**不**复现 numpy 半精度逐步舍入） | `RadiusHalf2Float` | radius.cpp:67-87；y 行装载 L234-237；x 侧 L93-101 | `td.isFp16 != 0`（L303、305-306） |
| S40 | 固定 4 个模板实例（D∈{2,3} × FP16∈{false,true}） | `RadiusRunRange<3,true>/<2,true>/<3,false>/<2,false>` | radius.cpp:305-309；`d3 = (td_.d == 3u)` L304 | 恒执行 |

---

## 2. 越界风险清单（GM 读 `px[b]` / `py[b]` / `px[b+1]` / `py[b+1]`）

前提（来自 host，`op_host/radius.cpp:36-39`）：`px` 分配长度 `Rx = bx+1`，`py` 长度 `Ry = by+1`，`bx/by ≥ 0`。
AscendC 上越界读 GM **不报错、返回脏数据**，所以下列判定按"是否可能读到分配区以外"给。

| # | 读点 | 表达式 | b 的取值域（本行执行时） | 是否越界 | 说明 |
|---|---|---|---|---|---|
| R1 | radius.cpp:195 | `a.py[mid] <= a.q0` | `mid ∈ [0, by-1]`（`lo=0,hi=by-1`，L191-194） | **否** | 仅在 `a.by > 0`（L190）时执行；`by≥1 ⇒ Ry≥2`，`mid ≤ by-1` 在界内 |
| R2 | radius.cpp:205 | `a.py[b + 1] <= i` | `b+1 < a.by`（短路已保证） | **否** | 条件是 `(b+1) < a.by`，故 `b+1 ≤ by-1`，界内 |
| R3 | radius.cpp:217 | `a.seg ? a.py[b] : 0` | `by>0` 时 `b ∈ [0, by-1]`；**`by==0` 时 `b=0`**（二分被 L190 跳过） | **否（但语义空转）** | `by==0 ⇒ Ry==1`，`py[0]` 是**分配区内**的最后一个元素（通常等于 M）⇒ 不越界，但 `yb = py[0] = M`，`i - yb < 0`，剔除**永不触发**。若 `Ry==0`（ptr_y 是空张量，违反题面 `Ry=By+1≥1`，data/statements.md:268）则此处是**真正的越界读** |
| R4 | radius.cpp:222 | `xb = a.px[b]` | 仅 `a.seg ∧ b < a.bx` ⇒ `b ∈ [0, bx-1]` | **否** | `b ≥ bx` 走 L225-226（`{0,0}`），**不读 px**；`seg==false` 时整个块不进（L220），**完全不读 px**。`b ≥ bx` 与 `b ≥ by` 都不会越界 |
| R5 | v173:237（对照） | `xe = a.px[b + 1]` | 仅 `b < a.bx` ⇒ `b+1 ∈ [1, bx]` | **否** | `px` 长度 `bx+1`，最大合法下标正是 `bx` ⇒ 恰好压在最后一格上，安全 |
| R6 | x 点读（`RadiusDist2` 内部） | `p = base + j*DD`，`j ∈ [xb, xe)` | 见 S14-S17 | **契约内否** | `seg==false`：`[0, N)`；`seg==true ∧ b<bx`：`[px[b], N)`。**右端恒被 `a.n` 钳住**（v115 根本不读 `px[b+1]`）；左端只有 `px[b]`，其安全依赖题面「`px` 单调不减且 `px[bx]=N`」⇒ `0 ≤ px[b] ≤ N` |
| R7 | y 点读 | `yh = y + i*DD`（L234）/ `yf = y + i*DD`（L239） | `i ∈ [q0,q1) ⊂ [0, m)` | **否** | m 由 shape_y 得（op_host/radius.cpp:35,58） |
| R8 | 输出写 | `o0[slot+cnt]`、`o1[slot+cnt]` | `slot=i*k`，`cnt < k` ⇒ `< m*k` | **否** | `o1 = o0 + m*k`（L277），最远写到 `2*m*k-1` |

**结论（越界）**：
1. v115 在**契约内没有越界读**；`b ≥ bx` 与 `b ≥ by` 两种情形都被 S16/L205 的短路保护住（R2/R4）。
2. 唯一"读得到但语义空转"的点是 **R3（L217，`td.by == 0` 时读 `py[0]`）** —— 若将来把 `by` 的钳位从 `≥0` 改成允许 0 且 `ptr_y` 给 1 元素以外的形状，就在这里出静默脏读。
3. v115 相对 v173 **多一层隐式保护**：窗口右端是 `a.n`（x 行数），而 v173 的右端直接信任 `px[b+1]`（R5）——v173 因此**丢掉了"窗右端 ≤ N"这个钳位**，`px` 一旦与 x 不同步（`px[bx] != N`）就是静默 GM 越界读。
4. **坐标轴别名风险（不是越界，但是静默错误源）**：`b` 是 **y 的批号**（S09-S11），却被拿去索引 **x 的 `px`**（L222）。`bx != by` 时这个"第 b 个 x 批"只是一次**按序号对齐的假设**，题面并未定义（data/statements.md:267-271 只保证各 ptr 自身单调）。当 `by > bx` 时，y 的高批号查询全部落进 S16 的空窗；当 `bx > by` 时，x 的高编号批**永远扫不到**。

---

## 3. `a.seg` 的真实作用域

### 3.1 所有依赖 `a.seg` 的行（v115 全文仅 3 处）

| 行号 | 内容 | 作用 |
|---|---|---|
| radius.cpp:275 | `args_.seg = (td.bx > 1u);` | **唯一赋值点**；与 `ignoreSame` **无关** |
| radius.cpp:217 | `const int64_t yb = a.seg ? a.py[b] : 0;` | 剔除基准：真 `py[b]`，假 `0` |
| radius.cpp:220 | `if (a.seg) {` … L228 `}` | 窗的开关：真走 S15/S16，假走 S14 全量窗 |
| radius.cpp:53（注释/默认值） | `bool seg = false;` | 结构体默认值 false（hostsim 不走 SetTiling 时的兜底） |

> 明确：`a.seg` 在 v115 里是 **`bx > 1` 的同义词**，不是注释 L53 说的 "ignore_same_index 为真"。注释与代码不符见 §6 第 3 条。

### 3.2 把 `seg` 从 `(bx > 1)` 改成别的值会怎样

| 假设改法 | 窗 | 剔除基准 | 行为变化 | 证据行 |
|---|---|---|---|---|
| `seg = (bx > 1)`（现状） | `bx≤1` 全量 `[0,N)`；`bx>1` 后缀 `[px[b],N)`，`b≥bx` 空 | `bx≤1` ⇒ `yb=0`（全局剔除）；`bx>1` ⇒ `yb=py[b]`（批内号） | —— | L275,217,220 |
| `seg = true`（恒真） | 所有拓扑都走 `[px[b],N)`（`bx≤1` 时等于 `[0,N)`） | 恒 `py[b]` | **`bx==1 ∧ by>1` 的剔除从全局 `j==i` 变成批内 `(j-px[0])==(i-py[b])`**；`bx==1 ∧ by==1` 仍等价（`px[0]=py[0]=0`） | L217,220 |
| `seg = false`（恒假） | 恒全量 `[0,N)` | 恒 0 | 变成 `full-attr-global-scan`（v12/v22 那一族）：跨批配对 + 全局剔除 | L217,218,219,220 |
| `seg = (by > 1)` | `by≤1` 全量；`by>1` 后缀 | 同上分档 | 门控从"x 多批"换成"y 多批"；`bx>1 ∧ by==1` 会退回全量窗 | 【推断】由 L275 的替换直接推出 |
| `seg = ignSame`（旧注释 L53 的口径） | `ign=false` ⇒ 全量窗；`ign=true` ⇒ 后缀窗 | 同上 | 与现状的差别：`bx>1 ∧ ign=false` 时窗从后缀退成全量（v115 现在即使不剔除也用后缀窗） | 【推断】 |

### 3.3 核心确认：`yb = a.seg ? a.py[b] : 0` 让剔除在 `seg==0` 时**静默退化成全局号**（属实）

代数链（每一环都有行号）：
1. `a.seg == false` ⇒ `yb = 0`（radius.cpp:217 的三元表达式取第二支）。
2. 同一条件下 `xb = 0`：`int64_t xb = 0;`（radius.cpp:218）且 `if (a.seg)` 块不进（radius.cpp:220），所以没有 `xb = a.px[b]` 覆盖。
3. 代入 L133：`(j + 0) - 0 == (i - 0)` ⇔ **`j == i`**（尾路 L168 同理）。
4. 触发条件：`a.seg = (td.bx > 1u)`（radius.cpp:275）⇒ **`bx ∈ {0,1}` 的所有拓扑**（含单批，含 `bx==1 ∧ by>1`）。
5. 所以 v115 的"批内号剔除"只在 **`bx > 1`** 时才真的是批内号；`bx ≤ 1` 时它是**全局 `j==i`**，且这一点在代码里没有任何显式分支、没有注释提示 ⇒ **静默**。

> 补充（S23）：`bx > 1` 时，只要 `px[b] == py[b]`，批内号剔除与全局剔除的输出**逐位相同**。所以"v115 与 v114（后缀+全局剔除）不同"这一论断，其差异只可能来自 **`px[b] != py[b]` 的批**（即两套 ptr 不同源/不同拓扑）。

---

## 4. 与 `v173-closedattrg` 的差异

### 4.1 独立复核（不采信 `build/cellrank/diff_v115_v173.txt` 的选摘）

用 `build/audit/_diff_v115_v173.py`（difflib 逐文件 unified diff，脚本见该路径）对两个**整包**比对的结果：
- 两个目录**文件集合完全相同**（各 8 个文件）；
- 只有 **2 个文件**有差异：`op_kernel/radius.cpp`（60 个变行）与 `NOTES.md`（59 个变行）；
- `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、三个 `CMakeLists.txt` **逐字节相同**（difflib 对这些文件零输出；v115 的 `op_host/radius.cpp` md5 = `F7C2757B5FD9BF91AF56F943F950F74E`）。
- ⇒ 语义差异**只能**来自 `op_kernel/radius.cpp`；`build/cellrank/diff_v115_v173.txt` 摘录的 hunk 与独立 diff 一致（它省略了 NOTES.md 与文件头注释 hunk，未漏任何代码 hunk）。

### 4.2 v173 是否"只改了两处语义"—— 结论：**语义轴是两条，但机械改动有三处**

| 改动 | v115 | v173 | 是否语义变化 | 在什么条件下才真的改变输出 |
|---|---|---|---|---|
| ① 窗右端 | `xe = a.n;`（radius.cpp:223，后缀） | `xe = a.px[b + 1];`（radius.cpp:237） | **是**（轴：suffix→closed） | `b < a.bx` 且 `px[b+1] < N` 的拓扑（即 `bx>1` 且批间有后续点）；单批时 `px[1]==N` ⇒ 无变化 |
| ② 剔除判据 | `(j-xb)==(i-yb)` 5 处（radius.cpp:133,141,149,157,168） | `j==i` 5 处（radius.cpp:143,151,159,167,178） | **是**（轴：attrlocal→attrglobal） | `ignSame ∧ px[b] != py[b]`；两套 ptr 同源的拓扑上无变化（S23） |
| ③ 门控 | `if (a.seg) { if (b<bx){…} else {0,0} }`（radius.cpp:220-228） | 无条件 `if (b < a.bx) { xb=px[b]; xe=px[b+1]; }`（radius.cpp:233-238） | **基本是 no-op，但有一个真变化窗口** | 在契约不变式（`px[0]=0`、`px[bx]=N`）下：`bx>1` 时 v115 的 `seg` 恒真 ⇒ 门控本来就没关，**无变化**；`bx==1 ∧ by==1` 时 `[px0,px1)==[0,N)` ⇒ **无变化**；**只有 `bx==1 ∧ by>1`**（或多批 y + 单批 x）：v115 给**全量窗**，v173 给**空窗**（`b≥1` 时）⇒ **真变化**。若契约被破坏（`px[0] ≠ 0`），门控去掉也会引入变化 |
| 附带 | `const int64_t yb = a.seg ? a.py[b] : 0;`（radius.cpp:217）；`RadiusScanQuery(..., int64_t yb, ...)`（radius.cpp:116） | 该行与参数**整体删除**（v173:126 签名无 `yb`） | 不是第三条独立语义，是 ② 的实现前提 | — |
| 附带 | `args_.seg = (td.bx > 1u);`（radius.cpp:275） | 同式仍在（v173:285），但**内核里再无任何读点** | **死字段**（赋值无用） | 恒无效 |
| 附带 | `a.n` 在窗里被读（radius.cpp:219/223） | v173 内核**完全不读 `a.n`**（只赋值 v173:278） | **死字段** | 恒无效；副作用是 §2 结论 3 的"丢钳位" |

**"v173 里还有没有别的语义变化 / 新的越界 / 删掉 yb 后有没有别处还在用"**：
1. **没有别的语义变化**：v173 的 y 行装载、fp16 位变换、4 路/尾路结构、first-K、`(-1,-1)` 填充、`slot=i*k`、`o1=o0+m*k`、r² 门控、核划分，与 v115 **逐行同构**（独立 diff 只给出上述 hunk）。
2. **`yb` 删得干净**：v173 全文 `yb` 仅出现在 2 条**注释**里（v173:124、v173:6），**没有任何代码使用**；`(j-xb)` 也一并消失 ⇒ 不存在"删了 yb 但还有地方引用"的残留。
3. **新的越界只有 `px[b+1]`（R5）**，由 `b < a.bx` 保护，**不越界**；但如 §2 结论 3 所述，v173 把窗右端完全交给输入 `px`，**失去了 v115 的 `xe = a.n` 隐式钳位**——`px[bx] != N` 时 v173 会静默读到 x 之外，而 v115 不会。
4. **`px[0] != 0` 的拓扑**：v173 的窗左端 `px[0]` 不再被 `[0,N)` 兜底（v115 在 `bx≤1` 时直接给 `[0,N)`），所以左端也丢了钳位。这是 `bx==1` 下的唯一实质退化点。

### 4.3 v173 与题面的对齐关系（供引用时区分"代码事实"与"契约主张"）

- 题面 data/statements.md:254：`剔除条件 = x 的全局序号等于查询全局序号 i` ⇒ 对应代码 `j == i`（v173:143 等）。
  同一句的括号 `（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）` 只有在"j 指批内下标"时才自洽，**与主句是坐标系不同的两种写法**；主句是"全局号相等"。
- 题面 data/statements.md:271：`批内按 x 扫描序（升序）截断` + data/statements.md:310：`禁止跨 batch 配对` ⇒ 对应 v173 的闭合窗 + `b≥bx` 空窗。
- v115 的 `[px[b], N)` 与 data/statements.md:310 直接冲突（它的窗会跨到后续批）。

---

## 5. 改语义的最小改动点表（只给行号 + 替换表达式，**不写代码到 ops 下**）

> 全部基于 v115 现状。`L.a → b` 表示把该行替换成 b；"删"表示删掉该行/该块。

### 5.1 闭合窗 + 批内号剔除（`closed-attr-local-scan`）

| 改点 | 行号 | 现在 | 替换为 |
|---|---|---|---|
| 窗右端 | radius.cpp:223 | `xe = a.n;          // [v84] 后缀窗…` | `xe = a.px[b + 1];` |

**只需 1 行**。理由（代数，可自证）：
- `seg==true ∧ b<bx`：唯一执行到 L223 的分支 ⇒ 变闭合窗（S15→闭合）。
- `seg==false`（`bx≤1`）：窗走 L218-219 `[0,N)`；闭合窗本应是 `[px[0], px[1]) = [0, N)`（契约 `px[0]=0, px[1]=N`）⇒ **不改也对**。
- `b≥bx`：仍走 L225-226 `{0,0}`（空），符合"越界批整段 -1"。
- 剔除保持 `(j-xb)==(i-yb)`（L133/141/149/157/168 不动），`yb` 保持 L217。
- ⚠ 该改动**保留** `seg` 门控 ⇒ `bx==1 ∧ by>1` 时 y 的高批号查询仍走全量窗（与 v173 不同）。若也要那一条，见 5.4。

### 5.2 后缀窗 + 全局号剔除（`suffix-attr-global-scan`）

| 改点 | 行号 | 现在 | 替换为 |
|---|---|---|---|
| 4 路剔除 ×4 | radius.cpp:133, 141, 149, 157 | `if (!(ignSame && ((j + n) - xb) == (i - yb)))` | `if (!(ignSame && (j + n) == i))` |
| 尾路剔除 | radius.cpp:168 | `if (!(ignSame && (j - xb) == (i - yb)))` | `if (!(ignSame && (j) == i))` |
| （可选，纯清理） | radius.cpp:116, 217, 244 | `yb` 参数 / 定义 / 实参 | 删除三处的 `yb`（不改也正确：届时 `yb` 成未用局部变量） |

**共 5 行（可选清理再加 3 处）**。窗相关代码（L217-228）一行不动，`yb` 留着不影响正确性（只变成未使用的局部变量）。

### 5.3 全量窗 + 批内号剔除

| 改点 | 行号 | 现在 | 替换为 |
|---|---|---|---|
| `yb` 必须无条件来自 `ptr_y`（否则 `bx≤1` 时又退化成全局） | radius.cpp:217 | `const int64_t yb = a.seg ? a.py[b] : 0;` | `const int64_t yb = a.py[b];`（前提 `Ry≥1`，见 R3） |
| 干掉批窗 | radius.cpp:220-228 | `if (a.seg) { if (b < a.bx) { xb = a.px[b]; xe = a.n; } else { xb = 0; xe = 0; } }` | **删掉整个块**，只留 L218-219 的 `xb = 0; xe = a.n;` |
| 剔除 | radius.cpp:133/141/149/157/168 | 不动 | 不动（已是批内号） |

**共 2 处（1 行替换 + 1 块删除）**。注意：此时 kernel **完全不读 `px`**（`a.px` 唯一读点 L222 被删）。

### 5.4 逐批遍历（每个查询只看 `b` 对应的 x 批，`b≥bx` 整段空；无 `seg` 门控）

| 改点 | 行号 | 现在 | 替换为 |
|---|---|---|---|
| 窗默认值 | radius.cpp:219 | `int64_t xe = a.n;` | `int64_t xe = 0;` |
| 门控 + 越界批 | radius.cpp:220-228 | `if (a.seg) { if (b < a.bx) { xb = a.px[b]; xe = a.n; } else { xb = 0; xe = 0; } }` | `if (b < a.bx) { xb = a.px[b]; xe = a.px[b + 1]; }`（去掉 `a.seg` 包裹，去掉 else，右端取 `px[b+1]`） |
| 剔除基准（若要"批内号"） | radius.cpp:217 | `const int64_t yb = a.seg ? a.py[b] : 0;` | `const int64_t yb = a.py[b];`（保持批内号）；若改用全局剔除则删掉该行 + 见 5.2 |

**共 2 处（或 3 处）**。这就是 v173 的窗（v173:233-238）。**5.4 与 5.1 的唯一实质差别**：`bx==1 ∧ by>1` 时，5.1 给全量窗、5.4 给空窗（见 §4.2 ③）。

---

## 6. 注释与代码不符清单（注释**不是**语义来源）

| # | 位置 | 注释说什么 | 代码实际是什么 | 判定 |
|---|---|---|---|---|
| M1 | radius.cpp:8-9（C4） | "剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）" | `(j - xb) == (i - yb)`（L133/141/149/157/168），`xb`/`yb` 来自 L222/L217 ⇒ **批内下标** | **直接矛盾**（这是最危险的一条：按注释推断会得出 `j==i`） |
| M2 | radius.cpp:12（C7） | "禁止跨 batch 配对：x 范围**只取** `ptr_x[b]`" | `xb = px[b]` 但 `xe = a.n`（L223）⇒ 一直扫到数组末尾，**跨批** | **直接矛盾** |
| M3 | radius.cpp:53-54 | `seg` 字段："`ignore_same_index` 为真 ⇒ 走分 batch + 批内对角线剔除分支" | `args_.seg = (td.bx > 1u);`（L275）——与 `ignoreSame` **完全无关** | **直接矛盾** |
| M4 | radius.cpp:216 | "[v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口" | 窗只由 `a.seg`（=bx>1）门控（L220）；`ign=false ∧ bx>1` 时**照样**走批窗/后缀窗 | **直接矛盾** |
| M5 | radius.cpp:208-215（v12 结论） | "golden 的实现是朴素 numpy 全量扫，**完全不用 ptr_x/ptr_y**" | 与同文件 C7（L12）、与 L220-228 的实际逻辑、与 v173 的定案（`build/cellrank/REPORT.md:11`）全部冲突 | 注释是**历史推断**而非代码事实；引用时不得当作语义证据 |
| M6 | radius.cpp:270-274（v84 依据） | "golden 在用例 2 填充 78.75%…窗口比一个 batch 宽" ⇒ 推出"唯一满足的窗口是 `[px[b], N)`" | 这是**平台读数反推**，不是代码可验证事实；且与 C7/M2 自相矛盾 | 【推断】链，未在代码中体现 |
| M7 | radius.cpp:5（C1） | "批内按 x 全局序号升序扫描" | `seg==true` 时从 `px[b]` 一直升序扫到 N（跨批）；`seg==false` 时从 0 扫到 N | 措辞与"批内"不符（升序本身属实，S18）。**别据此认为任务是批内** |
| M8 | radius.cpp:123 | "C3: r <= 0 ⇒ 无命中（题面…）" | kernel 判的是 `r2 > 0.0f`（L124），`r` 字段不在 `RadiusCoreArgs` 里；`r<0` 的正确性靠 host（op_host/radius.cpp:68） | 依赖关系未写明（非矛盾，但"r<=0"这个表述在 kernel 层不成立） |
| M9 | radius.cpp:3（`[v01]` 纯标量版） | 文件头仍称 v01 | 本包已经是 v115（L270-276 已改过 seg/ignSame 语义） | 版本标签过期 |
| M10 | radius.cpp:26-29 / 66 / 189 | 工具链符号、fp16 逐位对拍、B 可能到 1e6 等**能力断言** | 无法从本文件证实/证伪 | 标记为**不可本地验证**；引用需另找出处 |

> 反向确认（注释**对**的地方，可安全引用）：L11（C6 定槽位 `[i*K,(i+1)*K)`，对应 L121）、L13（C8 row0/row1 布局，对应 L277）、L16（workspace=0、无 SyncAll，对应 L313-324 无 workspace 使用）、L18-19（4 点展开、只填尾槽，对应 L127/L179）、L21-23（CORE 段标记，对应 L36/L248，`tools/radius_hostsim.py:43-44` 依赖它们）、L114（从 xb 扫到 xe、收满 k 停、余槽填 -1，对应 L125-182）、L178（C6 填充，对应 L179-182）。

---

## 7. 一句话结论

**v115 的真实语义格（四元组）是 `suffix-attrlocal-global-scan`，但带一个由 `bx>1` 驱动、会把整格降级成 `full-attr-global-scan` 的隐式门控**——
即「窗 = `[px[b], N)` 后缀窗，当且仅当 `td.bx > 1`；否则 `[0, N)` 全量窗」—「剔除 = 批内号 `(j-xb)==(i-yb)`，其中 `yb = seg ? py[b] : 0`，故 `bx ≤ 1` 时静默退化为全局 `j==i`」—「坐标系 = 全局号（槽基址 `i*K`、`out[0]=i`、`out[1]=j`）」—「扫描序 = x 全局下标严格升序、first-K 扫描序截断」；
**依据是 radius.cpp:275（`seg = bx>1`）、217（`yb = seg ? py[b] : 0`）、218-219 与 220-228（窗）、133/141/149/157/168（剔除）、121/134-135/169-170/277（全局坐标系 + 槽位）、127/165/137/172（升序与 first-K）、179-182（`(-1,-1)` 填充）。**

---

## 8. 复现与取证

| 项 | 值 |
|---|---|
| 审计对象 | `ops/radius/v115-suffixlocal/op_kernel/radius.cpp`（324 行）md5 `3D62A5844B0E1975D031AA4F318650DD` |
| 对照对象 | `ops/radius/v173-closedattrg/op_kernel/radius.cpp`（334 行）md5 `E2E32D07CBCC28B69DEA14ADFF2C6DCA` |
| host | `ops/radius/v115-suffixlocal/op_host/radius.cpp` md5 `F7C2757B5FD9BF91AF56F943F950F74E`（与 v173 同名文件逐字节相同） |
| 独立 diff 脚本 | `build/audit/_diff_v115_v173.py`（difflib 全包比对；两包文件集合相同，仅 `op_kernel/radius.cpp` 与 `NOTES.md` 有差异） |
| 题面 | `data/statements.md:242-310`（04 Radius） |
| 只读锚点 | `ops/radius/v115-suffixlocal/op_kernel/radius_tiling.h`（20 行，字段注释）、`tools/radius_hostsim.py:185-214`（47 格语义开关表，其 `case 16` 标注即 `[v115] [px[b], N) + 批内号剔除`，与本表 S15+S19 一致，可作旁证） |
| 未做的事 | 未跑编译、未提交、未 `git`、未改 `ops/**`、`tools/**`、`data/**`；仅新建本文件与 `_diff_v115_v173.py` |
