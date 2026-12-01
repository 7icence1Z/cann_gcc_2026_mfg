# v1841-c6bin4 —— c6 有序数组臂：修掉 v1840 的三处 32 B 必死点，并把覆盖上界抬到 `n ≤ 8192`

**sid = 未发**（本包没有提交过平台；下面所有时间/收益一律 `[UNVERIFIED]`，只有本地逐字节对拍与陷阱门读数是真的）

---

## 0. 一句话

血统 = `ops/radius/v1791-small-direct-gm`（真机 8/8 Pass）整目录复制，**只**把一个已经写完但在真机上
`Runtime Error` 的 c6 臂（`v1840-c6bin3` 的 `RadiusC6Bin`）按三处必死点逐条修好再放进来，
并把它的覆盖上界从 `n ≤ 6144` 抬到 **`n ≤ 8192` 全覆盖**（判题 c6 的 `n` 上界就是 8192）。
其余一切（host、tiling、所有既有臂）**逐文件字节相同**。

---

## 1. 血统与逐文件 md5

父包 `ops/radius/v1791-small-direct-gm`（**冻结，本包一个字节都没动它**）：

| 文件 | 字节 | md5 | 本包 |
|---|---|---|---|
| `op_host/radius.cpp` | 13 440 | `C281F275527B9B83538CD82513BFC720` | **逐字节相同** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 1 146 | `C34C69A6DDB6E9922249C51E8A2A1E88` | **逐字节相同** |
| `op_kernel/radius.cpp` | 147 817 / 2 485 行 | `849C2E251F4BF0B7F8F81B89C2A31285` | 本包 174 788 B / 2 915 行 / md5 `DD8D6588A181CA2CB7ECD20B8748F6F3`，`\r\n` 处数 **0** |

生成器：`build/v1841_mk.py`（新建脚本，`--check` 模式可验"父包 → 本包"的两处插入**可逆**：
把两段插入的原文各删一次，逐字节回到父包；`write()` 里断言 `b'\r' not in data`）。

