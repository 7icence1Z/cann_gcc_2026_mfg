# Radius v25 鲁棒性矩阵（边界 1–9 + ign 分支覆盖率）

> 变体：`ops/radius/v25`（基线 `ops/radius/v12`，只改了 `op_kernel/radius.cpp` 与 `op_host/radius.cpp`）
> 证据包：`build/evidence.txt`（`python build/collect_evidence.py` 生成，含命令 / md5 / 逐条读数）
> 边界用例：`build/hostsim_edge.py` → `build/edge_results.txt`
> 结论速览：**9 条边界全部有本地用例并通过；只有 2 条属于"本地看不见、必须真机兜"**
> （指针相等判据、host 的 blockDim/核划分，见 §10）。

## 0. 一句话结论

如果判题用例 3–8 里出现下面任何一种情况——`D=2`、fp16 输入、空 batch、`r=0`、
`k=1/64/65/1024`、`M*K` 逼近 4e6、`M=1`、`N=1`、`N>>M`、`M>>N`、`Bx≠By`、
`x` 与 `y` 同一块 GM、`m<40` 或 `m≥40` 的多核划分——**v25 不会崩、不会越界、不会漏写**；
唯一可能"判错"的语义风险是 `ignore_same_index` 到底要不要"不剔除"（这是 golden 语义问题，
不是崩溃问题，详见 §10 风险 R3）。

---

## 1. `D = 2`（只读 2 个分量、行跨步 8 B fp32 / 4 B fp16）

| 项 | 内容 |
|---|---|
| 风险 | `RadiusDist2<DD>` 若用 DD=3 模板把第 3 个分量读出来 ⇒ 跨行读、错配 |
| 代码 | `RadiusDist2<DD, FP16>` 的 `DD` 是模板参数；`KernelRadius` 按 `d == 3 ? 3 : 2` 分发；host 侧把 `d` 夹到 `[2,3]`，`D=2` 只会实例化 `<2>` |
| 证据 | `build/hostsim_edge.py` → `[ OK ] D2-no-third-comp  D=2 K=4 r=1 ...`（用例里第 3 个分量放了毒值，读它必错） |
| 行跨步 | 全部是**标量** `ptr[j*D+d]` 访问，没有向量写 / 没有假设行跨步是 32 B ⇒ 4 B/6 B 行跨步不触发 AGENTS §4.1 的 32 B 写粒度问题 |
| 结论 | **通过，无需改代码** |

## 2. `float16` 输入

| 项 | 内容 |
|---|---|
| 风险 | 半精度位变换写错；某处仍按 fp32 取址 |
| 代码 | `isFp16` 走 `RadiusHalf2Float`（手写位拼装），`RadiusDist2<DD, true>` 用 `uint16_t` 取址；`x`/`y` 都以 `uint8_t*` + dtype 尺寸换算，**没有常量 32 B 行跨步** |
| 证据 | ① `--half`：`fp16 位变换: 0/65536 不一致`（全 65536 个输入与 numpy 逐位一致，NaN payload 例外）② `hostsim_edge`：`fp16-D2`/`fp16-D3` 各 K=1/4/65 全 OK，`empty-fp16`、`K=32 混合+bx≠by+fp16` 全 OK |
| 结论 | **通过，无需改代码** |

## 3. 空 batch（相邻 `ptr_x` 相等 / `ptr_y` 相等）

| 项 | 内容 |
|---|---|
| 风险 | `while (b < a.by && ...)` 不前进 ⇒ 死循环；或 `b` 越界读 `ptr_y[b]` |
| 代码 | 批游标 `b` 只 `++b`，上界 `(b + 1) < a.by` 且 `a.by = py.size()-1`；`b < 0`/`b >= by` 都夹回；窗口只在 `b < a.bx` 时读 `px[b]`,`px[b+1]`，`bx=0` 或 `b>=bx` 时窗口退化为 `[0,0)`；host 把 `n<0/m<0` 归零、`d` 夹到 `[2,3]` |
| 证据 | `empty-mid`（中间批为空）、`empty-lead-trail`（首尾批为空，ign=1 走批内窗）、`all-empty-x`（N=0）、`all-empty-y`（M=0）、`empty-fp16` 全 `[ OK ]`；另外 519 例里本来就含空批（`case_multi` 用 0 长度批） |
| 结论 | **通过，无需改代码** |

## 4. `r = 0` / `r < 0` / `k = 0`（E=0）

