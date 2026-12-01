# v1800-c4lean —— c4 每查询固定项的**发射次序**探针（Exact 距离链交错 + 删一道重复 `PIPE_ALL`）

> **本包状态：未发**（sid：未发）。全部时间/收益数字一律 `[UNVERIFIED]`。
> 本地门禁（CPU shim / hostsim）**只证语义逐字节等价，不证性能**；本机无 NPU、无 CANN，任何"更快"都不是实测。

---

## 0. 一句话

c4（判题 `n ∈ [16384,24576)`、`k=64`、`D=2`、单批、cells 臂）的每查询时间里有 **6 条向量 op 是纯串行的**；
本包**不改一条 op 的语义、不改 op 条数**，只把其中两条**互不依赖**的子链交错发射，并删掉一道**可证空转**的重复 `PIPE_ALL`，
用来单独检验 OPLAW 律 2′ 的「73 cycle 是**依赖**代价、可被独立 op 隐藏」这个假设。
**它是价格律探针，不是 "c4 提速包"。**

---

## 1. 血统（整目录复制，源包逐字节）

| 文件 | md5 |
|---|---|
| `op_kernel/radius.cpp`（源 `v1791-small-direct-gm`） | `849c2e251f4bf0b7f8f81b89c2a31285` |
| `op_host/radius.cpp` | `c281f275527b9b83538cd82513bfc720` |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | `c34c69a6ddb6e9922249c51e8a2a1e88` |

基线 `v1791-small-direct-gm` = 8/8 Pass、判题 sid `6b09740885ad43bbe08b4efc`、衍生均分 34.58。
**本包只有 `op_kernel/radius.cpp` 一个文件与基线不同**（其余三个文件 md5 相同，见 `check_scope` 输出）。
`op_host/` 一个字节未动 ⇒ 进臂门、`blockDim`、`workspace=0`、tiling key 全部与基线同。

---

## 2. 唯一变量（具体到行）

**机制名：`RadiusCellExact` 每查询距离链的「发射次序」**（等价变换，不是算法）

源 `v1791` L1586–1601 → 本包 L1586–1628：

```cpp
// 旧（v1791 L1587-1594）：d 循环把两条子链串起来 ⇒ 6 条 op 全串行
for (int d=0; d<DD; ++d) {
    auto v = d ? u.term : u.dist;
    Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);   // 依赖
    PipeBarrier<PIPE_V>();
    Mul(v,v,v,al);                                        // 依赖上一条
    PipeBarrier<PIPE_V>();
    if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
}

// 新（本包 L1597-1620）：
if (DD >= 2) {
    Adds(u.dist, u.packed(0), -u.ys.GetValue(q), al);      // 写 dist
    Adds(u.term, u.packed(1), -u.ys.GetValue(512+q), al);  // 写 term —— 与上一条**无 RAW/WAR**
    PipeBarrier<PIPE_V>();
    Mul(u.dist,u.dist,u.dist,al);                          // 写 dist
    Mul(u.term,u.term,u.term,al);                          // 写 term —— 与上一条**无 RAW/WAR**
    PipeBarrier<PIPE_V>();
    Add(u.dist,u.dist,u.term,al);
    PipeBarrier<PIPE_V>();
    if (DD >= 3) { /* 第三维仍串行：它写 term，与合并后的 dist 有 RAW */ }
} else { /* DD==1 原样 */ }
```

**逐位等价论证（这是本包唯一敢下的结论）**

1. 每个目的张量**自己的读写次序一字未改**：`dist` 仍是「Adds → Mul →（合并时）读」；`term` 仍是「Adds → Mul → 读」。
2. 交错只发生在**不同张量**之间：`Adds(dist)` 与 `Adds(term)` 读的是不同源（`packed(0)`/`packed(1)`）、写的是不同目的；
   `Mul(dist)` 与 `Mul(term)` 同理。IEEE-754 逐元素运算之间无顺序耦合 ⇒ 结果位不变。
