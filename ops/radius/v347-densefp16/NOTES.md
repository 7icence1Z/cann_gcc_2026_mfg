<!-- C7-BANNER v1 -->
> # 🔴 读前必读（2026-11-20 05:55 更正 —— 本文件正文里的「靶 c3」一律按「靶 c7」读）
>
> **① 靶位更正（第 147 炮真机钉死）**：`c3` / `c4` / `c5` / `c6` 四格走的是 **fp32 网格臂**
> （147 炮：用例 1/2 走标量臂全 `Pass`、**用例 3 崩在网格内层** ⇒ c3 进的就是网格路）。
> ⇒ **fp16 臂的格是 `c7`（59.044 µs / 8.31×）**，`c3`（2042.967 µs / 37.98×）与本包**无关**，
> 由 `v342-densenb2048` 那条线（g5）负责。本文件正文 §4 的「主靶 c3」表、§5 的「≥1900 µs 门限未命中」
> 判读口径、§11 的「c3 应从 2042.967 往 600 µs 走」全部**按 c7 读**：c7 的兑现线是 **≤ 50 µs**，
> 变慢 > 15 % 即回滚。**给本包记 c3 的账一律作废。**
>
> **② 第 147 炮 = `ACL error 507035`（vector core exception）的归因与包线**：
> `v332`（第 140/144 炮 8/8）用的是 `NB = 2048`，其 `Gather` 字节偏移上限 = `(NB-1)*DD*4 = 24564 B`（DD=3）
> ⇒ 把它当**已证包线**。抬块宽前先算这张表：
>
> | 包 | 稠密块宽 NB（DD=2 / DD=3） | `Gather` 偏移上限 | UB 峰值 DD=2 / DD=3 | 判定 |
> |---|---|---|---|---|
> | `v332`（8/8 基准） | 2048 / 2048 | 16376 / **24564 B** | 74176 / 92480 B | ✅ 已证 |
> | `v340`（147 炮，炸） | 4864 / 3840 | 38904 / **46068 B** | 164608 / 164352 B | ❌ 超包线 87 % |
> | `v347-densefp16` | 4096 / 2944 | 32760 / **35316 B** | fp16 156352 / 146112 B；fp32 164608 / 164352 B | ❌ **超包线，禁发** |
> | `v348-densefp16nb2048` | 2048 / 2048 | 16376 / **24564 B** | fp16 82368 / 104768 B；fp32 74176 / 92480 B | ✅ 在包线上 |
> | `v346-gridfp16`（本包） | 2048 / 2048 | 16376 / **24564 B** | fp16 100288 / 120352 B | ✅ 在包线上 |
> | `v342-densenb2048` | 2048 / 2048 | 16376 / 24564 B | 74176 / 92480 B | ✅ 在包线上（148 炮） |
>
> **③ 本包的体位**：**冻结，禁发**：kernel md5 `6E676D13…` 一字不动（dtype 合法性已由 147 炮编译过背书），
> 但块宽 4096/2944 ⇒ `Gather` 偏移 32760 / **35316 B**，**超出已证包线 24564 B**，与 v340 同一条死因。
> 本包的唯一价值 = **147 炮的 `CMPMODE::GT` 真机背书的载体**（`cmp340.py`：与 g5 修好的 v340 逐行比对，
> `CreateVecIndex` 2/2、`GatherMask` 3/3、`CompareScalar` 3/3、`Gather` 3/3 **逐字节相同**，2 条 `GT` 同形）。
>
> **④ 仪器纪律（今晚新增）**：`pre_submit.py` 对**向量段无感** —— `#define RADIUS_HAVE_VEC 1` 在
> `[CORE-BEGIN]` 之前 ⇒ hostsim 的 TU 里没有这个宏 ⇒ 整段向量代码被预处理掉，**连语法错误都查不出来**。
> 实测：`v348` 曾有一版写着 `enum { NB = 2048; }`（大括号里多一个分号）⇒ 门禁 **PASS**，
> 是 `denseH.py`（真编译整份 core）报的 `error: expected declaration before '}'`。
> ⇒ 本包的任何改动，**门禁 PASS 之后必须再过一遍真编译**（`denseH.py` 或 `opinv2.py` 同款 TU）。
> 另：`build/research/2dtile/opinv2.py` 是**剥注释**的逐函数 API 统计器，凡"某函数里 `CMPMODE::GT = 0`"
> 这类断言都必须用它复算（注释里大量出现 API 名，不剥注释会数出假阳性）。

# v347-densefp16 —— fp16 稠密扫（每块一次载入 + 5 趟向量 + 零标量复核）

> **一句话**：把 `v340-gridgm` 的**稠密扫/网格扫**里「每块只载入一次 → 5 趟向量 → `CompareScalar`+`GatherMask` 零标量复核」这条流水
> 搬到 **fp16 臂**上：`DataCopy` 按 half 搬（32 B = 16 个 half），块内**一次 `Cast(CAST_NONE)`** 铺成 fp32 平面，
> 之后 `Adds/Mul/Adds/Mul/Add` + `CompareScalar` + `GatherMask` **与 fp32 版逐字节同口径**。
> 本包只替换「载入 + 平面拆分」这一层；探针、清位、写下标这些**防御**全部原样照抄基底。