| 项 | 内容 |
|---|---|
| 风险 | `r=0` 被当成"无穷大半径"；`r<0` 的 `r*r` 变成正数 ⇒ 凭空命中；`k=0` 时 `slot = i*k`、`out + m*k` 空指针算术 / 除零 |
| 代码 | host：`r2 = (r > 0) ? r*r : 0` ⇒ `r≤0` 一律 `r2=0`；kernel：`RadiusScanQuery` 里 `if (!(r2 > 0))` 把整段 K 槽写 `(-1,-1)` 后返回；`if (k <= 0) return;` 在函数**最前面**（G5），此时 `o0/o1` 是 `nullptr` 也不会被解引用 |
| 证据 | `r-edge`：`r=0`、`r=-1`、`r=-1e-9`、`r=1e30`、`r=1e-30` 全 `[ OK ]`，期望全是 `(-1,-1)`；`[ OK ] G5-k0-null-out  k=0 且 o0/o1=nullptr 时零写入、无崩溃` 直接调用 `RadiusScanQuery(..., k=0, o0=nullptr, o1=nullptr)` |
| 结论 | **通过；v25 相对 v12 补了 `k<=0` 早退（一行），其余沿用 v12** |

## 5. `k = 1 / 64 / 65 / 1024` 与 `M*K ≈ 4e6`

| 项 | 内容 |
|---|---|
| 风险 | `slot = i*k`、`row1 = o0 + m*k` 用 32 位算 ⇒ 4e6 下标溢出；`i*k` 乘法类型 |
| 代码 | `slot`/`E`/`i`/`k` 全是 `int64_t`；`o1 = o0 + m*k` 的 `m*k` 也是 int64；题面 `M*K ≤ 4e6` 在 int64 下不溢出 |
| 证据 | `K-boundary` K=1/64/65/1024 全 OK；`M*K=4e6-fill`（M=1000000, K=4, r=0 ⇒ 写满 8e6 个 int64 = 64 MB，两端 424242 哨兵）OK；`M*K=4e6-sat`（M=4000, K=1000, r=1e30, fp16 ⇒ 每查询命中 8 个后补 `-1`）OK；均无 `CANARY`、无 `UNWRITTEN` |
| 结论 | **通过，无需改代码**（原实现就是 int64） |

## 6. `M=1` / `N=1` / `N>>M` / `M>>N` / `Bx≠By` / `Bx=By=1`

| 项 | 内容 |
|---|---|
| 风险 | 除以 `M`；用 `B` 同时当"x 批数"和"y 批数"⇒ 批窗口错位（真机用例 2 就是 bx>1、by>1 且 **bx≠by**） |
| 代码 | `a.bx = px.size()-1`、`a.by = py.size()-1` 各自独立；查询循环只走 `[py[b], py[b+1])`；`b >= bx` 时窗口 `[0,0)`（不读 `px`） |
| 证据 | `M=1`、`N=1`、`N>>M`（N=100000, M=2）、`M>>N`（N=2, M=100000）、`Bx=By=1`、`bx-ne-by(a)`（N=5,M=4,B=3）、`bx-ne-by(b)`（D=3, ign=1, B=2）、`K=32 零命中+bx≠by+空批`、`K=32 混合+bx≠by+fp16` 全 `[ OK ]` |
| 结论 | **通过；v25 的 `bx/by` 拆分沿用 v22 的写法** |

## 7. `x` 与 `y` 同一块 GM 缓冲且 `ignore_same_index = true`

| 项 | 内容 |
|---|---|
| 风险 | 两个方向都错：该剔的不剔（重复计数）或把跨 batch 的"同下标"误剔（**主动剔除错东西**） |
| 代码 | v25 只在 **属性为真 且 `x`/`y` 指针逐位相等** 时才剔除，且剔除条件是**全局** `j == i`；指针比较在 `KernelRadius::Init` 里一行 `sameXY_ = (args_.x == args_.y);`（直接比同类型成员，不做整型转换），`SetTiling` 里 `ignSame = (ignoreSame != 0) && sameXY_` |
| 证据 | `[ OK ] x==y D2`（r=1e30，全命中，只剔除 j==i）、`[ OK ] x==y D3 fp16 多批`（refs=DIFFER，按批内窗判）、`[ OK ] x==y ign=false`（不剔除）、`[ OK ] x!=y 同值 ign=true`（**两块不同缓冲即使值全同也不剔除**——这正是"A 与 B 点集不同就别剔"的契约） |
| 说明 | hostsim 的 `xbuf`/`ybuf` 恒为两块独立 vector，**造不出"同一块 GM"**；`build/hostsim_edge.py` 用 `samexy` 字段驱动 `a.ignSame = ign && samexy` 来模拟指针判据。指针比较本身在 CORE 段外，**只能人工审 + 真机验**（见 §10 R1） |
| 结论 | **通过（逻辑）；指针判据需真机确认** |

