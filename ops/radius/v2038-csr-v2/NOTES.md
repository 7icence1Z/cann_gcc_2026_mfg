# v2038-csr-v2 —— 修活「格首排池」分支 + 阶段 6 按批写回 + 删 1 道 SyncAll

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2032b-csr-sortpool-fix` |
| 血统 kernel md5 | `e4fa67793daa9cbbdfaf63b551c8cbb3`（358,790 B） |
| 本包 kernel md5 | `a51d08be384a3b3ed0720f69d9494ee3`（361,437 B，**+2,647 B**） |
| 4 文件合计 | **385,000 B**（红线 394,240 / 硬线 399,360，余量 9,240 B） |
| CRLF | **0**（4 文件逐个核过） |
| `workspace` | **0**（未动 `GetWorkspaceSizes`） |
| 唯一变量 | 复合（4 处，逐条见 §1；每处都单独可编译、单独可判据） |
| 判题 sid | **未发** |

生成器 `build/v2038_csr_v2/gen.py`：对血统 kernel 做 9 处**精确锚点**替换 + 1 条探针 `rep`，
每条都 `assert count == 1`、遇 CRLF 直接 die ⇒ 逐位可复现（重跑必得同一 md5）。
台架 `build/v2038_csr_v2/test_csr40.py`（40 真核 + 排序模型 + 探针，血统自 v2034 的 `test_csr40.py`）。

---

## 0. 结论先行：血统的「排池」分支在真机上**从未执行过**

`RadiusSortCalib`（血统 L4400-4410）先调 `RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>())`
把 256 个 `j` 排好写进 `u.spA`，随后**只插了 `PipeBarrier<PIPE_V>()`**，下一行就用
`const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();` + **标量 `GetValue`** 去读它。
`PipeBarrier<PIPE_V>` 只排**向量队列内部**的先后，管不到「V 写 → S 读」这条跨队列依赖
⇒ 真机上标量读可能先于向量写落地 ⇒ `spCal` 恒 `false`。

`spCal` 是**全局一次**的标定结果（`if (!spTab) { spTab = true; ...; spCal = RadiusSortCalib(...); }`
→ `spOK = spCal;`），所以一次误判把**整个 40 核、整张图**的排池路径全部关掉：每个格退回
「逐命中插入排序」老路。这与两条已知读数**互相印证**：

* `v2032` 比 `v2030` **慢 12.3 µs** —— 为一条从不执行的路径付了 spOK 的逐格开销（256 lane 投毒、
  36 次 `DataCopyPad`、Sort/MrgSort 发射）；
* `v2034`（`RadiusSort256→512` + 阶段 5 `TB=8`）**零收益** —— 它优化的正是这条死分支。

本包的 P0 就是补这一对 flag（**这是全包唯一"改机制"的改动**，其余三处是省屏障/省同步/省等待）。

本地 40 核台架**看不见**这个 bug：`shim2dt.h` 的向量算子全是同步实现，V→S 冒险在本机不存在。
所以本地「全部 PASS」只对 P0 证明"不是语义错"，**证明不了"真机变得更快"** —— 见 §6 预登记判据。

---

## 1. 逐相改动（行号 = 本包 `op_kernel/radius.cpp`；括号里是血统对应位置）

### P0（机制）L4402-4403：`RadiusSortCalib` 补 V→S 栅栏 —— 修活排池路径
```cpp
    RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);   // [v2038]
    const LocalTensor<int32_t> pi = ...
```
血统此处只有 `PipeBarrier<PIPE_V>()`。**改动最小、杠杆最大**：整包的价值基本都在这一处。

### P0b L4869-4872：spOK 分支同型冒险（同一类 bug 的第二处）
```cpp
    Cast(u.row32, u.hits.ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8);
    SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);   // [v2038]
    ... 标量把 [cnt, nc8) 补 -1 ...
