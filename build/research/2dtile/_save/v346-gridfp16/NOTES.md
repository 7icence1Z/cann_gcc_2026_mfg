# v346-gridfp16 —— fp16 网格扫（把 v344 的 fp32 网格桶搬到 fp16 臂）

> **一句话**：把 `v344-seggm-grid` 的**稠密扫/网格扫**里「每块只载入一次 → 5 趟向量 → `CompareScalar`+`GatherMask` 零标量复核」这条流水
> 搬到 **fp16 臂**上：`DataCopy` 按 half 搬（32 B = 16 个 half），块内**一次 `Cast(CAST_NONE)`** 铺成 fp32 平面，
> 之后 `Adds/Mul/Adds/Mul/Add` + `CompareScalar` + `GatherMask` **与 fp32 版逐字节同口径**。
> 本包只替换「载入 + 平面拆分」这一层；探针、清位、写下标这些**防御**全部原样照抄基底。

| 项 | 值 |
|---|---|
| 基底 | `ops/radius/v344-seggm-grid`（kernel `106550` B，md5 `69B8AC341FBD11D354DCB5F990AE07AF`） |
| 本包 kernel | **125562 B，md5 `759B3831B7C7C89B70DE081BB1E62D4C`，2191 行，crlf 0** |
| 新增 | `RadiusGridScanHalf`（`constexpr int64_t GRIDH_NB = 1024`） |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | **与基底逐字节相同**（md5 见 §8） |
| 伪 UB 峰值（按源码算术核算） | DD=2 **100288 B（51.0 %）** / DD=3 **120352 B（61.2 %）**（预算 196608 B） |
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

基线 `v344-seggm-grid` 的入口次序是：

```
RadiusRunRange<DD, FP16>
  ├─ fp32 网格门  → RadiusGridScan          （原样保留）
  ├─ fp16 门      → RadiusVecGateScanHalf<DD>   （原样保留，作为逃生口）
  └─ 标量臂
```

本包只把 **fp16 门**改成"先试新函数，失败再退回门控臂"：

```cpp
// [v346] fp16 臂：把 fp32 侧的"每块载入一次 + 5 趟向量"搬到 fp16
if (FP16 && !a.seg && a.n >= 1024) {
    if (RadiusGridScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
}
if (FP16 && !a.seg && a.n >= 256) { RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); return; }
```

**新增函数 `RadiusGridScanHalf<DD>` = 基底 `RadiusGridScan<DD>` 的逐行镜像**，只动「载入 + 平面拆分」：

| 位置 | 基底（fp32） | 本包（fp16） |
|---|---|---|
| 块宽 | `GRID_NB = 2048` | **仍是 `2048`**（只多一张 `NB*DD*2` 的 half 平面：DD=2 +8192 B / DD=3 +12288 B） |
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
3. **字节偏移表 `bidx.SetValue(e, e * (DD*4))`**（v344 `L1014` 原样）：这张表索引的是 **fp32 平面**，步长与 fp32 版**完全相同**；网格的格子里存的是**点号**（不是字节偏移，写入处 `RadiusPut(..., i*kk + cntq, i, bj, ...)` 直接拿 `bj`），所以本包**不存在"2 字节口径"的换算问题**，一处都没改。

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
| **本包 `RadiusGridScanHalf`** | 2 | 2048 | **100288 B** | **51.0 %** |
| **本包 `RadiusGridScanHalf`** | 3 | 2048 | **120352 B** | **61.2 %** |
| v340 `RadiusGridScan`（fp32 稠密） | 2 / 3 | 4864 / 3840 | 145152 / 148992 | 73.8 / 75.8 % |
| v344 `RadiusGridScan`（fp32 网格） | 2 / 3 | 2048 | 92096 / 108064 | 46.8 / 55.0 % |

- 新增开销 = 一张 **half 平面**（`NB*DD*2`）：DD=2 的 8192 B、DD=3 的 12288 B；块宽不变，所以这 8 / 12 KB 是纯增量（46.8 % → 51.0 %，55.0 % → 61.2 %）。
- 峰值 51.0 % / 61.2 % 仍在函数自带的 `if (ubEnd > (188u * 1024u)) return false;` 之下，也远低于 196608 B 的物理上限。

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
python -B tools/pre_submit.py ops/radius/v346-gridfp16 --base ops/radius/v344-seggm-grid
#   ⇒ build/research/2dtile/_presub346.txt：S1/S2/S3/S4/S6 全 OK，RESULT: PASS

# 伪 UB 整文件对拍（三种跑法）
python -B build/research/2dtile/denseH.py
python -B build/research/2dtile/denseH.py --msb
python -B build/research/2dtile/denseH.py --bail

# UB 峰值核算
python -B build/research/2dtile/ubcalc.py
```

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | `759B3831B7C7C89B70DE081BB1E62D4C` | 125562 |
| `op_host/radius.cpp` | `8C80F94C845FDD5418C2F08B4BF946E2` | 8842 |
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | 1562 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |

后三个与基底**逐字节相同**（上表 md5 = 双方共同 md5）。

---

## 9. 与兄弟包的关系（两个基底只能活一个）

本包与 `ops/radius/v347-densefp16` 是**同一机制的两个基底版本**：第 146 炮哪个基底胜出就发它对应的 fp16 包，另一个归档。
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