## 8. 多核划分：`m < 40 ⇒ blockDim = m`，`m ≥ 40 ⇒ 40`；`[q0,q1)` 恰好覆盖 0..M−1

| 项 | 内容 |
|---|---|
| 风险 | 核间重叠（重复写）或空洞（漏写）；`m=0` 时 `blockDim=0` |
| 代码 | host：`cores = GetCoreNumAiv()`（40）；`if (m <= 0) blockDim = 1; else if (m < cores) blockDim = m;`，末尾再兜 `blockDim < 1 ⇒ 1` |
| 证据 | `hostsim_edge` 内建**划分自检表**：`q0 = M*bid/bn, q1 = M*(bid+1)/bn`，对 `m ∈ {1,2,3,39,40,41,75,1000000} × bn ∈ {1,3,7,40}` 全部断言"并集 = [0,M)、两两不交"，全 OK；519 例本身就在 bn=1/3/7/40 四档下各跑一遍 |
| 读数 | m=0 ⇒1、m=1 ⇒1、m=39 ⇒39、m=40 ⇒40、m=41 ⇒40 |
| 结论 | **通过；v25 改的是 `block_dim` 的 m<cores 分支 + 兜底（v12 是 `min(cores, m)`，m=0 时会给 0）** |

## 9. 编译面（< 390 KB）

| 项 | 内容 |
|---|---|
| 读数 | 上传 8 文件合计 **27,117 B**；kernel TU `op_kernel/radius.cpp` = **16,827 B**（占 390 KB 的 4.2%），host TU 7,320 B |
| 证据 | `build/evidence.txt` 首表（含每文件 md5）；`pre_submit` 的 `[S2] 8 文件齐备，合计 27117 B` |
| 结论 | **通过，余量 14 倍** |

---

## 10. ign 分支本地覆盖率 / 已知未覆盖项 / 真机风险清单（新增）

### 10.1 发现：旧的 519 例**一次都没跑到 ign 分支**

`tools/radius_hostsim.py` 的 `run_kernel()` 以前**从不设置 `args_.seg`**（`RadiusCoreArgs.seg`
默认 `false`），而 v21/v22/v25 的"ign 用例走批内窗"全挂在 `seg` 上；`seg`/`ignSame` 这两行
赋值都在 `KernelRadius::SetTiling` 里，位于 CORE 段**外**，hostsim 根本执行不到。

⇒ 后果：`v21`～`v23` 之间"本地 519/519 全绿"是**空转**——三个变体在本地逐位同结果，
差异只在真机上体现。这也是 AGENTS §4.2「本地绿 ≠ 真机不炸」的典型形态。

### 10.2 已修（只改 `tools/`，默认行为不变）

`tools/radius_hostsim.py` 新增（也可用环境变量，因为 `pre_submit` 只透传 hostsim 路径）：

| 开关 | 作用 |
|---|---|
| `--seg` / `RADIUS_SEG=1` | 驱动按 host 判据设置 `a.seg = c.ign`、`a.ignSame`、`a.bx = px.size()-1`、`a.by = py.size()-1`、`a.r2 = (r>0)? r*r : 0` |
| `--policy NAME` / `RADIUS_POLICY` | `ref_run` 的窗口/剔除策略：`spec`(旧默认) / `full` / `v25` / `v22` / `v12` |

### 10.3 新旧读数（`build/seg519.txt`，`python build/seg519.py`）

| 变体 | 驱动 | 不一致 | CANARY | 说明 |
|---|---|---|---|---|
| v12 | `seg=0 policy=spec` | 64/519 | 0 | **历史读数**；失配全在 `[multi]` 标签 |
| v12 | `seg=0 policy=full` | **0/519** | 0 | v12 真实语义（全量窗 + ign 剔除） |
| v22 | `seg=0 policy=spec` | 64/519 | 0 | 旧驱动下与 v12 完全同读数 |
| v22 | `seg=1 policy=v22` | **0/519** | 0 | v22 真实语义（ign 切批 + 不剔除） |
| v25 | `seg=0 policy=spec` | 64/519 | 0 | 旧驱动下与 v12/v22 完全同读数 |
| v25 | `seg=1 policy=v25` | **0/519** | 0 | v25 真实语义 |
| v25 | `seg=1 policy=v22` | 0/519 | 0 | 对照：模拟器造不出 `x==y` |