```
`Cast`（V 写 `row32`）之后紧接**标量** `SetValue` 写同一批 lane 的尾部 ⇒ 同一条 V→S 冒险。
血统这里是 `PipeBarrier<PIPE_V>()`，属同一类漏项（P0 的"同族扫描"结果）。

### P1 L4996-5030：阶段 6 改为**按批写回**（结构）
血统：每条查询一次 `Duplicate(-1)` + `PipeBarrier<PIPE_ALL>` + `Duplicate(qi)` + `PipeBarrier` +
`Cast` + `V_MTE3` + `DataCopyPad` + `MTE3_V` ⇒ **每行一次"发写 + 当场等落地"**的串行往返。
本包：`rowB = 2048/kk8`（k=64→32 行/批，k=32→64，k=2048→1）——一次 `Duplicate` 铺整批 `-1`、
逐行 `Duplicate(qi)` + ≤7 槽标量补 `-1`、**整批一次** `Cast` + **一次** `DataCopyPad`（blockCount=1，
len = `nb·kk8·8` B）+ 一次 `MTE3_V`。行在 `o0` 与 UB 里都按 `qi` 连续 ⇒ 合法。
**关键修正**：逐行 `Duplicate(qi)` 与随后的标量补 `-1` 是 V→S（同批 lane），本包用
`SetFlag/WaitFlag<HardEvent::V_S>`，**不用** `PipeBarrier<PIPE_V>`（P0 同一类错误的第三次现身）。

### P2/P4/HELP：cid 向量化 —— **已判死，不应用**（负结果，见 §3）

### P3 L4694 起：删掉 `syncAll(); // #2b`（`SyncAll` 7 → 6）
可证冗余：阶段 3 之后到阶段 4 之前**没有任何 GM 写**，阶段 3 的全部输入（40 行直方图）都定于
`sync#2` ⇒ 40 核算出的 `cOff/cMy/cTot/qOff/qMy/qTot` 逐位相同；其间也没有任何 `return false`
（阶段 4/5/6 只 `continue`）。删掉后 `SyncAll` 只剩 6 道，全部在最外层作用域，条件分支里一处不缺。

### 探针 L4789-4791 / L5001-5003（`#ifdef RADIUS_PROBE`，真机编译**零字节**）
```cpp
#ifdef RADIUS_PROBE
    RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);   // 排池格/非排池格 + used
#endif
```
对应台架 `RadiusProbeHook(id, v)` 契约（id=1 非排池 / id=2 排池 / id=3 每批行数）。
这是 §2 那张表的唯一来源，也是"每分支执行计数"纪律的落地。

---

## 2. 探针实测（**本地 40 核台架**，不是真机）

`sortpool-d2-c4scale`（n=20000、m=2048、D=2、k=64、r=0.06，本地最接近 c4 的复现集）：

| 量 | 值 |
|---|---|
| 格-移位总数 | 897 |
| 进排池路（spOK） | **135（15.1%）** |
| 未进（nosok） | 762 |
| spOK 格的 `used` 分布 | 64:1 / 128:24 / 192:110 |
| nosOK 格的 `used` 分布 | 64:12 / 128:137 / 192:611 / 256:2 |
| Sort32 / MrgSort | 173 / 519（**= 3×**，不变式通过） |

**判读**：`used<=256` 几乎**不是**约束（762 个未命中格里 760 个 `used < 256`）——真正的约束是
`qn >= 4`（本格查询数）。本地这个复现集 m=2048、C=1024 ⇒ 每格约 2 条查询 ⇒ 大面积不够格。
血统注释写「判题 c4 的池 ≈216 lane（qpc ≈25）⇒ 命中本门」，即作者认为真机 c4 每格 ≈25 条查询，
`qn>=4` 不是障碍 ⇒ **真机 c4 的覆盖率主要取决于 `spCal` 是否为真**，那正是 P0 修的东西。
（若真机 c4 的 `qpc < 4`，则 §7 第 1 条就是下一炮。）

`overfull-cell-hot-*`（`used` 上千的稠密格）如实回退 `nosok`，`viol=0`、`unw=0` ⇒ 回退路无副作用。

---

## 3. 被**判死**的设计：cid 向量化（负结果，留作证据不许再走）

设计意图：把阶段 2/4 的「逐点 3 次 `GetValue` + 3 次减/乘/截断/夹取」换成
`Gather`(x/y/z 平面) + `Adds(-mn)` + `Muls(1/c)` + `Maxs/Mins` + `Combine`。
按 4.7 KB 的代码量估算，阶段 2 每点省 ≈16 cycle（`UB` 标量读 7.4 cycle 口径）。

**结构性错误**（不是调参问题）：`RadiusCsrCid` 的语义是**逐维截断再组合**
```
cid = trunc((x-mn0)·iv0) + trunc((y-mn1)·iv1)·gx  [+ trunc((z-mn2)·iv2)·gx·gy]
```
而向量臂只有 `Maxs/Mins` 的**浮点夹取**，**没有 float→int32 的向量截断通道**
（`Cast(int32←float)` 是本仓 v371 已判死的通道，红线内不许再试）。我把"只在**和**上截断一次"
当成了等价 —— 错在分数部分会一起进乘法/加法：

`build/v2038_csr_v2/ut_cidvec.cpp`（独立单测，`shim2dt.h` 同一套算子语义，逐点对拍）：