3. `u.ys.GetValue(d*512+q)` 的取值下标完全未变（d=0→`q`、d=1→`512+q`、d=2→`1024+q`），读次数也未变（DD 次）。
4. DD=3 的第三维**没有**被交错（它写 `term`，而合并 `Add` 刚读过 `term` ⇒ WAR 依赖真实存在，必须排在后面）。
5. 被删的那道屏障：源 L1600/L1601 是**连续两道** `PipeBarrier<PIPE_ALL>()`，中间零语句；
   屏障只约束"它两侧的访存次序"，同域连发两次与一次等价 ⇒ 第二道可证空转。**保留的那道**是
   `GatherMask`（写 `u.hits`）→ 下面 `ids.GetValue(wr-1)`（V→S 读）之间的唯一同步，**没有动**。

**为什么不是已封方向**

| 已封族 | 为什么不是它 |
|---|---|
| 屏障**数量**（§0.5 第 3 条，`v836`：一道 ≈ **1.04 cycle**） | 本包删的只有 1 道/查询 ≈ **1 cycle**，删屏障**不是**本包的机制；机制是"让独立 op 重叠"。本包同时报这个数，**正是为了证明它不是钱**。 |
| 造表向量化 / `blockDim` / 依赖深度 / 写端攒批 / FMA / fp16 打包 | 一个字节都没碰 |
| 空间索引（块 AABB / 一维 F2 / 标量 qgrid） | 未碰；箱与候选顺序完全不变 |
| 算子类型（`ASCENDC_TPL_KERNEL_TYPE_SEL`） | `tiling_key_radius.h` md5 与基线相同 |

---

## 3. 本地门（全部只证语义）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py v1800-c4lean` | **PASS**（0 不一致 / 29） |
| `build/_suite_cells.py v1800-c4lean` | **PASS**（0 / 8） |
| `build/_suite_seg.py v1800-c4lean` | **PASS**（0 / 13） |
| `build/_golden_cmp.py v1791-small-direct-gm v1800-c4lean` | **PASS**（0 / 8，逐字节） |
| `build/_prefire_check.py ops/radius/v1800-c4lean --parent=ops/radius/v1791-small-direct-gm` | 见 §3.1 |
| `build/v1800_c4lean_gate.py`（**跨包** bn=40 逐字节 A/B，本包新建） | **ALL IDENTICAL**（9 case，见 §3.2） |

### 3.1 `_prefire_check`
以基线为 parent 逐行 diff 后跑 A1–A6 / C1–C2 形态检查（输出原样附在 §8）。

### 3.2 bn=40 判题拓扑覆盖（**这道门是必须的：默认 `bn=1` 对每核分支零覆盖**）

`build/v1800_c4lean_gate.py`：**同一 shape、同一 `bn`、两个包各自编译一次**，逐字节比较输出文件。

| case | n | m | k | r | side | D | bn | 结果 |
|---|---|---|---|---|---|---|---|---|
| c4-real-n20480 | 20480 | 22100 | 64 | 2.0 | 82.70 | 2 | 40 | IDENTICAL |
| c4-sparse-r0126 | 20480 | 22100 | 64 | 0.126 | 82.70 | 2 | 40 | IDENTICAL |
| c4-dense-r6 | 20480 | 22100 | 64 | 6.0 | 82.70 | 2 | 40 | IDENTICAL |
| c4-compact-side8 | 20480 | 22100 | 64 | 2.0 | 8.00 | 2 | 40 | IDENTICAL |
| c4-bn1 | 20480 | 22100 | 64 | 2.0 | 82.70 | 2 | 1 | IDENTICAL |
| d3-c5like | 16384 | 6000 | 64 | 2.0 | 70.00 | 3 | 40 | IDENTICAL |
| d2-n24575-topbin | 24575 | 8192 | 64 | 2.0 | 90.00 | 2 | 40 | IDENTICAL |
| d2-m520-mincells | 16384 | 520 | 64 | 2.0 | 70.00 | 2 | 40 | IDENTICAL |
| d2-k8 | 8192 | 3000 | 8 | 2.0 | 50.00 | 2 | 40 | IDENTICAL |

**"逐字节相同"不是空话——每一条分支的执行计数由插桩证明真的跑到了**（`build/v1800_c4acct.py`，输出的
`ACCT/ACCTS` 行，见 §4）：`c4-real` 上 `DD>=2` 分支执行 **22100 次**（= m，每查询一次）；
`d3-c5like` 上 `DD>=3` 分支执行 **6000 次**（Exact 调用 80 次、`PB_V/查询 = 7.39` 与 DD=3 路径应有的 8 道吻合）；
`c4-compact-side8` 上容量闸 `flush_cap = 301` 次、`used>=4096` 命中 1 次、`al_max = 4096`（UB 满格）
⇒ **`used` 顶到上限、`isLast=false` 的中途 flush、最大 `al` 这三条最难的分支都在 A/B 里跑过**。
`bc=1` 与 `bn=40` 都覆盖（`bn=1` 只用于证明两包在单核下同路）。