| 项 | 值 |
|---|---|
| 基底 | `ops/radius/v340-gridgm`（kernel `93371` B，md5 `B5AAF42F07000CB918CFB23A5BD4D158`） |
| 本包 kernel | **109544 B，md5 `6E676D13870C588BC1A0FDAFAA48C172`，1887 行，crlf 0** |
| 新增 | `RadiusDenseScanHalf`（`struct GrdChunkH<DD>` + `constexpr int64_t DENSEH_NB = 1024`） |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | **与基底逐字节相同**（md5 见 §8） |
| 伪 UB 峰值（按源码算术核算） | DD=2 **139968 B（71.2 %）** / DD=3 **134336 B（68.3 %）**（预算 196608 B） |
| 本地对拍 | 24 条 fp16 用例 × 2 组对照，**反例 0**（LSB 位序 / MSB 位序 / 强制逃生口 三种跑法全绿） |
| 是否发过炮 | **没有**（本包只到门禁，未发射） |

---

## 1. 先说清楚仪器边界：**hostsim 门禁对本包是盲的**

**`op_kernel/radius.cpp` 的 `#define RADIUS_HAVE_VEC 1` 位于 `[CORE-BEGIN]` 之前，而 `tools/radius_hostsim.py`
的 `extract_core()` 只抽取 `[CORE-BEGIN]..[CORE-END]` 之间的原文 ⇒ 整个向量段（含本包新函数）在 hostsim 里被预处理掉
⇒ `pre_submit.py` 的 S4/S6 对本包改动没有任何裁决力。**

实测复核（python -B -c "import radius_hostsim as H; H.extract_core(...)"）：抽出的正文里
有 #ifdef RADIUS_HAVE_VEC 但**没有 #define**（那句在 [CORE-BEGIN] 之前）⇒ 整段向量代码在 hostsim 里被预处理掉，
连基底的 RadiusVecGateScanHalf 一起消失 ⇒ **hostsim 只跑标量臂**。门禁两包实测读数也因此与没有改动逐字相同：
S6 仍是 wrap-attr-global-scan-beyondclamp、S4 仍是 64/519。

所以本包自带一个**伪 UB 整文件对拍**仪器（沿用 v338 `segm.py` 的思路，改成"整文件 + 四列"）：

```bash
python -B build/research/2dtile/denseH.py          # 主矩阵（LSB 位序，桩默认）
python -B build/research/2dtile/denseH.py --msb    # 同一矩阵，掩码位序翻成 MSB-first（测 31 位清位的两支）
python -B build/research/2dtile/denseH.py --bail   # 在真活开始前钉 return false，验逃生口与基线逐字节相同
```

**反例合计 = 0**（三种跑法各 0）。日志：
`build/research/2dtile/denseH_lsb.log` / `denseH_msb.log` / `denseH_bail.log`。

对拍口径（四列，都是**整文件**编译：`extract_core` + 桩 + 驱动）：

| 列 | 包 | 角色 |
|---|---|---|
| col0 | `ops/radius/v347-densefp16` | fp16 稠密扫（被测） |
| col1 | `ops/radius/v340-gridgm` | 同输入的 fp16 门控全扫臂（= 本包逃生后走的那条路，witness） |
| col2 | `ops/radius/v346-gridfp16` | fp16 网格扫 |
| col3 | `ops/radius/v344-seggm-grid` | col2 的 witness |

- col0 vs col1、col2 vs col3 都要求输出**逐字节相同**（比的是 `m*K*2` 个 int64，与整包其它语义无关）；
- 编译带 **`-ffp-contract=off`**，与 AIV 不融合 FMA 的语义对齐（否则 g++ 会合成 FMA 制造假分岔）；
- **"新路真的跑过"的硬证据**：桩内三个只读计数器 —— `cmp`（`CompareScalar` 调用数）、`gmsk`（`GatherMask` 调用数）、
  `dc`（GM→UB 元素数）。两个 witness 的 `cmp/gmsk` **恒为 0**（门控臂不用这两个原语），
  所以被测列的 `cmp>0` 就是"新函数确实执行了"的证据；网格列不用 `CompareScalar`，改用 `dc` 与 witness 的差异来证。

---

## 2. 改了什么（一处入口 + 一个镜像函数）

基线 `v340-gridgm` 的入口次序是：

```
RadiusRunRange<DD, FP16>
  ├─ fp32 网格门  → RadiusGridScan          （原样保留）
  ├─ fp16 门      → RadiusVecGateScanHalf<DD>   （原样保留，作为逃生口）
  └─ 标量臂
```

本包只把 **fp16 门**改成"先试新函数，失败再退回门控臂"：

