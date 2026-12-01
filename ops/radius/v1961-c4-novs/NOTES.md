# v1961-c4-novs —— 把 c4 的 `ignore_same_index = 1` 从「整条 cells 臂回落」改成「零 V→S 的自身剔除」，顺带把批写宽度按 `k` 放大

> **本包不改算法、不改路由、不改 tiling、不改 UB 布局（UB 增量 0 B）。**
> 两条唯一变量都只在父包 `v1942-cells-novs` 的 cells 臂收尾快路 `RadiusCellExactFast<DD>` 内部与它的一道门上：
>
> * **机制 A**：`ignSame == 1` 的**零 V→S 自身剔除**（六个向量 op，插在 `CompareScalar` 之前）；
> * **机制 B**：批写宽度 `qb = 512/kk`（父包一律 8）。
>
> 其余 3 个上传文件与父包**逐字节相同**。
>
> **sid = 未发**（本包从未提交平台；台账里不许借别人的 sid）。

---

## 0. 一句话

`v1942-cells-novs` 的「零 V→S 收尾快路」在判题机上只兑现了 c5（`215.764 µs`，−9.3 µs），**c4 一格没动**。
原因不在快路本身，在它自己的门：`fastOk` 里硬编码了 `a.ignSame == 0`，而六格里**只有 c4 带
`ignore_same_index = 1`**（按 `data/statements.md` L279 的属性表与 `v534-nruler` 的 `n` 分箱口径推断，
**未在判题机上直接读过该属性值**）⇒ 快路在 c4 上**一次都没进**。

本包把那道门换成一条 **fail-closed 的数值界**，代价是给快路补一条自身剔除：`u.packed(3)` 里本来就存着
**点号的 float 精确值**（`j < 2^24`，由入口闸 `a.n <= 0x1000000` 保证），查询号 `i < 65536`
（由入口闸 `a.m <= 65536` 保证）⇒ `(j-i)^2` 在 float 里**逐位精确**：

* `j == i` ⇒ 链末端把 `+1e30f` 加进 `d2` ⇒ `d2 >= 1e30 > r2` ⇒ 必不命中；
* `j != i` ⇒ 链末端加的是 `-0.0f` ⇒ `d2 + (-0.0f)` **逐位不变**（`d2` 是平方和，恒 `>= +0`）；
* 尾部 padding 哨兵 `j == -1.0f` ⇒ 同样加 `-0.0f`，它本就 `2e60` 的 `d2` 一个 bit 不动。

全链只用 `Adds / Mul / Mins / Adds / Muls / Add` 六条**本仓真机跑过的**向量 op：**0 次 V→S、
0 个未验证 API、0 次 `Select`、0 次 `And`、0 次 `(float)(<unsigned>)`**，每两条同张量读写之间都有
`PipeBarrier<PIPE_V>()`。父包那条「按位置删一个 lane」的逐查询二分整段消失。

---

## 1. 血统、唯一变量、md5

| 项 | 值 |
|---|---|
| 血统包 | **`ops/radius/v1942-cells-novs`** |
| 父 `op_kernel/radius.cpp` | 164 588 B，2 698 行，md5 **`28DB07615517C735127F1308207D28C9`** |
| 父 `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036A15004028CF2B3069319C56A7618` |
| 父 `op_kernel/tiling_key_radius.h` | 1 146 B，md5 `C34C69A6DDB6E9922249C51E8A2A1E88` |
| 父 `op_host/radius.cpp` | 13 440 B，md5 `C281F275527B9B83538CD82513BFC720` |
| 本包 `op_kernel/radius.cpp` | **169 088 B**，**2 750 行**，md5 **`E33C0611E7CB471A50A5810BF7DE27CD`**，UTF-8，`\r\n == 0` |
| 本包其余 3 个上传文件 | **与父包逐字节相同**（`build/v1961_c4novs/hygiene.py` §4/§6 逐字节核对） |
| 差分 | `_prefire_check.py --parent=` 报**新增/改动 62 行**；体积 `+4 500 B` |
| 源文件体积 | 169 KB ≪ **390 KB** 红线 |
| **UB 增量** | **0 B**（一个成员都没加：机制 A 复用已死的 `u.work`，机制 B 只改栈上的 `rowI[8] → rowI[32]`） |
| **唯一变量 A** | `op_kernel/radius.cpp` **L1768–L1791**（`if (a.ignSame) { … }` 六条 op + 6 道 `PIPE_V`，在 L1792 `CompareScalar` 之前）+ 论证注释 **L1725–L1735** |
| **唯一变量 B** | 同文件 **L1747–L1753**（`qb` 公式 + `rowI[32]`）+ 论证注释 **L1737–L1741** |
| 门 | 同文件 **L1864–L1868** `fastOk`：`(a.ignSame == 0)` → `(!a.ignSame \|\| a.r2 < 1.0e28f)`（注释 ①′ 在 L1848–L1856） |
| `RadiusCellExact<DD>`（父包原路） | **L1561–L1675，与父包逐字节相同** ⇒ 回落组可证不变 |
| `RadiusCellExactFast` 的调用点 | **L1945**（`fastOk && cleanSinglePass` 分支里，全仓唯一调用点） |
| sid | **未发** |

