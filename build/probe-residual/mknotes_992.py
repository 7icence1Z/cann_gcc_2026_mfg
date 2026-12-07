# -*- coding: utf-8 -*-
# 写 v992 的 NOTES.md，并给 build/probe-residual/REPORT.md 追加 §13 / §14
import io, os, hashlib

REPO = os.path.abspath('./')

N992 = u"""# v992-probe-cellpingpong —— 建候选相位「装载乒乓」重写（DD=2 非 fp16）

- **血统**：整目录复制 `ops/radius/v940-c2vec`（`op_kernel/radius.cpp`
  md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B）。
  本包 `op_kernel/radius.cpp` = **136 876 B（+2 813 B）**，md5 `E59FAB957335F123A3F9707B18112D53`。
- **sid**：未发。
- **为什么不是已封方向**：§0.5 封的是「写端 / 造表 / 屏障 / blockDim / NB 一刀切」；
  本条改的是**装载与算术的重叠**，v940 里 `RadiusCellLoad` 的
  `SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0)`（L1474）是**紧贴、零重叠**的。
  `build/probe-residual/REPORT.md` §13 已把这一段的边际价格单独量出来（v990/v991 两发放大器）。

## 唯一性能变量（一条）：装载乒乓

`RadiusCellGroup` 的 slab 循环里，`RadiusCellLoad` 不再是「DMA → 立即等 → Gather」，而是：

1. **进入循环前**先为 slab 0 发射 DMA（`RadiusCellIssue`，只 `DataCopy` + `SetFlag`，**不等待**），事件号 0；
2. 第 i 轮：`WaitFlag<MTE2_V>(i&1)` 等到 slab i 的数据 ⇒ **立刻发射 slab i+1 的 DMA**（另一格，事件号 `1-(i&1)`）
   ⇒ 再 `Gather` 两次解交错 ⇒ 之后是**原封不动**的桶 / `CompareScalar` / `GatherMask` / `flush`。
3. 于是 slab i+1 的 GM→UB 传输**整个躲在 slab i 的 17 条块操作后面**（≈12 µs 的计算量对 ≈1.4 µs 的传输）。

槽位与事件号严格交替（`buf = (st/slab)&1`），每次 `SetFlag` 恰有一次 `WaitFlag` 配对；
循环出口（最后一轮不再发射）`pend == -1`；`RadiusCellExact` 返回 false 走 `break` 之前**显式排空**在飞的装载
（否则陈旧 flag 会污染下一个 cell 的 `MTE2_V(0)` 配对）。

## 配套两项（不可拆，逐条说明）

**(a) 删 `u.term`，桶内 d≥1 的临时改指 `u.work`。**
`term` 只是 `(x-clamp)^2` 的中间结果：原式 `Sub(work,plane,v); Mul(term,work,work); Add(dist,dist,term)`
改成 `Sub(work,plane,v); Mul(work,work,work); Add(dist,dist,work)`（`Sub` 变成 `dst==src1` 的原地运算，
AICore 逐 lane 读后写，合法；本仓已有 `Mins(v,v,…)`/`Mul(v,v,v,…)` 同型先例）。
**op 数与舍入序完全不变、结果逐位相同**，但省掉一个 16 KiB 缓冲。
不拆的理由：`term` 占的 `[120K,136K)` 正是第二格 raw 槽的位置。

**(b) `dist` 基址可重定位到 `[72K,88K)`（`packed(2)` 死窗），只在 `DD==2 && !FP16` 时生效。**
`packed(d)` 只在 `for d<DD` 里被用（另有固定的 `packed(3)` 做见缝插针下标）⇒ **DD≤2 时 `packed(2)` 是死区**。
`dist` 躲进死区后，`[104K,136K)` 变成两格各 16 KiB 的 raw 槽（`raw`@104K、`raw2`@120K），
**UB 末端一字节不增**（`static_assert(170*1024+6144+512*4 <= 192512)` 原样通过）。
不拆的理由：没有这两格就没有乒乓。

## 作用域（为什么只有 c4 该动）

| 实参 | pp 是否生效 | 说明 |
|---|---|---|
| `DD=2, FP16=false` | **是** | c4 / c6 的 cells 臂 |
| `DD=2, FP16=true` | 否 | `halves`@128K 与第二格 `[120K,136K)` 重叠 ⇒ 保持原同步装载 |
| `DD=3` | 否 | 一格 DD=3 块要 24 KiB ⇒ 两格 48 KiB 放不下 ⇒ 保持原同步装载 |

⇒ c1/c2/c7/c8（grid / seg / 逐查询臂）与本包**逐字节无关**的代码路径；
c3/c5 的 cells 臂只受 (a) 的等价改写影响（同 op 数）。

## 预登记判据（先写死，再看读数）

- 基准：c4 = **584.988 µs**（v940-c2vec 判题读数，同一 `tbest` 快照）。
- **c4 ≤ 520 µs（−11% 以上）** ⇒ 乒乓全额兑现，装载延迟是真钱 ⇒ 继续沿「深流水 / 更大 slab」加码。
- **520 < c4 ≤ 565 µs（−3.4% ~ −11%）** ⇒ 部分兑现 ⇒ 按 §13 的斜率表反推真实 DMA 暴露价，再决定是否加深。
- **c4 ≥ 578 µs（−1.2% 以内）** ⇒ 装载延迟不可遮或已被别的项吃掉 ⇒ **本机制关闭**，
  c4 的钱只剩「减少块操作条数（= 加大 slab 宽度）」，而那要 UB 容量（当前 192 KiB 已满）。
- 其余七格预期：走不到本包新代码的格**逐位同 v940**；源码 +2 813 B 的体积税按历史同量级估
  µs 四格 +1% ~ +4%（净代码约 +1.6 KB，注释占约 1.2 KB）。
- **发射顺序**：先发 `v990-probe-cellload2x`。若 `Δµs ≥ 60 µs`（即装载边际价 ≥ 1.0 µs/块操作）才发本包；
  若 `Δµs ≤ 21 µs`（装载价 ≈ 向量 roofline）则本包**不发**。

## 门禁读数（本机，只证语义）

`_suite_vec` **29/29 PASS**、`_suite_cells` **8/8 PASS**、`_suite_seg` **13/13 PASS**、
`_golden_cmp`（对 v940）**8/8 逐字节相同**、`_prefire_check` **PASS 可发（0 err / 0 warn，差分 68 行）**、
`lint_aicore_cast` **0 处可疑**。生成脚本 `build/probe-residual/mk992.py`（索引无关的字符串手术，全程 assert）。
⚠️ 本地 shim 不实现 UB 地址别名语义 ⇒ **别名校验本机做不了**，只能靠上面这份手推的地址账（(a)(b) 两节）。
"""