```cpp
// [v347] fp16 臂：把 fp32 侧的"每块载入一次 + 5 趟向量"搬到 fp16
if (FP16 && !a.seg && a.n >= 1024) {
    if (RadiusDenseScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
}
if (FP16 && !a.seg && a.n >= 256) { RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); return; }
```

**新增函数 `RadiusDenseScanHalf<DD>` = 基底 `RadiusGridScan<DD>` 的逐行镜像**，只动「载入 + 平面拆分」：

| 位置 | 基底（fp32） | 本包（fp16） |
|---|---|---|
| 块宽 | `GrdChunk<DD>::NB = 4864 / 3840`（DD=2/3） | **`GrdChunkH<DD>::NB = 4096 / 2944`**（32 B = 16 half ⇒ 改成 16 的倍数；UB 从 73.8 % 降到 71.2 %） |
| 一次载入 | `DataCopy(raw, gx[nbase*DD], nf8)`，`nf8=((valid*DD)+7)&~7`（8 个 float = 32 B） | `DataCopy(rawH, gxh[nbase*DD], nf16)`，**`nf16=((valid*DD)+15)&~15`**（16 个 half = 32 B） |
| 铺平面 | 载进来就是 fp32 平面 | **`Cast(raw, rawH, RoundMode::CAST_NONE, NB*DD)` 一次**（`f16→f32` 精确、无舍入） |
| 其余 | 指针表 / 探针 / 分块循环 / 5 趟向量 / `CompareScalar` / 31 位清位 / `GatherMask` / 写下标 / 空槽 | **逐字不动** |

`castN = NB*DD` 必然是 64 的倍数（`NB` 是 16 的倍数、`DD∈{2,3}` ⇒ `NB*DD` 是 64 的倍数），
所以一次 `Cast` 覆盖整块、不留尾巴；`NRC_GM_PLANE` 仍取 0，所以不需要 `DataCopyPad`（本桩与真机都不必）。

### 2.1 三条 `v340` 防御是**照抄**，不是重写

1. **探针 1（掩码位序 + `maskCount` 口径，v340 `L1043–1084` 原样）**：先用 4 个稀疏指纹 `{0,1,32,33}` 判 LSB-first
   （`w0 == 0x3u`）还是 MSB-first（`w0 == 0xC0000000u`），**判不出来就 `return false`**；再用第 40 个元素 + 计数 32
   复核 `maskCount` 口径（`pc != 0u` ⇒ `return false`）。本包用 `--msb` 跑法把桩切成 MSB-first，两支都被覆盖。
2. **31 位掩码清位**：`ignSame` 时按 `gLsb` 分两支清位 —— 与 fp32 版**同一段代码**，`h15`（`same=true` 且 `ign` 生效）
   在 LSB / MSB 两种桩下都与 witness 一致。
3. **写下标换算 `g = nbase + v / (DD*4)`**（v340 `L1219` 原样）：除数**仍是 `DD*4`** —— 因为 `Gather`/`GatherMask` 是从**单片 fp32 平面**里按字节表取的，`UNIT = DD*4` 不变；本包把 half 平面用 `Cast` 铺成同一张 fp32 平面，所以这张表**一个字节都不用改**。（只有当"直接从 half 平面 gather"时才需要把 `UNIT` 换成 2 字节口径 —— 本包**没有**走那条路。）

---

## 3. 门限 `1024` 的来历

- 基底 fp16 门控臂的门是 `n >= 256`（`VEC_CH = 1024` 分块，**每条查询都扫全部点**）；
- 新函数的收益来自「**每块只载入一次**、5 趟向量摊到整块」，块内点数太少就摊不薄 ⇒ 门限必须 ≥ 一个块宽量级；
- 取 **`1024`**：对 `c3`（2045.567 µs）、`c7`（59.044 µs）这两个已知 fp16 格都远超此门；
  而 `n < 1024` 的 fp16 用例**完全不受影响**（仍走基底门控臂，构造性 no-op）。
- 下探留给下一炮：**1024 → 512 → 256**（每次只动一行常量，单变量）。

---

## 4. 预登记（出手即判，写完不改）

**主靶 `c3`**（fp16 臂，第 145 炮实测 **2045.567 µs / 37.98×**）：

| 区间 | 判定 | 说明 |
|---|---|---|
| **≤ 600 µs（≥ 3.4×）** | **成功** | fp16 把 MTE2 字节数减半 + 块内摊薄兑现（参照：fp32 网格桶在 c4/c5 上拿到 5.0×） |
| 600–1400 µs（1.5×–3.4×） | 部分兑现 | 载入不再是瓶颈，剩下的是 5 趟向量 + `Cast` 的 VEC 时间 |
| **≥ 1900 µs（< 1.08×）** | **门限未命中** | 按序排查：① `c3` 的 `n < 1024`；② `c3` 其实是 `seg`（`bx>1`）；③ 新函数跑了但 `Cast`/`GatherMask` 单价高于预期 |

**副靶 `c7`**（fp16 臂，59.044 µs / 8.31×）：预登记 **≤ 50 µs 算兑现**；若变慢 **> 15 %** 按回滚处理。