与父包**零交叉**的部分：`SMALL_US == true` 的 µs 四格（`if constexpr (!SMALL_US)` 已把 cells 臂编译期裁掉）、
网格臂 / 分段臂 / 标量臂 / `RadiusSmallDirect`、`op_host` 的 tiling、三份 tiling 头 —— 全部一字未动。

---

## 2. 改了什么（逐段）

### 2.1 机制 A：`ignSame == 1` 的零 V→S 自身剔除（L1768–L1791）

```cpp
if (a.ignSame) {
    Adds(u.work, u.packed(3), -(float)(int32_t)i, al);   // t = j - i     （float 精确整数区）
    PipeBarrier<PIPE_V>();
    Mul(u.work, u.work, u.work, al);                     // t = (j-i)^2   （逐位精确）
    PipeBarrier<PIPE_V>();
    Mins(u.work, u.work, 1.0f, al);                      // t = min(t,1) ⇒ j==i:0 / j!=i:1
    PipeBarrier<PIPE_V>();
    Adds(u.work, u.work, -1.0f, al);                     // ⇒ -1 / 0
    PipeBarrier<PIPE_V>();
    Muls(u.work, u.work, -1.0e30f, al);                  // ⇒ +1e30 / -0.0f
    PipeBarrier<PIPE_V>();
    Add(u.dist, u.dist, u.work, al);                     // d2 += 上面那项
    PipeBarrier<PIPE_V>();
}
CompareScalar(u.mask, u.dist, a.r2, CMPMODE::LE, al);     // ← 父包原句，未改
```

**为什么逐位安全（三条 lane 全覆盖）**

| lane 类型 | `(j-i)^2` | `Mins(,1)` | `-1` | `×(-1e30)` | `d2 + 该项` |
|---|---|---|---|---|---|
| `j == i`（自身） | `0`（精确） | `0` | `-1` | `+1e30` | `≥ 1e30 > r2` ⇒ **必不命中** |
| `j != i`（正常候选） | `≥ 1`（精确） | `1` | `0` | `-0.0f` | `d2 + (-0.0f) ≡ d2`（含 `+0 + -0 = +0`） |
| `j == -1`（尾部 padding） | `(1+i)^2 ≥ 1` | `1` | `0` | `-0.0f` | 哨兵 `d2 = 2e60`，一个 bit 不动 |

* 精确性来源：`u.packed(3)` 是 `GatherMask` 从 `u.work = serial + st` 压出来的**点号浮点值**，
  点号 `< 2^24`（入口闸 `a.n <= 0x1000000`）；`i` 是查询全局号 `< 65536`（入口闸 `a.m <= 65536`）⇒
  `j - i` 与 `(j-i)^2` 都在 float 的精确整数区（`|j-i|^2 < 2^48` 时平方仍精确 —— 实际 `|j-i| < 2^24`
  且**只有 `j == i` 才需要 0**，其余只需 `≥ 1`，所以连"平方是否精确"都不承重，`Mins(,1)` 只吃符号与零性）。
* 剔除是**把那条 lane 的 `d2` 推爆**，不是删 lane ⇒ 不需要掩码 bit 序（LSB-first）、不需要回读 `selv`、
  不碰 `And/Select`（`And` 无本仓真机证据；`Select` 在 `v980` 的编译门上风险更高）。