REPORT_ADD = u"""
---

## 13. 355.8 µs 的 H1/H2 判别（本线唯一待决问题）

### 13.1 问题重述与口径

c4 的 `build+entry` = **355.797 µs（[REAL]，v833-probe-notexact 的 sid `6b05c27d…` 对 v810 659.090）**，
占 v940 c4（584.988 µs）的 60.8%，是**本项目单笔最大**的一块。两种解释互斥：

- **H1（真延迟）**：这一段主要是 GM→UB 装载在**同步等待**（`radius.cpp` L1474 的
  `SetFlag<MTE2_V>(0); WaitFlag<MTE2_V>(0)` 紧贴 `DataCopy`，零重叠）⇒ 预付/双缓冲能吃。
- **H2（计价模型）**：源级 op 在本机展开成 3~4 条物理指令（`al` 阻塞），1281/3.5 ≈ 366 = roofline
  ⇒ 这一段已在机器地板上，没有可挖的，只能换族。

**判别不靠读代码，靠两条放大器斜率的和能否对上 355.8。**

### 13.2 op 台账（c4 形状：m=6000、n=20000、D=2、fp32）

`build/_suite_cells.py` 的 `('cells-c4like-k64', 20000, 6000, 2, 64, …)` ⇒ 每核
`ceil(6000/2048)=3` 轮查询坐标、`ceil(20000/2048)=10` 轮点块 × 2 个 cell 宽度 ⇒ **20 轮 Group**：

| 桶 | 每轮 | 轮数 | 合计 |
|---|---|---|---|
| 装载（1 `DataCopy` + 2 `Gather`） | 3 | Group 20 / Rows 6 | **78** |
| 盒距离桶（`Maxs/Mins/Sub/Mul[+Add]` ×2 维 + `Adds` + `CompareScalar`） | 11 | Group 20 | **220** |
| `GatherMask`（3 次/轮） | 3 | Group 20 | **66** |
| Rows 的 `CompareScalar` | ≤4 | Rows 6 | **24** |
| **合计** | | | **388** |

⇒ 平均单价 = 640 440 cycle / 388 = **1 650 cycle/op**（1.8 GHz，即 1 µs = 1 800 cycle）。

### 13.3 两发放大器（都已建好、五门全绿，未发）

| 包 | 唯一变量 | 增量 op | 直接读出的斜率 |
|---|---|---|---|
| `v990-probe-cellload2x` | Group 的 `RadiusCellLoad` 幂等再跑一遍（L1637） | **+60**（+20 `DataCopy`、+40 `Gather`） | `P_L = Δµs × 1800 / 60` |
| `v991-probe-cellbar2x` | 盒距离桶 + `Adds` + `CompareScalar` 幂等再跑一遍 | **+220** | `P_C = Δµs × 1800 / 220` |

幂等性都靠静态证明：`RadiusCellLoad` 末尾有 `PipeBarrier<PIPE_ALL>`（L1477）⇒ 第二遍 `DataCopy` 不会与第一遍的
`Gather` 抢；桶只写 `dist/term/work/mask`，其输入（`plane(d)`、`serial`、`lo/hi`、`st`、`a.r2`）一个都不写；
3 次 `GatherMask` 被**故意排除**在放大器之外（它们往 `u.packed(d)` 追加，不幂等）。

### 13.4 对账代数与残差（自检）

若线性分解成立，则

```
355.797 µs  =  78·P_L + 310·P_C            (P 的单位：µs/op，310 = 220 + 66 + 24)
⇒ 预期:  78·(Δ_990/60) + 310·(Δ_991/220)  ≟  355.797
⇒ 残差 R = 355.797 − 78·Δ_990/60 − 310·Δ_991/220     （单位 µs，必须报出来）
```

`|R| ≤ 15 µs（4%）` ⇒ 线性两桶模型成立，H1/H2 的判决可直接按斜率读；
`R > 40 µs` ⇒ **存在第三个桶**（最可能是「每轮固定的 flag/barrier 对」或 `RadiusCellLoad` 里
`Gather` 与 `DataCopy` 的流水互锁），那就得把 R 记成「未定项」而不是硬塞进 H1 或 H2。

### 13.5 三种结局的预登记判据（c4 基准 584.988 µs）

| v990 读数 Δ_990 | `P_L` | 结论 | 下一步 |
|---|---|---|---|
| **≥ 60 µs**（c4 ≥ 645） | ≥ 1 800 cycle/op | **H1 成立**：装载桶不只是算术价，有 ≥ 1.4 µs/块的暴露延迟 | 发 `v992`（乒乓），预期 c4 −27 ~ −68 µs |
| 22 ~ 60 µs（c4 607~645） | 660 ~ 1 800 | 混合：装载有一半是延迟 | 先看 `P_C`：若 `P_C` 也远高于 roofline，则先发 `v992` 再谈 |
| **≤ 21 µs**（c4 ≤ 606） | ≤ 630 ≈ 向量 roofline | **H2 成立**：装载已在算术地板上，355.8 全是 op 条数 × 单价 | **不建包**；c4 的钱只在「减少块操作条数」= 加大 slab 宽度，而 UB 192 KiB 已满 |

`v991` 是同一张表的另一半：`P_C ≤ 400` ⇒ 算术在地板上（那么 355.8 里必然是大头在装载 ⇒ H1 方向，且
`P_L` 会被反解到 3.7 µs/块这种荒谬值 ⇒ 说明是"第三桶"）；`P_C ≈ 1 280` ⇒ 算术价就是 1 650 这个量级
（与 `v839-clampbox` 的边际 371 cycle 自相矛盾 ⇒ 那一发的 371 是**桶外**的价，见 §7）⇒ **H2 方向**。

### 13.6 若 H1：`v992-probe-cellpingpong` 已建好，可直接发

`ops/radius/v992-probe-cellpingpong`（整目录复制 v940，内核 136 876 B / +2 813 B，md5 `E59FAB95…`）：

1. **唯一性能变量 = 装载乒乓**：进入 `RadiusCellGroup` 循环前先发射 slab 0 的 DMA（只 `DataCopy`+`SetFlag`），
   第 i 轮 `WaitFlag(MTE2_V, i&1)` 之后**立刻**发射 slab i+1，再去 `Gather` ⇒ 传输整轮躲在 17 条块操作后面。
2. 配套 (a)：删 `u.term`（桶内 d≥1 的临时改指 `u.work`，`Sub` 原地，**op 数与舍入序不变、逐位同值**）；
   配套 (b)：`dist` 在 `DD==2 && !FP16` 时挪进 `packed(2)` 死窗 `[72K,88K)`。
   ⇒ `[104K,136K)` 变成两格 16 KiB 的 raw 槽，**UB 末端一字节不增**，`static_assert` 原样通过。
   不拆的理由：没有 (a)(b) 就没有第二格，乒乓无处落脚。
3. 作用域仅 `DD==2 && !FP16`（c4/c6 的 cells 臂）：fp16 的 `halves`@128K 与第二格重叠、DD=3 一格要 24 KiB。
   c1/c2/c7/c8 与 c3/c5 走不到新代码。
4. 门禁：`_suite_vec` 29/29、`_suite_cells` **8/8**（含 `cells-c4like-k64`，即乒乓路径本身）、
   `_suite_seg` 13/13、`_golden_cmp` 对 v940 **8/8 逐字节相同**、`_prefire_check` 0 err/0 warn、`lint_aicore_cast` 0。
5. 预登记：c4 ≤ 520 ⇒ 全额兑现；520~565 ⇒ 部分；≥ 578 ⇒ 机制关闭。
   ⚠️ 本地 shim 不实现 UB 地址别名 ⇒ 地址账是手推的（见包内 `NOTES.md` 的 (a)(b) 两节）。

### 13.7 若 H2：这一发就是判死的那一发

`v991` 若读出 `P_C ≈ 1 280 ~ 1 650 cycle`（即桶的边际价 ≈ 平均价），则「355.8 由 388 条块操作 × 单价构成」
被正面证实，**H2 成立，c4 的建候选相位已在机器地板上**。此时唯一还开着的门是「同一条流水跑更少的 op 条数」，
即把 slab 从 2 048 加宽到 4 096（每轮 op 数减半）——而 cells 臂的 UB 已用到 192 KiB 满（§6 的布局账），
**加宽必须先砍缓冲**：`packed` 的 `capacity=4 096` 是唯一的肥肉（`packet=2 048` 决定它的用处）。
这一条**不在本线授权范围内**，只作为下一线的入口写在这里。

### 13.8 这一节最没把握的事

1. **c4 的 `m` 没测过**。§13.2 用的 m=6000 来自 `build/_suite_cells.py` 的 fixture，是**判题形似的假设**，
   不是判题实测（旧文里我用过 R=512 的猜值，已作废）。op 条数按 m 线性，斜率按 op 归一 ⇒ **斜率本身可迁移，
   但 355.8/388 这条平均价会随 m 变**。
2. **`P_L` 里混了 `PipeBarrier<PIPE_ALL>` 与两次 `Gather`**（放大器是整段复制）。所以 `P_L` 不是纯 DMA 价；
   H1 的判据取 ≥1 800 cycle/op，是因为 roofline 两条 `Gather` 加起来只有 640 cycle，余量够大。
3. **1.8 GHz 是沿用本项目一贯的时间轴换算**（355.797 µs × 1 800 = 640 435 cycle）。若真机主频不是 1.8 GHz，
   所有 cycle 数同比缩放，但**判决（H1/H2）与残差 R 的符号不受影响**。
4. 放大器会让 `al` 阻塞的长度翻倍，理论上可能触发编译器的另一档调度；两发都 8/8 Pass 只证语义。

## 14. 交付清单（本线）

| 包 | 用途 | 五门 | sid |
|---|---|---|---|
| `ops/radius/v990-probe-cellload2x` | 量装载桶边际价 `P_L` | 全绿（cells 8/8 含 c4like） | 未发 |
| `ops/radius/v991-probe-cellbar2x` | 量盒距离桶边际价 `P_C` | 全绿 | 未发 |
| `ops/radius/v992-probe-cellpingpong` | H1 成立时的兑现包（装载乒乓） | 全绿 + golden 8/8 | 未发 |
| `build/probe-residual/mk990_991.py` / `mk992.py` / `mknotes_990_991.py` / `mknotes_992.py` | 三个包的生成脚本（全程 assert） | — | — |
"""

p = os.path.join(REPO, 'ops', 'radius', 'v992-probe-cellpingpong', 'NOTES.md')
assert '\r' not in N992
bad = [c for c in N992 if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad
io.open(p, 'w', encoding='utf-8', newline='\n').write(N992)
print('v992 NOTES', len(N992.encode()), 'bytes')

rp = os.path.join(REPO, 'build', 'probe-residual', 'REPORT.md')
old = io.open(rp, 'r', encoding='utf-8', newline='').read()
assert '\r' not in old
assert '## 13.' not in old
new = old.rstrip('\n') + '\n' + REPORT_ADD
assert '\r' not in new
bad = [c for c in new if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad
io.open(rp, 'w', encoding='utf-8', newline='\n').write(new)
print('REPORT', len(old.encode()), '->', len(new.encode()))
print('md5 v992 kernel', hashlib.md5(open(os.path.join(REPO,'ops','radius','v992-probe-cellpingpong','op_kernel','radius.cpp'),'rb').read()).hexdigest().upper())
