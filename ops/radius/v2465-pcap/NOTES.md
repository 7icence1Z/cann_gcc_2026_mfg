# v2465-pcap —— `pcap` 抬不动的算术证明 + 一道顶的零收益实测（**本地已判：不发**）

> 血统包：`v2335-us4-fma`（`op_host/radius.cpp` md5 `3A9117F4CBEC71B55C9DC38203ABCD38`、
> `op_kernel/radius_tiling.h` md5 `1036A15004028CF2B3069319C56A7618`、
> `op_kernel/tiling_key_radius.h` md5 `AFADA4AE46BF3485043760DD0BD40BDE`，三份与本包**逐字节相同**）
> 唯一改动文件：`op_kernel/radius.cpp`（父包 md5 `6C4387B2B496C7750AF718932CE9B9D9`，340 492 B）
> 本包：341 415 B / 6 111 行　｜　4 文件合计 **369 208 B**（< 390 000）　｜　`workspace` 未动（= 0）
> 交付性质：**已建、已过 34/34、计数证明为零收益 ⇒ 申请不发**。sid：未发。

---

## 1. 派工原文与唯一变量

lead 的指令（2026-11-28）：「**你唯一被授权的动作：抬 `pcap`**（4096 → UB 允许的最大值，先试 8192，
再试 16 384）。同时**放开 `L5141` 的 `TbB > 16` 封顶**（若它成为新瓶颈）。唯一变量 = `pcap`；
`as`、`al`、`NBB`、`Tb`、`RadiusGridScan` 一律不碰。」

## 2. 为什么 `pcap` 一个 lane 都抬不动（这是本包的核心结论）

`RadiusCsrUB<DD>` 的行内偏移（`radius.cpp` L3624–3674）决定了 `pcap` 的单价：

```cpp
static constexpr int pcap = (DD == 2) ? 4096 : 2048;   // 候选池 lane 上限（也是对比批的 lane 预算）
static constexpr int oPX = 9 * ccap * 4;
static constexpr int oPY = oPX + pcap * 4;
static constexpr int oPZ = oPY + pcap * 4;
static constexpr int oPJ = oPZ + pcap * 4;
static constexpr int oDD = oPJ + pcap * 4;
static constexpr int oTM = oDD + pcap * 4;
static constexpr int oMK = oTM + pcap * 4;      // 掩码，mskB = 512 B 固定
static constexpr int oHT = oMK + mskB;
...
LocalTensor<int32_t> hits {TPosition::VECCALC, oHT, pcap};
```

⇒ **七块张量按 `pcap` 计费**：`ppx`、`ppy`、`ppz`、`ppj`、`dd`、`tmp`、`hits`，各 `pcap × 4 B`
⇒ **每 +1 024 lane = +28 672 B**（另加掩码 +128 B）。

实测上界（同文件 `static_assert`，逐条可复查）：

| 档 | `ubEnd` | 尾坡道 `ubEndR` | 自限线 | **剩余** |
|---|---|---|---|---|
| `DD == 2`（c4） | `188 928`（`static_assert` L3717） | **`190 976`**（L3674） | `192 512`（= 188×1024，L3719） | **1 536 B** |
| `DD == 3`（c5） | **`191 520`**（L3666 实算） | = `ubEnd` | `192 512` | **992 B** |

⇒ **`pcap` 4096 → 8192 需要 +28 800 B，可用 1 536 B；4096 → 4 352（+256 lane）也要 +7 168 B。
一个 lane 都加不上。** 这与 lead 引用的「188 KB 现用 166 016 B ⇒ 余 22 KB」不符 —— **166 016 不是
`RadiusGlobalCSR` 的峰值**，本臂的峰值是 `190 976`（D=2）/ `191 520`（D=3）。

⇒ 「`pcap` 是 UB 预算量、不是机器上限」这半句**成立**，但**预算已经用尽了**，不是可调余量。

## 3. 唯一可做的动作：去掉 `TbB > 16` 硬顶（零 UB 成本）

`TbB = pcap / as` 本身已保证 `w = nb·as ≤ pcap` ⇒ `u.dd`/`u.tmp`（各 `pcap` float）与
`u.msk`（`mskB = pcap/8` 字节）**由同一式兜住**，那道 16 是纯保守钳位。改动（唯一变量）：

```cpp
-  if (TbB > 16) { TbB = 16; }   // [v2091 · QBT] 4 → 16：`as=256` 时刚好填满 pcap=4096
+  if (TbB > 32) { TbB = 32; }   // 32*as <= pcap 恒成立；兜两个栈上数组的上界
```
两处**必要性**放大（不是新变量，是被上面一行牵动的越界保护）：
`int32_t pLane[16]` → `[32]`（L5183，`ignore_same_index` 罚链按 `ts < nb` 索引）、
`uint64_t nhv[16]` → `[32]`（L5232，QBT 压实按 `tq < nb` 索引）。**不改则判题 `nb > 16` 时栈越界。**