* **门侧补偿**（L1866）：`(!a.ignSame || a.r2 < 1.0e28f)`。`r2` 有限且远小于 `1e14` ⇒ 恒成立；
  万一不成立就**整组回落父包原路**（fail-closed，输出与父包逐位同，只是不用快路）。

### 2.2 机制 B：批写宽度按 `kk` 放大（L1747–L1753）

```cpp
int qb = (kk > 0 && kk <= 32) ? (512 / kk) : 8;
if (qb > 32) { qb = 32; }          // rowI[32] 上限：kk=8 时 512/8 = 64 被这里钳住
if (qb < 1)  { qb = 1; }
for (int q0 = 0; q0 < nq; q0 += qb) {
    const int rem = (nq - q0 < qb) ? (nq - q0) : qb;
    int64_t rowI[32];              // 父包是 rowI[8]
    …
```

`512/kk` 是「五个 tie 缓冲各 512 lane ⇒ 每批 `rem*kk <= 512`」这条容量约束的**精确上界**：

| `k` | 父包 `qb` | 本包 `qb` | 每批 lane | `Cast`/`MTE3_V` 对数 |
|---|---|---|---|---|
| 8 | 8 | **32** | 256 | ÷4 |
| 16 | 8 | **32** | 512 | ÷4 |
| 24 | 8 | **21** | 504 | ÷2.6 |
| 32 | 8 | **16** | 512 | ÷2 |
| 64 | 8 | 8（不变） | 512 | ×1（与父包逐位同） |

c4 的判题形状 `k ∈ {8,16,24,32}` 全部落在放大支；c5 的 `k = 64` **一个数都不变**（这也是回归用例
`c5-*` 的 `batch` 计数与父包一致的实测依据，见 §4）。

### 2.3 `fastOk` 的门（L1864–L1868）

```cpp
const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0
                    && (!a.ignSame || a.r2 < 1.0e28f)   // ← 父包这里是 (a.ignSame == 0)
                    && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)
                    && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);
```

`cleanSinglePass` 门**未改**：中途 flush 过的组照样整组回原路（那种组里 `u.counts` 已非全 0，
快路「每条查询都从 0 开始写」的前提不成立）。

---

## 3. 为什么不是已封方向

* **不是 `v1942` 已做的东西**：v1942 的机制是「删掉每查询的标量回读 + 逐槽 `SetValue`」，sink 形态；
  本包是**把一类输入（`ignSame == 1`）从"用不上快路"变成"用得上"**，改的是门与候选的距离链。
* **不碰 `AGENTS.md` §0.5 的闭线**：机制 A 没有造表 / 没有换域 / 没有 `Cast`、`Duplicate` 的新用法；
  它复用的 `u.packed(3)` 是父包每次 `GatherMask` 本来就写的那一份。机制 B 只是把**已有的**
  `Duplicate/Cast/DataCopyPad` 序列的批宽度改成容量上界，没有新增任何 API 家族。
* **不是 `v838` 那条已判负的形态**（`D1+D2`：预填 `-1` + 常量长度 `DataCopyPad`，`+8.4 µs`）：
  那条要按序跨行重排 `(i, id)` 对；本包一行内 `id` 已在 `u.packed(3)` 里、`i` 由魔数链给出，不重排。
* **不违 `v980` 的编译门**：本段没有任何 `(float)(<无符号>)`；`i` 先经 `(int32_t)` 中转。

---

## 4. 插桩结论（`bn=40` 判题拓扑 · `build/v1961_c4novs/test_v1961.py`）

`AGENTS.md` §9 ⑳：五道常设门都跑 `bn=1`，对「每核 / 每分组」分支零覆盖。本包新增的专门门禁跑
**`bn=40`**（`blockDim = min(AIV, m) = 40`），三列 `REF`（无 `RADIUS_HAVE_VEC` 的标量链）/ `B`（本包）/
`NEG`（改坏三处常量），并插桩 `fast/grp/fastok/clean/orig/mid/Σnq/cores/ign/batch/nq∈[min,max]`。