**回滚规则（硬）**：`c1/c2/c4/c5/c6/c8` 任一格相对第 145 炮**变化 > 15 % ⇒ 立即回滚**并把读数报给 lead。
（本包理论上碰不到这六格：`c1/c2` 走标量 + 门控、`c4/c5/c6` 走 fp32 网格、`c8` 是小 seg；但"理论上"不算证据，必须实测。）

**归因前提**：`c3` 若落在"门限未命中"区间，**先看 `c3` 的 `n`** —— 若 `n ≤ 1024` 那是构造性 no-op，不是否定机制。

---

## 5. 伪 UB 峰值（**按源码算术核算**，不是拍脑袋）

`python -B build/research/2dtile/ubcalc.py`：它把函数体里
`const uint32_t oXXX = cur; cur = ((cur + <expr> + <A>u) & ~<M>u);` 这些行**原样抽出来**，
代入 `NB/DD/QM/NS/NC` 的编译期取值重算一遍。同一脚本也算基底：
v340 = **145152 / 148992 B**，与 v340 自己注释里的 73.8 % / 75.8 % **一字不差** ⇒ 这台小计算器口径正确。

| 包 / 函数 | DD | 块宽 NB | `ubEnd` | 占 196608 |
|---|---|---|---|---|
| **本包 `RadiusDenseScanHalf`** | 2 | 4096 | **139968 B** | **71.2 %** |
| **本包 `RadiusDenseScanHalf`** | 3 | 2944 | **134336 B** | **68.3 %** |
| v340 `RadiusGridScan`（fp32 稠密） | 2 / 3 | 4864 / 3840 | 145152 / 148992 | 73.8 / 75.8 % |
| v344 `RadiusGridScan`（fp32 网格） | 2 / 3 | 2048 | 92096 / 108064 | 46.8 / 55.0 % |

- 新增开销 = 多一张 **half 平面**（`NB*DD*2` = DD=2 的 16384 B / DD=3 的 17664 B），代价是块宽从 4864/3840 收窄到 4096/2944（基数 4864×2×4 = 38912 B ⇒ 4096×2×4 + 4096×2×2 = 49152 B，净增 10240 B，但块更窄 ⇒ 尾块粒度更细）。
- 峰值 71.2 % / 68.3 % 仍在函数自带的 `if (ubEnd > (188u * 1024u)) return false;` 之下，也远低于 196608 B 的物理上限。

---

## 6. 本地对拍矩阵（24 条 fp16 用例）

跑法 `python -B build/research/2dtile/denseH.py`。列含义：`cmp0/gmsk0` = 被测列的 `CompareScalar`/`GatherMask` 调用数
（>0 = "新路真的跑了"）；`dc0/dc2/dc1` = GM→UB **元素数**（列间差异 = 走了不同实现；相等 = 该列退回了门控臂）。
两个判定列全部 `OK`，**反例合计 0**。

```
case                     m·K    m·K/8  | col0 vs col1(稠密/witness) col2 vs col3(网格/witness) | cmp0/gmsk0 cmp2/gmsk2 dc0/dc2/dc1[=dc3?]
----------------------------------------------------------------------------------------------------------------------
h01-n256-下门限             64     8      | OK                     OK                     |      0/0           0/0      512/512/512 YES
h02-n1023-下门限            64     8      | OK                     OK                     |      0/0           0/0      2048/2048/2048 YES
h03-n1024-正好门限           64     8      | OK                     OK                     |     10/10          0/0      2048/2048/2048 YES
h04-n1025-门限+1           64     8      | OK                     OK                     |     10/10          0/0      2064/2064/2064 YES
h05-n2048-网格块界           320    40     | OK                     OK                     |     42/42          0/0      4096/4096/12288 YES
h06-n2049-网格块界+1         320    40     | OK                     OK                     |     42/42          0/0      4112/4112/12336 YES
h07-n4096-稠密块界           320    40     | OK                     OK                     |     42/42          0/0      8192/8192/24576 YES
h08-n4097-稠密块界+1         320    40     | OK                     OK                     |     82/82          0/0      8208/8208/24624 YES
h09-n8192-d3             320    40     | OK                     OK                     |    122/122         0/0      24576/24576/73728 YES
h10-n8193-d3             320    40     | OK                     OK                     |    122/122         0/0      24592/24592/73776 YES
h11-n16385-d2-m520       4160   520    | OK                     OK                     |   1724/1724        0/0      65568/65568/1077712 YES
h12-n16385-d3-m40        160    20     | OK                     OK                     |    242/242         0/0      49168/49168/147504 YES
h13-无命中                  320    40     | OK                     OK                     |     42/42          0/0      4096/4096/12288 YES
h14-同点集-ign开             320    40     | OK                     OK                     |     42/42          0/0      4096/4096/12288 YES
h15-同点集-ign数据            8192   1024   | OK                     OK                     |   1026/1026        0/0      4096/131072/131072 YES
h16-r0-整段空               128    16     | OK                     OK                     |      2/2           0/0      0/0/0 YES
h17-k1                   16     2      | OK                     OK                     |     18/18          0/0      4096/4096/4096 YES
h18-k32-d3               512    64     | OK                     OK                     |     34/34          0/0      12288/12288/12288 YES
h19-m1                   8      1      | OK                     OK                     |      3/3           0/0      4096/8192/4096 YES
h20-大r-顶满K               16384  2048   | OK                     OK                     |   2050/2050        0/0      16384/266240/262144 YES
h21-tailhit-n1025        64     8      | OK                     OK                     |     10/10          0/0      2064/2064/2064 YES
h22-tailhit-n4097-d3     64     8      | OK                     OK                     |     18/18          0/0      12304/12304/12304 YES
h23-n65537-d2            64     8      | OK                     OK                     |     34/34          0/0      40960/36864/36864 YES
h24-n2049-d3-k4-m8       32     4      | OK                     OK                     |     10/10          0/0      6160/6160/6160 YES
```