---

## 4. 每查询普查（**本包的主要产出**；本地仪器，只证"执行了什么"，不证时间）

方法：`build/v1800_c4acct.py`（**新建脚本**，内存内插桩，`ops/` 下一个字节都不写；shim 冻结未改，
`GatherMask`/`DataCopyPad` 的 braced-init 用显式重载转发）。判题拓扑 fixture：
`n=20480, m=22100, k=64, r=2.0, side=82.70, D=2, bn=40`，plain 构建与插桩构建**输出逐字节相同**（脚本自检）。

### 4.1 结构（cells 臂，DD=2）

```
cells=80（每核 2.00）  rows_calls=80  group_calls=82  exact_calls=82  load_calls=1700
Rows: size(min/med/p90/max)=183/227/413/759  Σsize=22100 (= m ✓)  size>512=2
Group: nq(min/med/max)=151/227/512          Exact: 82 次 ⇒ 269 查询/次
Exact: used(min/med/p90/max)=376/472/720/912   al_max=960
       按 nq 加权：每查询 used=550.9、al=581.3（Σnq=22100 = m ✓）
       每 cell：Exact 1.025 次、Group 1.025 次、CellLoad 21.2 次、Σal 565
flush_cap=0  probe_tests=820  visits=22100  hitsum=814704（nh 均值 36.9）  tile_ok=22100
neg_stores=0  pad_q=22100（pad 3.5 lane/查询）  scalar_q=0  load_lanes=3447360
```

**判读**：
1. **候选集没饱和**：`used` 的 99 分位 720、上限 912，只有 `n` 的 **2.7%**；`used>2048` 计数 **0**、
   `used>=4096` 计数 **0**、`flush_cap` **0** ⇒ 箱与盒预筛是有效的，**`capacity=4096` 的容量闸一次没开**。
   ⇒ 任何"候选没剪枝、退回全扫"的假设**在 c4 上不成立**。
2. `visits = m = 22100` 说明**每条查询恰好被 Exact 处理一次**（`Σnq = m` 校验通过），没有重复也没有漏。
3. `nh` 均值 **36.9 < k = 64** ⇒ 全批次 `isLast=true` 就够进 tile 路径，**标量回退路径一次没跑**
   （`scalar_q=0`），`-1` 补槽在 Exact 里 **0 次**（`neg_stores=0`）。

### 4.2 每查询 op 条数（Σ / m，`m=22100`）

| op | Rows | Group | Exact | Σ | **Σ/查询** |
|---|---|---|---|---|---|
| Adds | 0 | 820 | 66300 | 67120 | **3.037** |
| Muls/Mul | 0 | 1640 | 44200 | 45840 | **2.074** |
| Add | 0 | 820 | 22100 | 22920 | **1.037** |
| Sub / Maxs / Mins | 0 | 1640 ×3 | 0 | 各 1640 | 各 0.074 |
| Duplicate | 0 | 0 | 27690 | 27690 | **1.253** |
| CompareScalar | 3124 | 820 | 22100 | 26044 | **1.178** |
| GatherMask | 880 | 2460 | 22100 | 25440 | **1.151** |
| Gather | 1760 | 1640 | 0 | 3400 | 0.154 |
| DataCopy | 880 | 820 | 0 | 1700 | 0.077 |
| **DataCopyPad** | 0 | 0 | 44200 | 44200 | **2.000** |
| SetFlag / WaitFlag | 880 | 820 | 2795 | 4495 | 各 0.203 |
| Cast | 0 | 0 | 8385 | 8385 | **0.379** |
| `PIPE_V` | 0 | 8200 | 96785 | 104985 | **4.750** |
| `PIPE_ALL` | 3600 | 2460 | 49790 | 55850 | **2.527** |
| LoadPt（`RadiusLoadPoint` 调用） | 0 | 22100 | 0 | 22100 | 1.000 |
| UB 标量 get / set（已扣除 shim 的 Cast 标量展开） | 5.4 / 2.3 | 3.0 / 3.4 | 5.0 / 8.0 | — | **13.4 / 13.7** |