| DD | 对拍点数 | 错点 | 例（`mn=0, iv=3.2, gx=32`） |
|---|---|---|---|
| 2 | 54,385 | **36,858** | `x=3.913914 y=1.013013` ⇒ ref **108** = 12+3·32 / got **116** = 12.52+3.24·32 |
| 3 | 51,289 | **46,270** | 同型（z 平面同样带分数） |

⇒ 40 核台架 19/23（或只开阶段 2 时 21/23）`A==B: False`，与单测完全一致。
这也顺带证明：**台架的分支定位是可信的**（只回退 P2 即 23/23 PASS）。

保留常量文本（`HELP`/`P2P_NEW`/…）但 `# [FALSIFIED v2038]` 注释掉，`gen.py` 顶部写清原因；
`ut_cidvec.cpp` 留在 `build/` 作证据。**唯一可救的降级形态**是"向量只算乘减、截断仍逐分量标量"，
那是每点省 ≈16 cycle（≈ 阶段 2 的 1/3），**不值得**再占代码预算 —— 记录为不做。

---

## 4. UB 峰值台账

**峰值不变：184,832 / 192,512 B（余 7,680 B）。** 本包不新增任何张量、不改 `RadiusCsrUB` 布局
（`ccap=1280 / pcap=4096 / qblk=128 / pblk=512 / row32=2048` 全部原样）：
P0/P0b 只加同步原语；P1 的批缓冲复用既有 `row32`（2048 int32）与 `hits` 的 int64 视图（2048 槽），
`nb·kk8 ≤ 2048` 由 `rowB = 2048/kk8` 硬保证；探针在真机编译为零字节。
⇒ 无新增 UB 风险，也不改变 `c6` 那种"每核工作集贴顶"的格子。

---

## 5. 门禁与 A/B（本地，全部实跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 预检 | `python -X utf8 -B build/_prefire_check.py ops/radius/v2038-csr-v2 --parent=ops/radius/v2032b-csr-sortpool-fix` | 见 `NOTES` 末节（附实际输出） |
| 主机语法 | `python -X utf8 -B build/hostwin/host_syntax_check.py ops/radius/v2038-csr-v2` | `[A 默认态] PASS` / `HOST SYNTAX PASS` |
| 40 核 A/B | `python -X utf8 -B build/v2038_csr_v2/test_csr40.py` | **23/23 PASS**（逐字节相同 + 全覆盖 + 每核 `ok` 一致 + 排序不变式 + 排池分支真的被走到） |

23 个用例覆盖 D=2/3 × fp32/fp16 × `ignore_same_index` 0/1 × 稀疏/稠密/边界/退化
（`r=0` 全 `(-1,-1)`、`r=8` 退化、`nhx0`、`overfull-cell-hot`、`fullk32`、`k128`、`c4scale-r08/r10`、
`c5scale` 等）；`nqsum == m`、`ok=40/40`、`unw=0/0`、`viol=0` 全部逐例打印。

---

## 6. 预登记判据（发炮前写死；真机读数由用户/Lead 填）

> 本机无 NPU / 无 CANN ⇒ 以下**全部 `[UNVERIFIED]`**，只写「预期值 + 依据 + 反证条件」。
> 逐格比 µs，不比分数（`tbest` 是跑步机）。

| 格 | 预期 | 依据 | 反证条件 |
|---|---|---|---|
| **c4**（D=2，走排池） | 454.772 → **250~330 µs**（−27%~−45%） | 排池路径由"每命中一次插入排序"（≈34 cycle/命中，每查询 ≈37 命中）换成"每格排一次 256 lane（8×Sort32+3×MrgSort）+ 每查询只取前缀" | 实测 **≥ 440 µs** 且探针显示 spOK 占比 > 0 ⇒ "插入排序是 c4 主瓶颈"这个假设错，回到阶段 5 内层继续拆 |
| **c4 下限** | 若收益 < 5% ⇒ 一定是 `spCal` 仍 false | P0 是唯一机制改动；其余三处各只值 ≤0.3 µs | 需真机读 `spCal`（本轮未加该探针，代价 1 行 + 探针编译门） |
| **c5**（D=3） | 202.211 → **195~202 µs**（−0~3%） | c5 是 DD=3，`spOK` 门第一项 `(DD==2)` 直接否 ⇒ P0 对它**零作用**；只有 P1（每核 nq≈? 行）+ P3（1 道 SyncAll）能省一点点 | c5 若动 **>5%** ⇒ 说明改动越界（P1 触到了 dd=3 的路径），必须回滚 P1 |
| 其它格（c1/c2/c3/c6） | **不动** | `RadiusGlobalCSR` 只在 `a.seg==false ∧ a.bn==40 ∧ m∈[1024,131072] ∧ n∈[4096,16777216]` 才进 | 任一小格动 >2% ⇒ 说明进臂条件被改到了（本包未动 `RadiusRunRange` 与该门） |
| 正确性 | 8/8 Pass、读数字节不变 | 40 核 A/B 23/23；P0/P0b 只补栅栏、P1 只改"怎么把同样的行写出去"、P3 删的是可证冗余栅栏 | 任一格 WA/RE ⇒ 优先怀疑 P1（一次 `DataCopyPad` 带 32 行的 16 KB 写；若真机对 `blockLen` 有 8 KB 上限则会被截断 —— 若出现"后几行全 -1"，改成 `nb ≤ 8` 即验） |