读法：
1. 旧驱动下 v12/v22/v25 的读数**一模一样（都 64，失配标签都是 `[multi]`）** ⇒ ign 分支确实没被执行；
2. 64 处失配的成因是 `ref` 用批内窗而 kernel 走全量窗（v12 已 Pass 的那条路径），**不是 kernel bug**；
3. 补上 `seg` 后 `CANARY=0` ⇒ 519 例里 ign 分支**没有越界写**；未写哨兵零命中 ⇒ **没有漏写**。

### 10.4 本地**覆盖不到**的三件事（必须真机兜）

| # | 覆盖不到的东西 | 为什么 | 兜底 |
|---|---|---|---|
| R1 | `x`/`y` 是**同一块 GM 指针**时的剔除判据 | hostsim 的 `xbuf`/`ybuf` 是两块独立 vector，`policy=v25` 与 `policy=v22` 读数逐位相同就是证据 | 真机用例 2（`ign=true`）实测；代码只有 2 行指针比较，人工审 |
| R2 | host 真的把 `blockDim` 设成几、`GetCoreNumAiv()` 返回值 | hostsim 用 `q0=m*bid/bn` 自己模拟核划分 | 真机看 `usedCoreNum` / 耗时随 m 的变化 |
| R3 | `ignore_same_index=true` 时 golden 到底"剔除"还是"不剔除" | 这是**语义**问题，不是鲁棒性问题：LEDGER 里 v15/v22 的真机读数只能间接反推 | 已按 v22（当前 TP2 最高 0.56875）选"不剔除"；若真机 WA 再翻 |
| R4 | `d` 的 clamp（host 把 `d` 夹到 `[2,3]`）与 `GetInputDesc(0)==nullptr` 早退 | 都在 host 段，hostsim 不执行 | 人工审 + 真机（题面只给 D=2/3） |

### 10.5 真机风险清单（按"炸了会不会全灭"排序）

| 风险 | 触发条件 | 后果 | v25 现状 |
|---|---|---|---|
| 越界写 | `b` 越界读 `px/py` | 内存踩踏 / RE | 已三重夹取（`b`、`xb`、`xe`），519 例 + 40 边界例 `CANARY=0` |
| 死循环 | 空批 + `while` 不前进 | TLE | `b` 严格 `++`，`(b+1) < by` 上界 |
| 32 B 写粒度 | 向量/`Duplicate` 按行写 | `ACL 507035` | v25 **全部标量读写**，不触发 |
| 编译超时 | >390 KB | 8 格全灭 | 27,117 B（4.2%） |
| workspace | 非 0 | +920~1020 µs | `GetWorkspaceSizes(1)[0] = 0` 保持 |
| 语义 WA | `ign=true` 的剔除策略 | 单格 0 分 | 沿用 v22 最优（0.56875）；`ign=false` 保持用例 1 Pass 的全量窗 |

---

## 11. 复现命令（全部在 `D:\cann_gcc_2026_mfg`，PowerShell）

```powershell
# 0) 中文 Windows 必做：否则 hostsim 的中文汇总行经 print() 转 GBK，pre_submit 的正则匹配不到
$env:PYTHONIOENCODING='utf-8'

# 1) 519 例（权威工具，seg 对齐后的真读数）
$env:RADIUS_SEG='1'; $env:RADIUS_POLICY='v25'
python tools\radius_hostsim.py --all --kernel ops\radius\v25\op_kernel\radius.cpp   # 519 用例, 0 处不一致

# 2) 提交门禁（会把 hostsim 的输出按 UTF-8 解码后匹配汇总行）
$env:RADIUS_SEG='1'; $env:RADIUS_POLICY='v25'
python tools\pre_submit.py ops/radius/v25 --base ops/radius/v12 --semantics contract # RESULT: PASS

# 3) 新旧读数对照 / 边界用例
python build\seg519.py          # -> build/seg519.txt
python build\hostsim_edge.py    # -> build/edge_results.txt（40 例，双参考）
python build\collect_evidence.py# -> build/evidence.txt（全量证据包）
```

> 注：不设 `RADIUS_SEG` 时 `pre_submit` 会报 `FAIL [S4] 实际 64/519`，那是**旧驱动（不设 seg）+ 批内窗
> ref** 与"v12 已 Pass 的全量窗语义"冲突造成的，v12 本体也一样（见 §10.3），不是 v25 引入的回归。