**14 个用例全部 `B == REF`（逐字节）**，`NEG != REF` 命中 13/14（唯一无差异的是超稠密回落用例，
按设计**必须**无差异）。

### 4.1 靶子：c4 形状 + `ignSame == 1`（`n = 20000, m = 16384, D = 2, fp32, y = x[:m]`）

| 用例 | `k` | `r` | fast | grp | Σnq | cores | ign | batch |
|---|---|---|---|---|---|---|---|---|
| `c4i-k8-rsparse` | 8 | 0.1 | 81 | 81 | 16384 | 40 | 16384 | 551 |
| `c4i-k8-rmed` | 8 | 5.0 | 82 | 82 | 16384 | 40 | 16384 | 550 |
| `c4i-k8-rdense` | 8 | 20.0 | 80 | 80 | 16384 | 40 | 16384 | 555 |
| `c4i-k16-rsparse` | 16 | 0.1 | 80 | 80 | 16384 | 40 | 16384 | 553 |
| `c4i-k16-rmed` | 16 | 5.0 | 80 | 80 | 16384 | 40 | 16384 | 551 |
| `c4i-k16-rdense` | 16 | 20.0 | 80 | 80 | 16384 | 40 | 16384 | 549 |
| `c4i-k32-rsparse` | 32 | 0.1 | 80 | 80 | 16384 | 40 | 16384 | 1065 |
| `c4i-k32-rmed` | 32 | 5.0 | 80 | 80 | 16384 | 40 | 16384 | 1064 |
| `c4i-k32-rdense` | 32 | 20.0 | 81 | 81 | 16384 | 40 | 16384 | 1056 |
| `c4i-same-k64` | 64 | 6.0 | 80 | 80 | 16384 | 40 | 16384 | 2085 |

全部用例同时满足：**`fast == grp`（没有任何收尾组回落）、`fastok == grp`（门一次没 decline）、
`clean == grp`（没有中途 flush）、`Σnq == m`（每条查询恰好被快路写一次）、`cores == 40`（40 个核都进了快路）、
`ign == m`（机制 A 对**每一条查询**都执行过）、`mid == 0`**。

三条关键结论：

1. **`fast == grp == 80~82`**：c4 的 `n = 20000 ⇒ nc = 80` 格、每核 2 格 ⇒ **40 核 × 2 格全部落到快路**，
   一路无回落。这是本包相对父包的唯一价值来源，也是它必须被 `bn=40` 证明的地方。
2. **`ign == 16384 == m`**：机制 A **确实逐查询执行**（不是死码）；`NEG` 列把链里 `-1.0f` 改成 `0.0f`
   后输出就变了 ⇒ 对拍器对这六条 op 有分辨力。
3. **`batch` 与 `qb` 自洽**：`k = 8/16` 时每批平均填充 `29.8 / 29.5` 条（`qb = 32`），`k = 32` 时 `15.4`（`qb = 16`），
   `k = 64` 时 `7.7`（`qb = 8`，与父包同）⇒ 机制 B 在 c4 上把批数压到父包口径的 **1/4 / 1/4 / 1/2、c5 不变**。

### 4.2 同用例的**父包对照**（`$env:V1961_KERNEL = ops\radius\v1942-cells-novs\…`）

| 用例 | 本包 grp | 父包 grp | 本包 fast | 父包 fast | 父包 fastok | 父包 orig |
|---|---|---|---|---|---|---|
| `c4i-k8-rsparse` | 81 | **81** | 81 | **0** | 0 | 81 |
| `c4i-k8-rmed` | 82 | **82** | 82 | **0** | 0 | 82 |
| `c4i-k8-rdense` | 80 | **80** | 80 | **0** | 0 | 80 |

⇒ ① **分组数逐例相同**（`grp` 由父包的格划分决定，本包没有动它）；② 父包在这三个 c4 用例上
`fast = 0 / fastok = 0 / orig = grp`，**每一个收尾组都回落**，这正是 v1942 拿不到 c4 的机制证据。

（`grp` 为什么是 80/81/82 而不是恒定 80：`nc = 80` 个格按坐标分箱，各格查询数并不均匀
（实测 `nq ∈ [3, 512]`，个别格 > 512 会被 `first += 512` 切成两组）。**这是父包的性质，与本包无关** ——
同一批用例跑父包得到完全相同的 80/81/82。）