> 剔除噪声：shim 的 `Cast(int64←int32)` / `Cast(int32←float)` 是**标量循环**（真机是向量 op），
> 会伪造 4 243 200 次 `GetValue`+`SetValue`；上表已按 `castlanes` 扣除（`205.4 → 13.4`）。

### 4.3 OPLAW 逐项计价（价为 `OPLAW.md` 律 2′ / `FACTS.md`，**本次未实测**）

| 项 | 次数/查询 | 单价 | cycle/查询 |
|---|---|---|---|
| 向量 op（Adds/Mul/Add/Sub/Maxs/Mins/Dup/Cmp，`al≈581 ≤ 2028` ⇒ 全部平 73） | 8.802 | 73 | **642.6** |
| `GatherMask` | 1.151 | 88 | **101.3** |
| `Cast`（真机是向量 op） | 0.379 | 73 | 27.7 |
| `PipeBarrier`（`PIPE_V`+`PIPE_ALL` 共 7.28 道） | 7.278 | 1.04 | 7.6 |
| UB 标量 get/set | 27.1 | 7.4 | **200.8** |
| GM 标量读（`RadiusLoadPoint`，`ys`） | 1.0 | 73 | **73.0** |
| **账面小计** | | | **1053** |

反解：判题 c4 = **551.681 µs**、每核 **552.5** 查询 ⇒ 每查询 **0.9985 µs**；
@1.8 GHz = **1797 cycle**、@2.0 GHz = **1997 cycle** ⇒ 每候选点 **3.26 / 3.63 cycle**。
⇒ **残差 741–941 cycle（41–47%）在本地仪器里没有归属**。最可能的归属（**未证**）：
`DataCopyPad` 2×512 B/查询 的 MTE3 时延、`DataCopy` 0.077×16 KB、组尾
`SetFlag/WaitFlag<MTE3_V>(0)` 的硬排空、以及循环控制（`FACTS §12.24 块④` 记 108）。**不许把这些当已知价。**

### 4.4 这张表怎么读（**三条禁止**）

1. **禁止**把"账面 1053"当成"c4 的地板"：实测每核 552 查询 → 残差近一半，账面只是**已解释部分**。
2. **禁止**用账面比例算收益：`v836`（+2904 道屏障 ⇒ +0.23%）、`v1031`（净删 677 B ⇒ −4.5 均分）都证明
   "op/字节数"与时间不是线性关系。