---

## 7. 下一步（按证据强度排序，都已带数据/判据）

1. **`qn >= 4` 门是否需要降**：本地最接近 c4 的复现集里覆盖率只有 15.1%，且未命中格 760/762 的
   `used < 256` ⇒ **`qn` 才是约束**。若真机 c4 的每格查询数 < 4，把门降到 `qn >= 1` 就是
   **5.6× 覆盖面**（本地实测 135 → 预计 ≈760 格），一行常量、语义不变（不合格只回退老路）。
   ⚠️ 血统注释声称 c4 `qpc ≈25`，与"c4 每核 640 条查询"的量级自洽 ⇒ **降门这一炮只在
   「真机 c4 覆盖率为 0~15%」时才值得发**；发之前先读探针的 `spok/nosok`。
2. **o1 行（阶段 5 写回）不能批**：`qi` 在格内是乱序的，`DataCopyPad` 32 B 粒度会把邻行打花；
   只有 `MTE3_V` 等待可以后移一拍（设计已成型，故意没做：这是本轮唯一还需要"交错发射"技巧的地方，
   风险/收益比不如 P0）。
3. **阶段 1 bbox 向量化**：需要 `ReduceMax` 高维形式的 dst 布局（本仓无调用先例 ⇒ `[UNVERIFIED]`），
   设计是"整块铺 -INF → 候选两种 stride 取 max → 与 16 个标量抽样对拍，不符则回退标量"。
   阶段 1 每核只 ≈500 点 ⇒ 天花板 ≈1.3% of c4，**优先级最低**，本轮不做。
4. `RadiusSort512`（把 `used<=256` 抬到 512）：现在排池路径活了，它才第一次有意义；但 c4 的
   `used ≈216`（对齐后 ≤262）⇒ 只有约 2% 的格会因 256 上限被挡 ⇒ **预期收益 <1%，且要吃 v2034
   已写好的代码**，等第 1 条读数出来再定。

---

## 附：本地门禁实际输出

```
$ python -X utf8 -B build/_prefire_check.py ops/radius/v2038-csr-v2 --parent=ops/radius/v2032b-csr-sortpool-fix
差分：新增/改动 46 行（父包 v2032b-csr-sortpool-fix）
[WARN] v2038-csr-v2  (0 err / 8 warn)
        W B2 L4402: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L4403: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L4871: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L4872: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L5012: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L5012: 新增 flag V_S(0) —— 父包里没有，确认编号不冲突
        W B2 L5020: 新增 flag V_MTE3(0) —— 父包里没有，确认编号不冲突
        W B2 L5024: 新增 flag MTE3_V(0) —— 父包里没有，确认编号不冲突
RESULT: PASS（可发）

$ python -X utf8 -B build/hostwin/host_syntax_check.py ops/radius/v2038-csr-v2
    ops\radius\v2038-csr-v2\op_host\radius.cpp:132:18: warning: variable 'spin' set but not used
    ops\radius\v2038-csr-v2\op_host\radius.cpp:228:60: warning: unused parameter 'context'
    ops\radius\v2038-csr-v2\op_host\radius.cpp:231:66: warning: unused parameter 'context'
!! 开关行没找到，B 态检查跳过
HOST SYNTAX PASS（桩不等于真头文件）

$ python -X utf8 -B build/v2038_csr_v2/test_csr40.py
>   排池分支执行证据：6/23 个用例里有格子真进排池路；Sort32 次数 = sortpool-d2-c4scale=173,
    c4scale-r08-d2=112, c4like-sparse-d2-ign=107, c4scale-r10-d2-ign=53, c4scale-r10-d2=7, sortpool-d2-c4scale-ign=3
> RESULT: PASS   (23 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)
```

**8 条 WARN 全部是同一类**：预检只想提醒「新出现的 flag id 要确认不撞号」。本包的 flag 用法是
`SetFlag` 紧接 `WaitFlag`（无嵌套、无跨阶段悬挂），且三处用的都是 id `0` —— 与血统各处
（L518/706/1165/1674）的用法同型：**同 id 必须成套消费完再复用**，本包每处都是立刻消费。⇒ 不构成风险。