### 4.3 回归：c5 形状 + `ignSame == 0`（`n = 60000, D = 3, fp16, k = 64`）

| 用例 | `m` | `r` | fast | grp | Σnq | cores | ign | batch |
|---|---|---|---|---|---|---|---|---|
| `c5-sparse` | 4000 | 0.1 | 40 | 40 | 4000 | 40 | 0 | 516 |
| `c5-medium` | 4000 | 21.0 | 40 | 40 | 4000 | 40 | 0 | 520 |
| `c5-med-m5100` | 5100 | 6.0 | 40 | 40 | 5100 | 40 | 0 | 661 |

`k = 64 ⇒ qb = 8` 与父包逐位同（`batch` 也只有父包口径）；`ign == 0` 证明机制 A 对 `ignSame == 0` 的格
**一个 op 都不执行**（`if (a.ignSame)` 在数据侧就是死支）。

### 4.4 回落：超稠密档（`half = 4`，候选提前顶满 `u.capacity = 4096`）

`c4-dense`（`n = 20000, m = 4000, r = 2.0, half = 4`）：`mid = 72` 次中途 flush、`fast = 0`、`Σnq = 0`、
`ign = 0`，输出仍与 `REF` 逐字节相同 ⇒ `cleanSinglePass` 门与 `writtenAll` 尾补逻辑都没被本包破坏。

---

## 5. 预期增益与预登记判据（**全部 `[UNVERIFIED]`**）

本机没有 NPU / CANN，只有 hostsim（`build/research/2dtile/`），**它只证语义、不证性能** ⇒ 下面全是预期值。

**机制 A 的成本账（老实说）**：`Adds/Mul/Mins/Adds/Muls/Add` 六条 op 都在 `al` 条 lane 上，
而 `al = (used+63)&~63` 是**本组已累积的全部候选数**（c4 判题档可长到 4096）⇒ 每查询新增的
向量工作量 ≈ 快路原有 `al` 算术（DD=2 时 6 条）的 **1 倍**。换来的是删掉父包回落路径的：
① 每查询一次 `last = ids.GetValue(wr-1)`（≈73 cycle 的 GM/UB 标量读）+ `ignSame` 那条
**逐查询二分**（`ids.GetValue` × log2(wr)，同一处 L1611–L1620）；② 每命中 2 次标量 GM 存
（非 tile 支路 `a.o0[…]=i / a.o1[…]=id`，c4 稀疏档 `h=37`、`k=32` ⇒ 每查询 64 次）。
**净符号本机测不出来**，这是本包最大的不确定性。

**预期方向**（判题机，c4）：

* 机制 A：c4 **必须**从「整组回落」变成「整组走快路」。v1942 在 c5 上量到快路本身值 **−9.3 µs**；
  c4 的候选集更小（`nc = 80` ⇒ 每格约 `n/nc = 250` 个点，c5 是 `nc = 40` ⇒ 每格约 1500 个点）
  ⇒ c4 上快路原生的 `al`-lane 优势更小、机制 A 那六条固定 op 的成本占比更大，**这是本包最可能兑现不了的地方**。
* 机制 B：c4 的 `Cast` 次数与 `MTE3_V` 屏障对数为父包的 `1/4 ~ 1/2`。

**预登记判据（发炮前先写死，回来看）**

1. **c4 必须 < 现行 c4**。若 c4 落在 ±2 µs 内 ⇒ 判「机制 A 的成本被 `al` 算术吃平」，**下一发改 5-op 形式**
   （`Sub/Mul/Mins/Muls(1e30)/Add`，见 §6 末条）或按 `used` 分段只对 `j` 附近剔除；
2. **c5 不许变慢**（`|Δ| ≤ 1 µs`）：机制 A 在 c5 是数据死支、机制 B 在 `k = 64` 逐位不变 ⇒ 任何
   c5 变化都只能来自代码体积/布局税，**必须当成负信号**；
3. `k = 64` 的 c4 档（若判题 c4 真有 `k = 64`）只有机制 A 生效；`k ≤ 32` 的档两机制叠加。

---

## 6. 已知边界 / 风险