3. **禁止**把本表的 op 条数当"换族后也成立"的常量：换族（查询铺 lane）会把 8.8 op/查询 压成 8.8 op/**批**。

---

## 5. 预期增益与预登记判据

> **🔴 2026-11-28 否决：与 `v887` 同族，`v982` 已判零，未发。**
> 台账 `build/shotlog.tsv:405` 的 `v982-tabpair`（sid `6b067d3085ad43bbe0f1b5de`）把本包同一个变量
> （`RadiusCellExact` 距离链交错，即 `v887-chain2x`）作为机制 B 判过：预登记 `c4 ≤570 ∧ c5 ≤260`，
> 实测 `c4 585.741（+0.13%，零）`、`c5 262.725（−1.47%）`，逐字结论「**该算术段是吞吐受限（指令发射），不是依赖延迟受限**」；
> 同炮对照 `v886` 把该段多跑一遍 ⇒ c4 +20.4%，即该段占 c4 约 **20.5%**，而 2 链交错只吃到 **1.5%**。
> ⇒ **73 cycle 是发射价、不是可隐藏的依赖延迟** ⇒ 「多链交错」整族关闭（含 2 链/4 链，加链不减指令数）。
> 本包保留为**负结果存档**，§5 下面的收益预测**已被判零，不要引用**。

**机制假设（唯一）**：OPLAW 律 2′ 说的 **73 cycle 是"依赖"代价**；两条写不同张量的 op 可以在向量流水里重叠。
若成立，前述 6 条串行 op 由 `6×73` 变成约 `4×73`。

| 项 | 值 |
|---|---|
| 每查询省下的串行层数 | 2 层（`Adds(d0)` 与 `Adds(d1)`、`Mul(d0)` 与 `Mul(d1)` 各重叠一层） |
| 预期 Δcycle/查询 | **−60 ~ −146**（乐观 2 层全隐、保守只隐一半） |
| 折算 c4 | **−3.4% ~ −8.1%** ⇒ `551.681 → 507 ~ 533 µs`（@1.8 GHz 反解，**`[UNVERIFIED]`**） |
| 另加（可证） | 每查询 −1 道 `PIPE_ALL` ⇒ **−1.04 cycle**（≈ −0.06%，单独不可测） |
| 均分影响 | c4 每 1% ≈ **+0.009** 均分 ⇒ 本包 **+0.03 ~ +0.07**，**低于 +0.5 发炮门槛** |

**预登记判据（发给任何人之前先看这三行）**

- **成立**：c4 `≤ 535 µs`（−3% 以上）⇒ 73 cycle 可被隐藏 ⇒ 下一步该做的是"把更多独立 op 并行化"
  （查询铺 lane / 写乒乓），本族值得继续。
- **反证（本族死）**：c4 `> 546 µs`（−1% 以内，落在逐格重复性 `±0.05~0.18` 之外仍不动）⇒
  **73 cycle 是"发射"价、不是"依赖延迟"** ⇒ 反序列化/scheduling 整族**关闭**，不许再派活，
  且此后所有账一律按"每 op 73、不可隐藏"记。
- **中间带**（535–546 µs）：不足以判死，只记为"部分可隐藏"，**不许**据此宣布换族成功。

---

## 6. 为什么它**不**是 c4 的救命包（写给下一个接手的人）

按判题反解，`tbest(c4)=82.826 µs`、`m=22272`、`k=64` ⇒ #1 的输出写率约 **275 GB/s**，
折 40 核 = **3.8 B/cycle/核** ⇒ 每查询写 1024 B 只需 **269 cycle**，即 **148.7 ns/查询**。
我们 **551.681/552.5 = 0.9985 µs/查询 ≈ 1783 cycle**，是它的 **6.6×**。
而本包只动其中 **~150 cycle**。⇒ **c4 的 200 µs 目标买不到"改次序"，只能买到"改结构"**：
候选集已剪到 551（见 §4.1），所以唯一有量级空间的是
**把"逐查询串行 8.8 op"变成"64 查询共用一次 op"（查询铺 lane）+ 写乒乓**。
本包的用途只有一个：**先判死/放行"op 次序"这条免费的路**，别在换族前后反复猜它。

---

## 7. sid

**未发。** 本包没有任何判题读数；§5 的 µs 区间是**反解 + 假设**，不是读数。
若日后出炮，只把**自己这一炮**的 sid 写进本行，**不得借他人 sid**。

---

## 8. 门禁原始输出（原样）

```
$ python -X utf8 -B build/_suite_vec.py v1800-c4lean
RESULT: PASS   (0 个用例不一致 / 共 29)

$ python -X utf8 -B build/_suite_cells.py v1800-c4lean
RESULT: PASS   (0 个用例不一致 / 共 8)

$ python -X utf8 -B build/_suite_seg.py v1800-c4lean
RESULT: PASS   (0 个用例不一致 / 共 13)

$ python -X utf8 -B build/_golden_cmp.py v1791-small-direct-gm v1800-c4lean
RESULT: PASS   (0 个用例不一致 / 共 8)

$ python -X utf8 -B build/v1800_c4lean_gate.py
case                      n      m     k        r     bn | v1791 vs v1800
c4-real-n20480        20480  22100    64    2.000     40 | IDENTICAL
c4-sparse-r0126       20480  22100    64    0.126     40 | IDENTICAL
c4-dense-r6           20480  22100    64    6.000     40 | IDENTICAL
c4-compact-side8      20480  22100    64    2.000     40 | IDENTICAL
c4-bn1                20480  22100    64    2.000      1 | IDENTICAL
d3-c5like             16384   6000    64    2.000     40 | IDENTICAL
d2-n24575-topbin      24575   8192    64    2.000     40 | IDENTICAL
d2-m520-mincells      16384    520    64    2.000     40 | IDENTICAL
d2-k8                  8192   3000     8    2.000     40 | IDENTICAL
RESULT: ALL IDENTICAL (9 cases)
```

`op_kernel/radius.cpp`：`149992 B`、`CRLF 0`、无 BOM（< 390 KB 红线 ✓）；`workspace` 仍为 0（`op_host` 未动）。