逐条要点（都能在日志里对上）：

- **门限两侧**：`h01`(n=256)、`h02`(n=1023) ⇒ `cmp0=0` 且与 witness 逐字节相同 = **构造性 no-op**（门没进）；
  `h03`(1024)、`h04`(1025) ⇒ `cmp0=10`（门进了）且仍与 witness 相同 = **进了也不改答案**；
- **块边界**：2048 / 2049 / 4096 / 4097 / 8192(d3) / 8193(d3) —— 覆盖 1 块、整块、整块+1、多块；
- **语义格**：`h13` 整段无命中、`h14` 同点集但 `same=false`、`h15` `same=true` 且 `ign` 生效（31 位清位真被走到）、
  `h16` `r=0`（整段空槽 `(-1,-1)`）、`h17` `K=1`、`h18` `K=32,d3`、`h19` `m=1`、`h20` 大 r 顶满 K、`h21/h22` 尾块被顶开、
  `h23` `n=65537`、`h24` `n=2049,d3,K=4`；
- **多核切分**：`h07/h11/h13/h23` 在 `bn=3`（q 区间子集）下再跑一遍，全 `OK`；
- **逃生口**：`--bail` 把 `return false;` 钉在真活之前 ⇒ 输出与 witness **逐字节相同**、`cmp=0`
  ⇒ "新函数返回 false 时一定完整退回门控臂、不会半途改状态"。
- **位序两支**：`--msb`（掩码位序 MSB-first）与默认 LSB-first 的结果**逐行一致**（两份日志可 diff）。

---

## 7. 这个包**没有**验证什么（写清楚，别当已知量）

1. **真机 `DataCopy` 的 32 B 粒度 / 对齐**：桩不检查对齐。本包按 16 个 half（= 32 B）取整 `nf16`，
   理论上满足 32 B 粒度，**但没有真机证据**；若真机 `ac507035`，第一嫌疑在 `DataCopy(rawH, gxh + nbase*DD, nf16)` 的基址。
2. **`Cast` fp16→fp32 的吞吐**：桩里是一趟纯循环。真机上它是**多出来的一趟整块 VEC**，
   本包的时间模型完全建立在"这一趟比省下的 MTE2 便宜"上 —— **未测**。
3. **`c3` / `c7` 的真实形状**：`n`、`m`、`K`、`d` 全未知。已知的只有"`c3` 对 fp16 臂的加入有反应"
   （⇒ `!seg` 且 `n >= 256`），所以 `n >= 1024` 这一条对 `c3` 是**推断**，不是实测。
4. **`bf16`**：本算子只声明 fp16/fp32，本包不处理 bf16。
5. **极端多核切分**（`bn` 很大、q 区间只剩 1–2 个查询）：只跑了 `bn=1` / `bn=3`。
6. **真机 UB 峰值**：本包的峰值是**按源码算术**算的，桩里 `g_vec_ub[]` 是 192 KB 的静态池，**不检查越界**，所以"峰值 < 196608"只是算术结论，不是运行时观测。

---

## 8. 复现命令与指纹

```bash
# 生成（幂等；从基底逐行镜像，锚点单次命中断言）
python -B build/research/2dtile/mk34x.py both

# 静态门禁（S4/S6 对向量段无裁决力，见 §1；本包实测 RESULT: PASS，日志见下行）
python -B tools/pre_submit.py ops/radius/v347-densefp16 --base ops/radius/v340-gridgm
#   ⇒ build/research/2dtile/_presub347.txt：S1/S2/S3/S4/S6 全 OK，RESULT: PASS

# 伪 UB 整文件对拍（三种跑法）
python -B build/research/2dtile/denseH.py
python -B build/research/2dtile/denseH.py --msb
python -B build/research/2dtile/denseH.py --bail

# UB 峰值核算
python -B build/research/2dtile/ubcalc.py
```

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | `6E676D13870C588BC1A0FDAFAA48C172` | 109544 |
| `op_host/radius.cpp` | `8C80F94C845FDD5418C2F08B4BF946E2` | 8842 |
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | 1562 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |

后三个与基底**逐字节相同**（上表 md5 = 双方共同 md5）。

---

## 9. 与兄弟包的关系（两个基底只能活一个）

本包与 `ops/radius/v346-gridfp16` 是**同一机制的两个基底版本**：第 146 炮哪个基底胜出就发它对应的 fp16 包，另一个归档。
两者**不要一起发**。

实测差异（同一 24 条用例）：

- **`v347-densefp16` 的 fp16 臂没有逃生口**：`n>=1024` 的 22 条用例里 `cmp>0` 的比例是 **22/22 = 100 %** ⇒ 收益"收得住"；
- **`v346-gridfp16` 有 10 条**因网格自身的摊薄查 / UB 逃生口退回门控臂（`dc` 与 witness 相同）⇒ 对那些形状它等于没改；
- 反过来，网格在"**少查询 + 巨量点**"时更省（只读必要的格子）。若 `c3` 是这个形状，`v346` 可能更快。

⇒ **两个都备好，让第 146 炮的读数来裁。**

---

## 10. 未决 / 下一步

- [ ] 第 146 炮（`v340-gridgm`）读数出来后：`v340` 胜 ⇒ 发本包；`v344` 胜 ⇒ 发 `ops/radius/v346-gridfp16`；
- [ ] 门限二分：`1024 → 512 → 256`（一次一行常量，单变量）；
- [ ] 若 `c3` 落在"门限未命中"区间：先测 `c3` 的 `n`，再决定是下探门限还是换机制；
- [ ] 若真机 `ac507035`：先查 §7.1 的 `DataCopy` 基址对齐。

---

## 11. 第 146 炮之后的 dtype 合法性审计（**本轮最值钱的一张表**）

### 11.1 病灶一句话

`CreateVecIndex` 是 `template<typename T> CreateVecIndex(const LocalTensor<T>& dst, const T& firstValue, int32_t count)`，
**`T` 从 `firstValue` 推，不从 `dst` 推**。基底的 `CreateVecIndex(ix, (uint32_t)0u, 64u)`（`ix` 是
`LocalTensor<uint32_t>`）⇒ `T = unsigned int` ⇒ 真机两条错：
① `kernel_operator_vec_createvecindex_impl.h:37:44: cast between floating and unsigned integer variable is not allowed in aicore function`；
② `kernel_operator_vec_binary_scalar_impl.h:32:5: static assertion failed 'SupportType<unsigned int, half, float, short, int>()'`（`Adds` 没有 unsigned 版）。

**纪律：AICore 上 `unsigned` 既不进 `Adds/Muls/Duplicate` 的 `SupportType`，也不许与浮点互相 cast。**
索引张量一律 `int32_t`；`Gather` 的偏移表保持 `uint32_t`；**这两件事不能共用一张表**。

### 11.2 本轮改了什么（**每处 ×2**：fp16 副本 + 从基底继承的 fp32 副本，两份都被编译）

| # | 原（第 146 炮的真机错误形态） | 改后 | 先例（本仓真机编过的那一版） |
|---|---|---|---|
| 1 | `LocalTensor<uint32_t> ix(oIX, NB)` 兼做索引表 | `ix`（uint32，给 `Gather`）+ **另开 `ixs`（int32，给 `CreateVecIndex`/`GatherMask`）** | `v344-seggm-grid` L1421 `LocalTensor<uint32_t> idx(...)` 与 L1428 `LocalTensor<int32_t> ix(...)` **两张表并存** |
| 2 | `CreateVecIndex(ix, (uint32_t)0u, 64u)` | `CreateVecIndex(ixs, (int32_t)0, 64u)` | `v344` L1370 `CreateVecIndex(ix, (int32_t)s, al)`；官方 265 行 L156 |
| 3 | `CreateVecIndex(ix, (uint32_t)0u, (uint32_t)NB)` | `CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB)` | 同上 |
| 4 | `GatherMask(sel, ix, mk32, ...)`，`sel` 是 uint32 | `GatherMask(sel, ixs, mk32, ...)`，`sel` 改成 `LocalTensor<int32_t>` | `v344` L1373 `GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv)`（dst==src==int32，第 7 参 `uint64_t` 变量） |
| 5 | 读回判据 `sel.GetValue(k) != Nu` | `!= N`（`sel` 已是 int32，`Nu` 是 `uint32_t` 常量） | 同型见 `v344` L1384 `ix.GetValue((uint32_t)t)` |
| 6 | 建表只写 `ix` | 同一个循环里**再写一条** `ixs.SetValue(e, (int32_t)(e*(uint32_t)(DD*4)))`（每核一次，不在块循环里） | 循环 + `SetValue` 是标量语义，无 dtype 限制 |