1. **`1e28f` 界**：`ignSame == 1` 且 `r2 >= 1e28f` 的组会整组回落（输出与父包逐位同，只是不用快路）。
   这是 fail-closed 的有意代价。
2. **`u.work` 的复用**：机制 A 用的是 `u.work`，它在 packing 之后、`Duplicate(u.work, -1.0f, kk)` 之前
   是自由张量（`u.work` 与 `u.hits` 在 `136*1024` 处有意别名，容量 4096 float；`al = (used+63)&~63 <= 4096`
   由 `u.capacity` 保证）⇒ 不越界、不脏写。
3. **`a.ignSame` 的语义**：题面 L279 明确「跳过 `j == i` 的索引对」且 `j` 是**全局点号**
   （L254 括号已把歧义钉死）⇒ 这里的 `i` 取 `epoch + u.rows.GetValue(...)`（全局）而不是组内下标，
   与父包回落路径的 `id == i` 判据**逐字同源**。
4. **没有真机验证** ⇒ 机制 A 那六条 op 的**数值**性质已在 hostsim 上与标量链逐字节对拍
   （14 例 × 3 列），但**性能符号未知**。
5. **一个更短的等价形态（未采纳、未验证）**：`Sub → Mul → Mins(,1) → Muls(1e30) → Add` 五条 op 即可
   （`j != i` 时加 `+0.0f` 而不是 `-0.0f`；`d2` 是平方和恒 `>= +0`，所以同样逐位不变）。
   本包按任务书要求**逐字**使用六条 op 那版，五行版留作下一发的备选。
6. **分组数会随数据变成 80/81/82**（个别格查询数 > 512 被 `first += 512` 切成两组）：这是父包性质，
   §4.2 有父包对照；本包的断言因此写成 `fast == grp` + `grp >= 80`，不写死 `== 80`。

---

## 7. 门禁（全部已跑，命令可直接复现）

```powershell
# 1) 语义门禁（3 道常设，全跑 bn=1）
python -X utf8 -B build\_suite_vec.py    v1961-c4-novs      # 29/29 PASS
python -X utf8 -B build\_suite_cells.py  v1961-c4-novs      #  8/8  PASS（含 cells-ign-k16：机制 A 端到端）
python -X utf8 -B build\_suite_seg.py    v1961-c4-novs      # 13/13 PASS

# 2) cells 臂 · 判题机拓扑 bn=40
python -X utf8 -B build\v1032_pc.py v1961-c4-novs 40        #  8/8  PASS

# 3) 本包专用：bn=40 + 机制插桩（AGENTS §9 ⑳；14 用例 × 3 列）
python -X utf8 -B build\v1961_c4novs\test_v1961.py          # PASS（0 处不合格）
#    父包对照（只比分组数 / 回落计数）：
$env:V1961_KERNEL="ops\radius\v1942-cells-novs\op_kernel\radius.cpp"
python -X utf8 -B build\v1961_c4novs\test_v1961.py c4i-k8   # grp 81/82/80 与上文相同
Remove-Item Env:\V1961_KERNEL

# 4) 出包体检 + 预检
python -X utf8 -B build\v1961_c4novs\hygiene.py                          # HYGIENE: PASS
python -X utf8 -B build\_prefire_check.py ops/radius/v1961-c4-novs `
       --parent=ops/radius/v1942-cells-novs                             # PASS（+62 行, 0 err / 0 warn）
```

---

## 8. 一句话结论

**c4 那 6.6× 的深坑里，v1942 的快路只能靠 `ignSame == 0` 才肯跑；本包用 `u.packed(3)` 里现成的精确点号
算 `(j-i)^2`，把「自身命中」那条 lane 的 `d2` 推到 `1e30`（其余 lane 逐位不动），从而在零 V→S、
零未验证 API 的前提下让 c4 也整组走快路（`bn=40` 实测 40 核 × 2 格、`fast == grp == 80~82`、`ign == m`），
同时把批写宽度按 `512/kk` 放大、`Cast`/`MTE3_V` 对数降到父包的 1/2~1/4。**
**但机制 A 的六条 `al`-lane op 与它换掉的标量 V→S 链价差本机测不出来 ⇒ 收益 `[UNVERIFIED]`，判据见 §5。**