## 4. 实测：这道顶**不是**瓶颈，放开后计数逐位不变

用 `build/kthhit_census.py`（新建脚本，往套件的 `DECL/INJ/DUMP` 上追加计数，注入点
`const int32_t w = nb * as;` 之后）在判题形状上跑父包与本包，**两次输出逐位相同**：

```
case                     bn   res   sort32 spcal  spok   poolg  qsarm  csrok  csrno  nbn    nbsum  nbmax  nb8    nb1    asmax  wmax
c4judge-n15350-m7585     b40  PASS  1158   1038   1038   1038   0      40     0      1055   7585   16     454    14     192    3072   ← 父包
c4judge-n15350-m7585     b40  PASS  1158   1038   1038   1038   0      40     0      1055   7585   16     454    14     192    3072   ← 本包
```

**`nbmax / nb8 / nbn / nbsum / asmax / wmax` 六个量一个都没动。** 原因从公式即可读出：

```
nb = min(qm - q, TbB, rowBo)      // L5146-5149
qm = min(qn - qp, qblk = 128)     // L5106
```
`RadiusGlobalCSR` **每格调用一次**（`spcal = 1 038 ≈ 26 池/核 × 40 核`），`qn` = **该格的查询数**。
c4 判题形状每池平均 **7.19 条**、最大 **16 条** ⇒ **`nb` 被 `qm ≤ 16` 夹住，与 `TbB`/`pcap` 无关**
（`TbB = 4096/192 = 21 > 16`，本来就没生效）。

⇒ **lead 的「对的价格由容量钳制」判断在源头被证伪**：容量（`pcap`）既抬不动（§2）、
也不是钳制者（§4）。真正的钳制量是**每格查询数 `qm`（≤ 16）**，它的上游是**格划分**
（每核 ~26 格 × ~7.3 查询），不是任何 UB 预算。

## 5. 预登记 vs 实测（照 lead 的表填）

| 档 | 判据 | 实测 |
|---|---|---|
| 兑现 | `c4 ≤ 340 µs` | **不发炮**：本地计数证明机制触发次数 = **0**（`nb` 一个都没变） |
| 强兑现 | `c4 ≤ 250 µs` | 同上 |
| 反证 | `c4 ≥ 410 µs` 或变化 ≤ 2 % ⇒ 本族关闭、写一页 | **反证触发**（比 ≤2 % 更强：计数逐位相同） |
| 伴生 | c5 同向 | c5 的 `TbB = 2048/1 792 = 1` ⇒ 连批都没有；且 `m = 1 515` 时 `csrno = 40`（全拒，落 `RadiusGridScan`） |
| 硬门 | 8/8、`precision_ratio ≥ 1`、< 390 000 B、`workspace` = 0、CRLF 0 | 本地可证部分：**34/34 PASS**、**369 208 B**、`workspace` 未动、CRLF 0 / 裸 CR 0 / BOM 无 / U+FFFD 0 / 控制字符 0 |

**⇒ 本包按 AGENTS §9-⑨「一次 WA/RE 不是时间数据点」同理：机制触发次数为 0 的包不是时间数据点。
申请不发；若 lead 仍要发，它的预登记只能写成「预期 c4 变化 < 0.5 %、反证 ≥ 410 µs」，那不该占一发额度。**

## 6. 这一族真正的缺口在哪（给下一炮用，不是本包）

`nb ≤ qm` ⇒ 想抬批宽只能**合并格**（每池装更多查询）。两个已量的约束：
1. **`al`（池点数）随格变粗而长**，`TbB = pcap/al` 反向变小 ⇒ 合并格会同时抬 `nb` 与压 `TbB`，
   净效果取决于 `pcap/al` 与 `qm` 谁先到顶；c4 现 `al = 192` ⇒ `TbB = 21`，`qm_max = 16` ⇒ **若合并到
   `qm = 21` 两侧刚好相等**，再粗就被 `TbB` 反钳。
2. `v735-qcells-ncby-n`（格数按 `n` 自适配 40/80）已在同一条轴上取过最优点 ⇒ **本族与它是同一个旋钮**，
   不是新方向。

## 7. 盲点（本地门禁覆盖不到的）

1. 本地为 **g++ 伪并发**（40 核文本循环）⇒ 只证语义与计数，**不证时间**；`bn=1` 时 `csr=0`，
   本臂在常设五门里**零覆盖**（AGENTS §9-⑳）。
2. 本地 shim 不建模：`o0` 32 B 写粒度、AICore 禁 `unsigned↔浮点`、`tiling_key_*` 宏的编译性、
   UB 越界的真机行为。`pLane[32]`/`nhv[32]` 的栈放大只在真机上有意义。
3. `ubEnd` 是**本文件的自限**（192 512），真机 UB 是否 196 608 B 未核 ⇒ §2 的「剩余 1 536 B」是
   保守结论；但即使按 196 608 算，余量也只有 5 632 B，仍不足 +1 024 lane 的 28 800 B。