`ReinterpretCast` 本仓确有真机先例（`v344` L1373 把 uint8 掩码转 uint32），但 **`uint32_t → int32_t` 这个具体实例没有逐字先例**
⇒ 按"宁可加一张表"改成独立张量，`grep -c 'ix.ReinterpretCast'` = **0**。代价 +`NB*4` B UB（峰值见 §5，仍 ≤ 83.7 %）。

### 11.3 调用点 × dtype × 背书来源（逐处列表）

| 调用点（行号见 §8 的 md5 快照） | 参数 dtype | 背书来源 | 判定 |
|---|---|---|---|
| `DataCopy(rawH, gxh[(uint32_t)(nbase*DD)], nf16)` | dst `LocalTensor<half>`；src `__gm__ half*`；`nf16` 是 16 的倍数（32 B） | `v344` L786 同形；32 B 写粒度纪律 §4.1 | ✅ |
| `Cast(raw, rawH, RoundMode::CAST_NONE, (uint32_t)(NB*DD))` | dst float ← src half，`CAST_NONE` | `v344` L789 真机编过；`refs/ascendc-example-celu/` 同款 half→float | ✅ |
| `Duplicate(c0/c1/c2, GRID_FAR, NB)` | float + float 标量 | `v344` 同形 | ✅ |
| `Adds / Muls / Maxs / Mins / Add / Mul` | float + float 标量（**无 uint 形参、无 half 别名**） | `v344`；`SupportType` 允许 float | ✅ |
| `Gather(c0/c1/c2, raw, ix, 0u / 4u / 8u, nvu)` | dst/src float，偏移表 `LocalTensor<uint32_t>` | `v344` L799-801 真机编过 | ✅ |
| `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)` | mk `uint8_t`，d2 float，标量 float，`al` 64 的倍数 | `v344` L1360 真机编过 | ✅ |
| **`CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u)`（本包 4 处：两个副本各 2 处：`RadiusDenseScanHalf` 的探针 2 处 + 继承的 fp32 `RadiusGridScan` 探针 2 处）** | mk `uint8_t`，d2 float，标量 float | **`CMPMODE::GT` 本仓零先例**（全仓只有 v347 这 4 处 + `v340-gridgm` 修复版 2 处，都是我们自己写的）。逐字先例只有 `LE`（`v344` L1360）与 `LT`（官方 L152） | ⚠️ **待第 147 炮背书**，见 §11.4 |
| `CreateVecIndex(ixs, (int32_t)0, 64u)` / `(int32_t)0, (uint32_t)NB` | `LocalTensor<int32_t>` + `int32_t` | `v344` L1370 真机编过 | ✅ |
| `GatherMask(sel, ixs, mk32, true, 64u/32u/nvu, {1,1,0,0}, pc/selCnt)` | dst/src **int32**，mask `LocalTensor<uint32_t>`，第 7 参 `uint64_t` 变量 | `v344` L1373 真机编过 | ✅ |
| `ix.SetValue(e, e*(uint32_t)(DD*4))` / `ixs.SetValue(e, (int32_t)...)` | 标量写，`uint32_t` 下标 | `v344` L1430 同形 | ✅ |
| `sel.GetValue((uint32_t)t)` | 标量读，`uint32_t` 下标 | `v344` L1384 同形 | ✅ |
| `RadiusHalf2Float(yh[0])` | 标量 half→float 解码 | `v344` L148 同函数原样 | ✅ |
| `ReinterpretCast<uint32_t>`（`mk32`） | uint8 掩码 → uint32 掩码 | `v344` L1373 `.ReinterpretCast<uint32_t>()` | ✅ |

**反例数 = 0**（无一处保留"unsigned 进 `CreateVecIndex`/`Adds`/`Muls`/`Duplicate`"或"无背书签名"）。

### 11.4 `CMPMODE::GT` 的处置（唯一未决项）

- 第 147 炮 = g5 的 `v340-gridgm` 修复版（md5 `556E254F6AB8A4EECC6F46A460DCD1FB`，04:54:52），它的探针里也有 `CMPMODE::GT`。
  **它编过 ⇒ `GT` 由真机背书，本包 4 处原样保留；它若报枚举/编译错 ⇒ 立刻换成只用真机背书原语的形式**：
  `Muls(d2, d2, -1.0f, cnt); PipeBarrier<PIPE_V>(); CompareScalar(mk8, d2, -0.5f, CMPMODE::LE, cnt);`
  （`d2 ∈ {0.0, 1.0}` ⇒ `-1.0 ≤ -0.5` 选中、`-0.0 ≤ -0.5` 不选，掩码逐位相同；`Muls`+`LE` 两者都有真机先例）。
- **本包不承担"替 GT 冒险"的职责**：第 147 炮先编，结果出来再定。