---

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp` 只有 **两处** 插入，两处都在新增的独立代码块里：

| 编号 | 位置（本包行号） | 内容 |
|---|---|---|
| ① | L2100–L2470 | `RadiusBinSlotX`（L2123）+ `RadiusC6Bin<DD>`（L2138，`__attribute__((noinline))`）+ `V1841_BIN_OFF` / `V1841_BIN_TRACE` 开关与 `g_ab_ok/g_ab_gate/g_win` 钩子（L2102–L2118） |
| ② | L2485–L2502 | 进臂门 `binGate` + 调用点（L2500） |

调用点的**完整语义**（这段就是"唯一变量"的全部外壳）：

```cpp
if constexpr (!SMALL_US) {                       // µs 四格：`if constexpr` 连实例化都不做（L2520 的 cells 臂同理）
    if constexpr (!FP16 && DD == 2) {
        const bool binGate = (!a.seg) && (a.bx == 1) && (a.by == 1) &&
                             (a.n0 == 0) && (a.head == 0) &&
                             (a.n >= 256) && (a.n <= 8192) &&
                             (a.k >= 1) && (a.k <= 64) && (a.r > 0.0f);
        if (binGate) { if (RadiusC6Bin<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; } }
    }
}
```

`if constexpr (SMALL_US)` 为真时**不求值也不实例化**它 ⇒ 与 v1770 那次"µs 四格与 ms 臂零耦合"的纪律一致。
臂内部还有 8 道 fail-closed 闸（L2154–L2158、L2163、L2182、L2328–L2329），**全部在任何 GM 写之前**，
任一道不过就 `return false` ⇒ 未写一个字节 ⇒ 原路 `RadiusQueryCells` / `RadiusGridScan` 语义不变。
最后一行 `V1841_GATE(0)`（L2467）是"真进到查询尾"的钩子，本地 `bn=40` 用它给出 40/40 覆盖证据。

---

## 3. 为什么不是已封方向

- **不是"造表向量化"族**（§0.5 第 1 条已闭）：本臂的恒等表 `id4/id8` 用的是父包 L1962–1974 **同款**写法
  （标量填 `0..7` 种子 + `PipeBarrier<PIPE_ALL>` + 从 `L = 8` 起倍长 `Adds<int32>`），
  而 `Adds<int32>` 本身是**活的**（`v719-tabdouble` 判题 8/8 Pass、八格都有读数，`FACTS.md` §19.1）。
- **不是 cells 臂 / query-tile / AABB / F2 桶**：本臂不动候选顺序、不动块划分，只把"扫一遍点的距离"换成
  "按 x 桶排好序的连续窗口"，且**顺序等价性由 `best[]` 取 K 最小 id 显式保证**（见 §5）。
- **不是写端/屏障/blockDim/`NB` 旋钮**（§0.5 第 3、4 条已闭）：一个字节都没动这些。
- **不是 `tiling_key` 内核类型**（§4(a) 死门）：没动。

---

## 4. v1840-c6bin3 的 `Runtime Error` 根因（本包存在的唯一理由）

判题读数（sid `6b0a804085ad43bbe05f02cc`）：c1–c5 Pass（8.410 / 7.093 / 71.482 / 549.945 / 220.805），
**c6 `Runtime Error`**，c7/c8 `Skipped`。`ACL error 507015` = UB 向量指令**地址不 32 B 对齐或越界**。
`build/v1840_align.py` 只拦 `GatherMask`/`Gather` 的 `dst` ⇒ 三处全漏。三处逐条：

### 必死点 ①（v1840 L2504–2508）：恒等表倍长从 `L = 1` 起

```cpp
for (int32_t L = 1; L < (int32_t)QCH; L <<= 1) {
    Adds(id4[L], id4, (int32_t)(L*4), (int32_t)L);      // L=1 ⇒ dst 字节偏移 4
    Adds(id8[L], id8, (int32_t)(L*8), (int32_t)L);      // L=1 ⇒ 8,  L=2 ⇒ 16
    ...
}
```
`L ∈ {1,2,4}` 时 `dst` 只偏 **4 / 8 / 16 B** ⇒ 首格就 `507015`。
**修法（照父包 L1962–1974 的成熟写法）**：标量填 `id4[0..7] = 4i`、`id8[0..7] = 8i`，`PipeBarrier<PIPE_ALL>()`，
倍长**从 `L = 8` 起**，每步 `PipeBarrier<PIPE_V>()`（本包 L2230–L2239）。

### 必死点 ②（v1840 L2548–2549）：`Duplicate(Ax[n], …)` 的基址不是 32 B

```cpp
Duplicate(Ax[n], POISON, (uint32_t)(nmem - n));   // 基址 4·n
Duplicate(Bx[n], POISON, (uint32_t)(nmem - n));
```
`n % 8 != 0` 时 `4·n % 32 != 0`（`n = 4097` ⇒ 16 388 B，`%32 == 4`）。
**修法**：改成**整面** `Duplicate(Ax, POISON, nmem)` / `Duplicate(Bx, …)`（基址 0，必对齐，本包 L2222–2223，
在循环 1 **之前**），循环 1 结束后再把这 ≤7 个"32 B 粒度写脏的末槽"用**标量**刷回毒值（L2265–L2269）+ `PIPE_ALL`。

### 必死点 ③（v1840 L2511 起循环 1 的 `Gather`）：`count` 超过了搬到的点数

`al = round_up64(len)` 但只搬了 `nf8 = (len·DD + 7) & ~7` 个 float ⇒ `Gather(Ax[st], raw, id8u, 0u, al)` 会读到
`raw` 的已搬区之外。**修法**：`count` 改成 `len8 = (len + 7) & ~7`（本包 L2246/L2251–2252），
查询侧同理用 `qn8 = (qn + 7) & ~7`（L2404/L2409–2410）。

### 第 ④ 处（lead 指出，本包一并修）：GM `DataCopy` 的源基址

v1840 L2653 `DataCopy(raw, gy[(uint32_t)(qb * DD)], qf8)`：判题机 `qs0 = m·bid/bn` 不保证是 4 的倍数
（`m=400, bn=40` 时 `qs0 = 10·bid`，`bid` 为奇数 ⇒ `qb % 4 == 2`），此时 `qb·DD·4 % 32 == 16`。
**修法（零额外代价、零越界风险）**：向下取到 4 的倍数再搬，用 `Gather` 的 `srcBaseAddr` 把窗口推回去（本包 L2400–L2410）：

```cpp
const int64_t qb4  = qb & ~(int64_t)3;
const int32_t qpad = (int32_t)(qb - qb4);                        // 0..3
const int32_t qn8  = (qn + 7) & ~7;
const int32_t qf8  = (int32_t)((((qn + qpad) * DD) + 7) & ~7);   // ≥ (qn+qpad)·DD，且 8 的倍数
DataCopy(raw, gy[(uint32_t)(qb4 * DD)], (uint32_t)qf8);
Gather(qv0, raw, id8u, (uint32_t)(qpad * 8),     (uint32_t)qn8);
Gather(qv1, raw, id8u, (uint32_t)(qpad * 8 + 4), (uint32_t)qn8);
```
依据：`Gather` 的 `srcBaseAddr` 是**字节域**、只需 4 B 对齐 —— 父包 L1991–1993 的
`Gather(c1, raw, ix, 4u, nvu)` 就是这么用的，且那是**真机 8/8 Pass** 的代码（`docs/research/vector_api.md` L568–583）。

### 门自证：`build/v1841_full_trap.py`

原来那道门（`build/v1840_align.py`，冻结不改）只拦 `GatherMask`/`Gather` 的 `dst`，正是上面三处全漏的原因。
本包另写一道**全指令**陷阱门（`build/v1841_full_trap.py`，约 600 行，自包含）：在 `using namespace AscendC;`
之后用同名函数式宏把 `Adds/Muls/Maxs/Mins/Add/Mul/Sub/Duplicate/CompareScalar/Gather/GatherMask/DataCopy(×3)`
全部接管，逐次检查 `dst` 基址 `%32`、按 **`round_up_8(calCount)`**（32 B 落盘粒度）算的写区间是否出张量、
`Gather` 的 `srcBaseAddr`/每个元素偏移 `%4`、GM 源指针相对 `a.x`/`a.y` 基址的字节偏移 `%32`。
违规就 `printf` + `exit(3)`；`TRAP_JUNK=1` 还会把 `[calCount, round_up_8)` 用 `0` 脏化 ——
这样"32 B 粒度写尾巴"的**语义后果**也能被测出来（不只是对齐检查）。

**先在 v1840 上证明门能抓到（否则"v1841 零 TRAP"等于零证据）**，三条都是真读数：

| 自证 | 掩码 | v1840 读数 | 说明 |
|---|---|---|---|
| A1 | `0x7F`（全开） | `TRAP Adds.dst 110788 0 0`（`110788 % 32 == 4`） | 必死点①：恒等表倍长从 `L=1` 起 |
| A2 | `0x7E`（掩掉 Adds 族） | `TRAP Duplicate.dst 16580 0 0`（`%32 == 4`） | 必死点②：`Duplicate(Ax[n])`，`n=4097` ⇒ 张量内偏 16 388 B |
| A3 | `0x40`（只留 DC） | `TRAP DC.gm 80 24 0`（`%32 == 16`） | 第④处：`qb = qs0 = 10` ⇒ `10·2·4 = 80 B` |

> ⚠️ A3 差点变成假证据，记在这里防止再犯：第一版把偏移算成 `((uintptr_t)p - (uintptr_t)base) * sizeof(T)`，
> `uintptr_t` 相减**本来就是字节数**，再乘 4 等于把判据放宽 4 倍 —— `3120 B (%32 == 16)` 乘 4 变成 `12480 (%32 == 0)`
> ⇒ **陷阱静默失效**。修掉之后 A3 才红。

---

## 5. `n ≤ 8192` 全覆盖设计（4 张表）

### 5.1 算法

1. **循环 1**：`QCH = 1024` 点一批 `DataCopy` 进 `raw`（`QCH·DD` float），`Gather` 解交错成 `Ax`(x0) / `Bx`(x1)，
   同时标量采 256 个点出 x 的 bbox（再外扩 1.04×）。
2. **循环 2**：向量链算桶号（7 条 op，与标量 `RadiusBinSlotX` **逐条同形**、常数不折叠 ⇒ 同桶），
   `CompareScalar` + `GatherMask` 数出每个 `(块, 桶)` 的计数，进 `prf[nch][NB1]`（`nch ≤ NCHMAX = 8`，`NB1 = 24`）。
3. **循环 3**：纯标量前缀，段起点 = 之前所有段长 `round_up8` 之和；`bas[0..NB1]` 就是"桶 → 排序数组下标"。
4. **循环 4**：**只压 `Sid` 一面** —— 每 `(块, 桶)` 一次 `CompareScalar` + 一次 `GatherMask`，
   把 `idc[i] = 4·(st+i)`（真·字节偏移）压实进 `Sid[dp]`；`GatherMask` 的 32 B 粒度写会把
   `[sv, round_up_8(sv))` 覆盖成垃圾 ⇒ **标量刷回哨兵 `4·n`**（≤7 次/段），再 `PIPE_ALL`。
5. **循环 5**：**两趟物化**。`Sid` 里全是 `4·点号` ⇒ 一次 `Gather` 就是一把"按桶排好序的 x0 / x1 平面"：
   `Gather(Sx0[s2], Ax, Sidu[s2], 0u, cl)` 一趟、`Gather(Sx1[s2], Bx, …)` 一趟，中间 `PipeBarrier<PIPE_V>()`
   （第二趟写 `Ax`、第一趟读 `Ax`，WAR 必须严格隔离）。
6. **查询侧**：每查询两次标量读定窗 `[bas[bLo], bas[bHi+1])`（桶号单调 + 两侧同形 ⇒ 窗口是命中集的**超集**），
   窗口内按 `QCH` 切块跑基线原样 7 条 op（`Adds/Mul/Adds/Mul/Add/CompareScalar/GatherMask`），
   命中 id 由 `Sid` 的 `vo >> 2` 还原。**关键：`Sid` 存的是 `4·点号`（字节偏移）⇒ 同一个张量既是
   `Gather` 的索引表又是命中 id 的来源，不需要第二张 id 表。**

### 5.2 为什么是 4 张表（容量账，`188u * 1024u` 闸 = 192 512 B）

| n | nch | nmem | 4 张表 ubEnd | 5 张表 ubEnd |
|---|---|---|---|---|
| 4 096 | 4 | 4 928 | 112 704 | 132 416 |
| 4 097 | 5 | 5 120 | 115 776 | 136 256 |
| 6 144 | 6 | 7 296 | 150 592 | 179 776 |
| 7 168 | 7 | 8 512 | 170 048 | **204 096** ✗ |
| **8 192** | 8 | 9 664 | **188 480** ✓（余 4 032 B） | 227 136 ✗ |

`nmem = ((n + 63 + 7·NB1·nch + 64 + 63) / 64) * 64`（`63` = 末块幻影 lane，`7` = 每段最多补 7，`64` = 物化窗口的 32 B 尾量）。
**5 张表的最大 `n = 6 569`**（扫出来的）⇒ 用 5 张表就覆盖不到判题 c6 的 `n ∈ (6 569, 8 192)` 那一截（≈20% 的量程）。
⇒ `Sx1` 直接借 `Ax` 的地址（`LocalTensor<float> Sx1 = Ax;`，本包 L2196）：物化完 `Sx0` 之后 `Ax` 即死
（点平面从此只由 `Sid` 服务），零成本换回一整张 `nmem` 表。
**投毒纪律**：`Duplicate(Ax/Bx, POISON, nmem)` 在循环 1 之前；`Sx0` 整面投毒（L2337，只兜底 `[mlen, nmem)`）；
**绝不能给 `Sx1` 投毒** —— 它与 `Ax` 同址，投毒会把点平面一起毁掉（`[0, mlen)` 由两趟物化全覆盖，不需要）。

### 5.3 32 B 不变式（为什么这套布局恒合法）

- 所有 UB 面都按 **64 B** 对齐起头（L2166–L2181 每步 `(cur + 63) & ~63`）⇒ 基址恒 32 B 对齐；
- 每个**段起点** `bas[b]` 都是 8 的倍数（段长按 `round_up8` 累加）⇒ `Sx0[off]/Sx1[off]/Sid[off]` 的字节偏移恒 32 B 对齐；
- 循环 1 / 循环 2 / 循环 4 的块起点 `st` 恒为 `QCH = 1024` 的倍数 ⇒ `Ax[st]`/`Bx[st]`/`kf` 的基址恒 32 B 对齐；
- 末块幻影 lane 全部是 `POISON = 1e30f` ⇒ 距离平方溢出成 `inf` ⇒ 永不命中；`Mins` 把它夹到末桶 `NB1−1`；
  `Sid` 的哨兵 `4·n` 指向被投毒的 `Ax[n]/Bx[n]`（`n < nmem` 恒成立）；
- `al = round_up64(len)` 保证每次触碰的上界 `st + al − 1 ≤ n + 62 < nmem`。

### 5.4 语义等价的三个理由（本地 12 例逐字节已验）

1. **窗口是超集**：桶号对 `x0` 单调（`invw > 0`），`[bLo, bHi]` 覆盖所有可能命中的桶；`rr = r·1.000001` 留端点余量。
2. **扫描序 = id 升序**：题面 first-K 是"扫描序前 K 个"，而扫描序就是 id 升序 ⇒ 取**命中集里 K 个最小 id**
   并升序输出，与基线逐位相同。桶间访问顺序会打乱 id 序（桶 3 里可能同时有 id 5 和 4000）
   ⇒ 必须用 `best[KMAX]` 插入排序（L2427–L2455），**不能**用"先来先占"。
3. **`ignSame` 在原处**：`if (a.ignSame && id == qi) continue;`（L2449），`qi = qb + q` 是**全局**查询号
   （题面 L279 钉死是全局号，不是批内偏移）。

---

## 6. 门禁读数（全部本地，`[LOCAL]`）

| 门 | 命令 | 读数 |
|---|---|---|
| 全指令 32 B 陷阱门 | `python -X utf8 -B build\v1841_full_trap.py` | **PASS**：门自证 3/3（A1 `Adds.dst %32==4` / A2 `Duplicate.dst %32==4` / A3 `DC.gm %32==16`）+ 12 个 `n` 全覆盖：**零 TRAP**、**逐字节同父包**、**40/40 核 ok**、**Σnq == m** |
| 向量用例 | `python -X utf8 -B build\_suite_vec.py v1841-c6bin4` | **PASS** 29/29 |
| cells 用例 | `python -X utf8 -B build\_suite_cells.py v1841-c6bin4` | **PASS** 8/8 |
| seg 用例 | `python -X utf8 -B build\_suite_seg.py v1841-c6bin4` | **PASS** 13/13 |
| `bn=40` 逐字节 | `python -X utf8 -B build\v1032_pc.py v1841-c6bin4 40` | **PASS** 8/8 |
| 预提交自检 | `python -X utf8 -B build\_prefire_check.py ops\radius\v1841-c6bin4 --parent=ops\radius\v1791-small-direct-gm` | **0 err / 8 warn**（见下） |
| 编码 | `\r\n` 处数 / 全文件 `(float)(<无符号表达式>)` 扫描 | 4 个源文件 `\r\n` = **0**；无违禁强转 |

`bn=40` 那张表的逐例读数（判题拓扑 40 块，`m·bid/bn` 真的会给出 `qpad ≠ 0`，`m=400, bn=40` ⇒ `qs0 = 10·bid`）：

```
用例                            n     k   v1841/父包 陷阱+脏尾     陷阱无脏尾      ok/40   Σnq/m
n0256-m300-k16              256    16   OK       OK        OK         40/40   ok 300/300
n0256-m300-k64-ign          256    64   OK       OK        OK         40/40   ok 300/300
n1025-m400-k16             1025    16   OK       OK        OK         40/40   ok 400/400
n4097-m400-k16             4097    16   OK       OK        OK         40/40   ok 400/400
n4097-m400-k16-tail        4097    16   OK       OK        OK         40/40   ok 400/400
n4608-m500-k32             4608    32   OK       OK        OK         40/40   ok 500/500
n5000-m409-k64-ign         5000    64   OK       OK        OK         40/40   ok 409/409
n6144-m400-k16-dense       6144    16   OK       OK        OK         40/40   ok 400/400
n7500-m380-k24             7500    24   OK       OK        OK         40/40   ok 380/380
n8191-m400-k16             8191    16   OK       OK        OK         40/40   ok 400/400
n8192-m400-k16-dense       8192    16   OK       OK        OK         40/40   ok 400/400
n8192-m409-k63-ign         8192    63   OK       OK        OK         40/40   ok 409/409
```

"陷阱+脏尾"= 陷阱开着且把 32 B 写尾巴脏化成 0（比真机更狠，因为它**改数据**）；"陷阱无脏尾"= 只查对齐。
两列都与父包逐字节相同 ⇒ ① 没有非对齐写；② 每个被 32 B 粒度污染的尾槽都被显式处理过（不会被读成命中）。

**8 条 warn 的解释（不是隐患）**：`B2 新增 flag MTE2_V(0)/V_S(0)` —— 父包里这两个 id 也在用
（`SetFlag<HardEvent::MTE2_V>(0)` 7 次、`<V_S>(0)` 2 次），本包每次都是 `SetFlag` 紧接 `WaitFlag`（成对、不留悬挂），
且都在 `RadiusC6Bin` 这一个新的函数作用域里 ⇒ 编号不冲突。预检脚本只比"差分窗口内是否出现过"，所以报成新增。

---

## 7. 预期增益 + 预登记判据（**全部 `[UNVERIFIED]`**）

**我不给 c6 的 µs 预期。** 理由：① v1840 那发 c6 是 `Runtime Error`，**一个时间数据点都没有**；
② 父包 v1791 的 c6 读数不在本次会话上下文里；③ `tbest` 是跑步机（§2 第 3 条）。
凡是"本包 c6 会到 X µs / 值 +Y 均分"的说法，都必须由**发炮后的同日逐格读数**给出，不许事先编。

**结构性预期（可核，模型账，`[UNVERIFIED]`）**：
- 相对 v1840：落位从"压三面"（`Sid`+`Sx0`+`Sx1`，每 `(块,桶)` 3 次 `CompareScalar` + 3 次 `GatherMask`）
  降到"只压 `Sid`"⇒ **每核省 `2·nch·NB1` 条 op**（`n = 8192` ⇒ 384 条；`n = 4097` ⇒ 240 条）。
- 代价：两趟物化 `Gather`，各 `mlen ≈ nmem` lane（`n = 8192` ⇒ 9 664 lane）⇒ 量级 ~10 µs（模型值，`[UNVERIFIED]`）。
- 相对 v1791（同一格走 `RadiusGridScan`）：本臂把"点平面在 UB 里按桶重排一次"的固定成本
  摊到 `nq` 次查询上，每查询只剩窗口内 7 条 op + 2 次标量读窗 ⇒ 收益正比于 `n/1024` 与命中稀疏度，
  **在 `h ≪ k` 的稀疏档最大、在稠密档最小**。⚠️ AGENTS §4(d-2)：`build/v1032_pc.py` 的 `cells-c4like-dense64`
  **名实不符**（`half=4` ⇒ 超稠密档），拿它当"判题密度"会得反向结论。

### 预登记判据（发炮后按这张表判，不许事后改口）

| 结果 | 判定 |
|---|---|
| c6 **Pass** 且 8/8 都有读数、c6 µs ≤ 同日 v1791 基线 | **机制成立** ⇒ 保留，并把 `n ≤ 8192` 上界当作已验事实 |
| c6 **Pass** 但比同日基线慢 > 5% | **负结果** ⇒ 两趟物化的固定成本吃掉了落位节省，本线关（不许"分数没跌就留着"） |
| c6 仍 **Runtime Error** | 三处修复**不完整** ⇒ 用 `build/v1841_full_trap.py` 的掩码法逐族排除，找第 4 处 |
| c6 **Wrong Answer** | 语义不等价 ⇒ 12 例逐字节相同**不足以**证明等价，先查 `best[]` 的 first-K、`ignSame` 的 `qi`、桶边界 |
| 其它 7 格任何一格掉了 > 噪声（c1/c7/c8 ±0.05、c2 ±0.18、c4/c5 ±0.5 µs） | 说明新增代码产生了**体积/布局税**（§5 第 5 条）⇒ 用 `-DV1841_BIN_OFF=1` 的同码 A/B 定位 |

---

## 8. 已知风险与边界（老实说）

1. **只覆盖 c6 形状**（`!seg ∧ bx==1 ∧ by==1 ∧ 256 ≤ n ≤ 8192 ∧ 1 ≤ k ≤ 64 ∧ r > 0 ∧ DD==2 ∧ !FP16`）。
   判题 8 格里按 §0.3 的普查只有 c6 命中；其余 7 格**一字不改**地走父包原路。
2. **臂外零覆盖不等于臂内零 bug**：本地 `bn=1` 的六道门对"每核工作量/分区/核数"类分支零覆盖（AGENTS ⑳）
   ⇒ 本包自己补了 `bn=40` 的 12 例（§6），并且用 `g_ab_ok`/`Σnq == m` 证明**每个核都真的进了臂**
   （不是"有人在替你算"）。
3. **hostsim 不是真机**：本地陷阱门补的只是"32 B 写粒度 + 基址对齐"这一条真机语义（AGENTS §4.1 的盲点），
   **仍不补**：`unsigned ↔ 浮点` 禁令（已人工扫过，无违禁）、`PipeBarrier` 时序、DMA 与向量引擎的真实交叠、
   以及 `ACL error 507015` 的其它成因（越界）。⇒ **本地全绿只证语义。**
4. **`Sid` 的一个张量两用**（索引表 + id 来源）依赖 `vo >> 2`（存 `4·点号`）。`n ≤ 8192` 时 `4·n ≤ 32 768`，
   `int32` 装得下；**`n` 一旦放开到 8192 以上，这个编码仍安全（`n < 2^29`），但 UB 装不下 4 张 `nmem` 表** ⇒
   上界是容量，不是编码。
5. **`QCAP = 1016`**：`Gather` 一次最多读 `qpad + qn8 ≤ 3 + 1016 = 1019 < 1024`，保证不越过 `raw` 的 2048 float。
6. **`NCHMAX = 8`** 与 `nmem > 16384` 两道闸是兜底：`n ≤ 8192` 时 `nch ≤ 8`、`nmem ≤ 9 664` 恒成立，
   但改了常数忘了改闸会让真机越界 ⇒ 两道闸都留着（不过就 `return false` 回基线）。
7. **`mt` 未验的一致点**：`RadiusBinSlotX` 与向量链用 `+8388608.0f / -8388608.0f` 做 round-half-even，
   两者**逐条同形**、常数未折叠，但编译器若把标量侧折叠成 `rintf` 语义不同的指令，桶号就会分叉 ⇒
   这一条**只能由真机证**（本地 TUs 用同一个 `-O2`，风险低但非零）。反证条件：c6 WA 且差异集中在桶边界点。

---

## 9. 复现命令

```powershell
# 生成包（可逆性自检：两段插入各删一次必须逐字节回到父包）
python -X utf8 -B build\v1841_mk.py
python -X utf8 -B build\v1841_mk.py --check

# 全指令 32 B 陷阱门（先证门能抓到 v1840 的三处，再证 v1841 零 TRAP + 12 例逐字节同父包 + bn=40 覆盖）
python -X utf8 -B build\v1841_full_trap.py

# 六道常规门
python -X utf8 -B build\_suite_vec.py    v1841-c6bin4
python -X utf8 -B build\_suite_cells.py  v1841-c6bin4
python -X utf8 -B build\_suite_seg.py    v1841-c6bin4
python -X utf8 -B build\v1032_pc.py      v1841-c6bin4 40
python -X utf8 -B build\_prefire_check.py ops\radius\v1841-c6bin4 --parent=ops\radius\v1791-small-direct-gm
```

**本包没有提交过平台**，也没有做任何 `git` 写操作；`v1791-small-direct-gm` / `v1840-c6bin3` 与 `build/` 里既有脚本一个字节都没改。