**为什么第 147 炮的编译结果能**直接**迁移到本包这 4 处 `GT`**：`build/research/2dtile/cmp340.py` 把本包
**继承的 fp32 `RadiusGridScan`** 与 g5 已修好的 `v340-gridgm` 同名函数逐行对齐（222 行 vs 221 行，
**212 行逐字相同 = 95.5 %**），关键行**全部逐字相同**：
`CreateVecIndex` 2 条 ✓、`GatherMask` 3 条 ✓、**`CompareScalar` 3 条（含 2 条 `GT`）** ✓、`Gather` 3 条 ✓。
剩下的差异只有三处，都与 dtype 无关：① UB 槽名（我方 `oIXS` / g5 `oIXB`）；② g5 把字节偏移表包进了
`#if !NRC_GM_PLANE`（我方两条都在 `#if` 外，plane 死代码多占 `NB*4` B）；③ `sel.GetValue(..) != 0u` 与 `!= 0`
这类字面量写法。⇒ **147 编过 = 我这边同一段文本编过**，不需要为 `GT` 再赌一次。

### 11.5 伪桩已按真机收紧（**桩能编过 ≠ 真机能编过**）

`build/research/2dtile/shim2dt.h` 加了两条 `static_assert`（`ShimIdxTensorOk<T>` ⇒ 只放 `int32_t`）。
**原文照抄下面这段**（`[146]` 前缀是给下一位接手的人看的，别改）：

```cpp
template <typename A, typename B> struct ShimSameType { static const bool value = false; };
template <typename A> struct ShimSameType<A, A> { static const bool value = true; };
template <typename T> struct ShimIdxTensorOk { static const bool value = ShimSameType<T, int32_t>::value; };

// GatherMask：落点与索引张量同型，且只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] GatherMask 的落点/索引张量必须是 int32_t（真机形态 v344:1373；"
                  "uint32_t/unsigned 在 AICore 上禁止，见 AGENTS.md 第 146 炮纪律）");
#endif

// CreateVecIndex：T 从 firstValue 推，只准 int32_t
#ifndef SHIM_LOOSE_IDX
    static_assert(ShimIdxTensorOk<T>::value,
                  "[146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t（v344:1370 / 官方 L156）。"
                  "传 (uint32_t)0u 会变成 T = unsigned ⇒ AICore 禁 unsigned↔float 转换 + Adds 静态断言。");
#endif
```

`SHIM_LOOSE_IDX` 是唯一的逃生口，只留给"故意复现第 146 炮"的对照列（`denseH.py` 的 witness 列），
**任何交付包都不许定义它**。
`GatherMask` 的 `T`、`CreateVecIndex` 的 `T`。**负例验证**（`_negtest.cpp`）：
`CreateVecIndex(LocalTensor<uint32_t>, (uint32_t)0u, 64u)` ⇒
`error: static assertion failed: [146] CreateVecIndex 的 T 由 firstValue 推出，必须 int32_t`。
⇒ 第 146 炮那种形态**现在本地也编不过了**（以前桩是模板，`unsigned` 照收 ⇒ 假绿）。

### 11.6 读数预期 / 读法（S5 口径）

- **预期**：第 146 炮的 `Compile Error` 在本包不再出现（`GT` 由第 147 炮背书后即全链合法）；性能上 `c3` 应从 2042.967 µs 往 600 µs 量级走（≥3.4×）。
- **读法**：只看 `c3` 的 µs 与 `t/tbest`；`c1/c2/c4/c5/c6/c8` 任一格移动 > 15 % 即回滚（本轮只改 dtype 合法性，不该动性能）。

### 11.7 编译面清单（`opinv.py` 逐函数扫出来的**全部**调用名，不是抽样）

`RadiusDenseScanHalf<DD>`（245 行，v347 新增）里**真正会被编译**的调用只有：
`DataCopy`(1) `Cast`(1) `CreateVecIndex`(2) `GatherMask`(3) `Gather`(3) `CompareScalar`(3 = GT×2 + LE×1)
`Duplicate`(6) `Adds`(3) `Muls`(3) `Maxs/Mins`(0，本函数不用) `Mul`(3) `Add`(2) `SetValue`/`GetValue`
`RadiusHalf2Float` `RadiusPut` `SetGlobalBuffer`，**外加 `ixs`/`ix`/`sel` 三张表**；`uint16_t` 只出现在
`__gm__ half*` 指针类型上（3 处），`unsigned` 出现 **0 次**。

⚠️ **`DataCopyPad` 在本函数里有 3 处（L1116–1118），但整段探针 2 在 `#if NRC_GM_PLANE`（= `#define NRC_GM_PLANE 0`，L970–972）里面
⇒ 预处理阶段就被删掉，真机根本不会看到它**。这是本轮唯一"看起来危险、实际不进编译"的表面。
（同理继承的 fp32 副本 L1365–1367 也在这条 `#if` 后面。）

**判据**：`grep -n 'NRC_GM_PLANE' op_kernel/radius.cpp` ⇒ `#define NRC_GM_PLANE 0`；`#if NRC_GM_PLANE` 把
L981–985 / L1109–1131 / L1134–1142 三段挡住。⇒ 若将来有人把 `NRC_GM_PLANE` 打开，那 3 处 `DataCopyPad`
**必须先上真机验一次**（`blockLen = 4 B` 的 strided 形态在本仓**没有任何真机先例**）。
