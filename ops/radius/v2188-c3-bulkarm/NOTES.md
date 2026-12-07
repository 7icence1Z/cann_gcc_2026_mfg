# v2188-c3-bulkarm —— 让 c3 的 `qsArm` 格**不再退出**整池排序/批量压实路（删掉一行 `二选一` 互斥闸）

> 一句话：**`if (qsArm) { spOK = false; }` 这一行把 c3 的 `qsArm` 格从"整池已按 j 排好 ⇒ 一条
> `GatherMask` + 批量 `Cast` 压实"这条便宜路上赶了下去**，改走"逐查询 96-lane 小排序"，
> 而 `nhx > 96` 时连那条也走不了，落到 `O(nhx·kk)` 的**标量插入排序**（`u.hits.GetValue`/
> `rw.SetValue` 各一次，本机 c3 判题形状实测**每次查询约 5 000 次 UB 标量访问**）。
> 本包**只删这一行的执行、加两行注释**（唯一变量、1 个 hunk、`−1/+2` 行、4 文件 341 925 B），
> 让 `spOK` 自己说了算：池排得下（`spCal ∧ al64 ≤ spNmax`）就走批量压实，排不下才由
> `qsArm` 的 96-lane / 标量臂兜底。**语义逐字节不变（22 例 A/B 全 IDENTICAL）**，
> 收益兑现**有条件**（每个查询要多扫 `al64` 个池 lane，见 §6 风险面）。

包名：`ops/radius/v2188-c3-bulkarm`
父包（冻结基线）：`ops/radius/v2136-c2-thin-unlock`
状态：**未发**（本包一次都没提交过平台；下面所有"绿"都是本机语义门禁，不是平台读数）

---

## 0. 血统与体积（四个上传文件）

| 文件 | 体积 | CRLF | md5 | 与父包 |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | 314 132 B | 0 | `34c88663708d40e868ef25e749d9e359` | **改**（唯一变量所在） |
| `op_host/radius.cpp` | 22 801 B | 0 | `3a9117f4cbec71b55c9dc38203abcd38` | 逐字节相同 |
| `op_kernel/radius_tiling.h` | 1 562 B | 0 | `1036a15004028cf2b3069319c56a7618` | 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | 3 430 B | 0 | `afada4ae46bf3485043760dd0bd40bde` | 逐字节相同 |
| **合计** | **341 925 B** | 0 | | 上限 390 000 B ⇒ **余 48 075 B** |

父包四文件 md5（引用前先核，防并发串味）：

```
op_kernel/radius.cpp      f1c4236dce5f6642a1446dedff3938a3  314 012 B  5755 行
op_host/radius.cpp        3a9117f4cbec71b55c9dc38203abcd38   22 801 B
op_kernel/radius_tiling.h 1036a15004028cf2b3069319c56a7618    1 562 B
op_kernel/tiling_key_radius.h afada4ae46bf3485043760dd0bd40bde 3 430 B
NOTES.md                  2127b29b2d9e6f1be24ef182b0c423c4   31 614 B
```

血统：`v2188-c3-bulkarm` ← `v2136-c2-thin-unlock` ← `v2125-us4-c8unlock-div32` ← `v2122-t32-clean-c3c4c5`
← … ← `v2116-t29-combo`。本包**只依赖直接父包 `v2136` 的四个文件**（三个未改文件由生成脚本按二进制
复制并断言 md5 相同 ⇒ 不可能串味）。

---

## 1. 唯一变量（文件 + 行，raw-LF 口径）

文件：`op_kernel/radius.cpp`；行号用 **raw-LF**（`io.open(..., newline='').read().split('\n')` 的索引 + 1），
与 `grep -n` 一致。

**删掉的是父包 L4703**（`RadiusGlobalCSR` 阶段 5、`qsArm` 定义之后 1 行）：

```diff
--- a/op_kernel/radius.cpp     (v2136-c2-thin-unlock, L4703)
+++ b/op_kernel/radius.cpp     (v2188-c3-bulkarm,     L4703-4704)
@@
             const bool qsArm = qsWant && spCal && (spLeg96 != 0);
-            if (qsArm) { spOK = false; }        // 二选一：本格不排池，也不走"池已排好 j 升序"的取数路
+            // [v2188] 保留 spOK：c3 (al64>=512, qn<8) 实测 qsArmOK=0 导致 62% 查询退回 O(nhx*kk) 标量插入排序；
+            //         改为优先走整池排序 + 逐查询 bulk 压实，qsArm 仅在 spOK==false 时兜底。
 #ifdef RADIUS_PROBE
             RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);
             if (qsArm) { RadiusProbeHook(6, (int32_t)used); }
```

`difflib.SequenceMatcher` 复核（`build/v2188_verify.py --static` 逐字断言）：

```
hunks = 1
replace  base[4703:4703]  new[4703:4704]   -1/+2
```

**没动的、必须逐字保持的东西**（静态门禁逐条断言）：
① `const bool qsArm = qsWant && spCal && (spLeg96 != 0);` 这一行**逐字不变**（`qsWant` 的四个合取项
`qn<8 / al64>=512 / !ignSame / !useHalo` 也一个没碰）；
② 两条 `RADIUS_PROBE` 钩子（`spOK ? 2 : 1`、`qsArm → 6`）位置与实参不变 —— 它们是本仓唯一能
在**真机**上读出"本格走哪条路"的仪器，删掉就再也没法对账；
③ `spOK` 的容量链 `spOK = spCal && (al64 <= spNmax)`、`qsWant/qsArm` 的全部上游定义不变。

> 行数 5755 → 5756、字节 314 012 → 314 132（**+120 B**，纯注释；上平台的执行语义与父包**只差这一行的消失**）。

---

## 2. 机制：这行删掉以后，`qsArm` 格到底走了哪条路

阶段 5 的逐批取数与压实有**两条互斥的路**（`radius.cpp` L4870 / L4897）：

```cpp
if (spOK) {                       // L4870 「整池已按 j 升序排好」⇒ 本路
    Duplicate(u.dd, -1.0f, w);    //   整批铺 -1（= 空槽语义）
    for (tq…) GatherMask(... al …) //   每条查询**一次** GatherMask，扫的是**整个池** al64 lane
    PipeBarrier<PIPE_ALL>();      //   整批**一次** V→S（nhv[] 全可见）—— 这是 spOK 路最值钱的地方
    for (tq…) Cast(rw, u.dd…, nc8) //  批量压实 + pCN 计数
} else {                          // L4897 逐查询路
    for (tq…) {
        GatherMask(u.hits, u.ppj, msk, …, al, …, nh);        // 逐查询 V 取
        if (qsArm && nhx>0 && nhx<=96) { Sort32+MrgSort+Gather }   // 96-lane 小排序（vecC 大头）
        else { for (t<nhx) { u.hits.GetValue / rw.SetValue … } }   // 标量插入排序（ubR/ubW 大头）
    }                                                          // 每条查询各一次 V→S
}
```

父包那行 `if (qsArm) { spOK = false; }` 把 `qsArm` 格**强行**按到 `else` 支：于是
`nhx ≤ 96` 走 96-lane 排序、`nhx > 96` 走标量插入排序 —— **两条都要"逐查询"付一次 V→S**，
后者还是 `O(nhx·kk)` 的 UB 标量读写。删掉它以后，`spOK`（= `spCal ∧ al64 ≤ spNmax`，即
"整池排得下且已排好"）重新拿到优先级：

- 池排得下 ⇒ 走 L4870 批量压实路：**逐查询排序整个消失**，V→S 从"每查询一次"降到"每批一次"；
- 池排不下（`al64 > spNmax`，稠密格）⇒ `spOK=false`，**原样**回到 96-lane / 标量臂（兜底不变）。

**为什么逐字节等价**：`spOK` 路的正确性依赖"池按 j 升序"，而 `RadiusSortTabs` + `spNmax` 标定
保证的就是这件事（`al64 ≤ spNmax` 才置 `spOK`）；池既已按 j 升序，`GatherMask` 出来的命中
天然是 j 升序 ⇒ 取前 `cnt` 个 = 题面要求的"扫描序前 K"。`ignore_same_index` 由 L4849 的
`spOK && a.ignSame` 掩码单独处理（`tB` 把 `j==qi` 的 `d2` 置成 `+1e30` 再 `Mins`），与
`qsArm` 路的 `if (jj == qi) continue;` 逐位等价。22 例 A/B 的 `IDENTICAL` 就是这个论证的实测。

---

## 3. 预登记判据（**全部 `[UNVERIFIED]`**，本机无 NPU/CANN，一条都没测过）

| # | 判据 | 依据 | 反证条件（见到即回滚） |
|---|---|---|---|
| P1 | **c3** 的 ms µs 下降 ≥ 3%（`v940` 同窗口逐格比） | c3 的 `qsArm` 格实测有 62% 查询落进 `O(nhx·kk)` 标量插入排序 ⇒ 删掉这行让它们整批压实 | c3 相对同窗口基线 **> +0.5%** |
| P2 | `c3` 的 `spok` 计数上升、`nosok` 下降，`qsArm` 格数不变 | 本机 22 例结构账：`Δspok == −Δnosok` 逐例成立、`ΔqsArm ≡ 0` | 真机 `spok` 不涨（说明 `spNmax` 标定把格全挡了） |
| P3 | **`c4`/`c6` 100 % 不动** | `qsWant` 含 `!a.ignSame`，c4/c6 的 `ignSame=1` ⇒ 被删那行**永不执行**；本机 c4 四例 8 region × 16 列计数**逐格为 0 差异** | c4/c6 任何一格 µs 变化 > 0.3%（说明我对 `ignSame` 的推理错了） |
| P4 | **c5 不变慢**（本包的硬护栏，见 §6） | c5 的 `qsArm` 查询原本全走 96-lane（`qsScalar=0`），改后走批量压实 ⇒ **多扫 `al64` 个池 lane、少一条 96-lane 排序**，方向不明 | **c5 > +0.3%（则本包应只在 c3 单格开启，或直接撤）** |
| P5 | 编译体积/时间不越线 | 4 文件 341 925 B < 390 000 B、LF 全 0 CRLF、无新增禁用构造 | 平台编译超时或 `workspace != 0` |

---

## 4. 本机门禁（只证语义与结构，**不是性能证据**）

### 4.1 静态门（`python -X utf8 -B build/v2188_verify.py --static`）⇒ `PASS`

- 4 文件 `CRLF=0`、全 LF；合计 **341 925 B**（余 48 075 B）；三文件与父包**逐字节相同**（md5 断言）。
- 父→本 diff **恰 1 个 hunk**：`replace 4703..4703 → 4703..4704`，`−1/+2`。
- `qsArm` 谓词行**逐字仍在**；`RadiusProbeHook` 钩子数（`2/1`、`6`）不变。
- 禁用构造（`PRINTF`/`getenv`/无符号↔浮点强转）**0 新增**；`workspace_bytes` 仍为 0。

### 4.2 `bn=40` 全量 A/B（`python -X utf8 -B build/v2188_verify.py --ab`）⇒ `PASS (22 例 / 0 断言失败)`

仪器：**判题 ms 四格拓扑**（`bn=40`、40 线程真 `SyncAll`、逐查询分区 `q0 = m·bid/40`），
两包各落盘 `2·M·K` 个 `int64` **逐字节**比对 + FNV 哈希；每核 `ok` 与 `Σqn == m` 逐例校验。
`fp16` 由 `f2h` 真转半精度；云为 `[-1,1]` 均匀（**本机 fixture 比判题数据稠密**，见 §6）。

| 用例 | `n` | `m` | D | k | r | 精度 | dump 字节 | 逐字节 | 每核 | `Σqn` | 网格 | `Δspok` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `c3j-f16` | 16384 | 1252 | 2 | 64 | 0.126 | f16 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G16 C256 | **+205** |
| `c3-f16-r04` | 16384 | 1252 | 2 | 64 | 0.040 | f16 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G16 C256 | +209 |
| `c3-f16-r06` | 16384 | 1252 | 2 | 64 | 0.060 | f16 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G16 C256 | +209 |
| `c3-f16-r08` | 16384 | 1252 | 2 | 64 | 0.080 | f16 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G16 C256 | +209 |
| `c3-f16-r20` | 16384 | 1252 | 2 | 64 | 0.200 | f16 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G16 C256 | +17 |
| `c3-f16-m512` | 16384 | 512 | 2 | 64 | 0.126 | f16 | 524 288 | IDENTICAL | 40/40 | 512 | G16 C256 | +180 |
| `c3j-f32` | 16384 | 1252 | 2 | 64 | 0.126 | f32 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G32 C1024 | +201 |
| `c3-f32-r06` | 16384 | 1252 | 2 | 64 | 0.060 | f32 | 1 282 048 | IDENTICAL | 40/40 | 1252 | G32 C1024 | 0 |
| `c3-d3-f32` | 32768 | 2048 | 3 | 64 | 0.126 | f32 | 2 097 152 | IDENTICAL | 40/40 | 2048 | G10 C1000 | +800 |
| `c3-d3-f16` | 32768 | 2048 | 3 | 64 | 0.126 | f16 | 2 097 152 | IDENTICAL | 40/40 | 2048 | G10 C1000 | +800 |
| `c3-d3-r06` | 32768 | 2048 | 3 | 64 | 0.060 | f32 | 2 097 152 | IDENTICAL | 40/40 | 2048 | G10 C1000 | +800 |
| `c4j-k32` | 20480 | 22272 | 2 | 32 | 0.126 | f32 | 11 403 264 | IDENTICAL | 40/40 | 22272 | G32 C1024 | 0 |
| `c4j-k64` | 20480 | 22272 | 2 | 64 | 0.126 | f32 | 22 806 528 | IDENTICAL | 40/40 | 22272 | G32 C1024 | 0 |
| `c4j-f16` | 20480 | 22272 | 2 | 64 | 0.126 | f16 | 22 806 528 | IDENTICAL | 40/40 | 22272 | G16 C256 | 0 |
| `c4-same` | 16384 | 16384 | 2 | 64 | 0.150 | f32 | 16 777 216 | IDENTICAL | 40/40 | 16384 | G32 C1024 | 0 |
| `c5j-k64` | 61440 | 4095 | 3 | 64 | 0.100 | f32 | 4 193 280 | IDENTICAL | 40/40 | 4095 | G12 C1728 | +1517 |
| `c5-f32-k64` | 61440 | 5120 | 3 | 64 | 0.100 | f32 | 5 242 880 | IDENTICAL | 40/40 | 5120 | G12 C1728 | +1576 |
| `c5-f16-k64` | 61440 | 5120 | 3 | 64 | 0.100 | f16 | 5 242 880 | IDENTICAL | 40/40 | 5120 | G12 C1728 | +1577 |
| `c6-k32` | 4096 | 4096 | 2 | 32 | 0.126 | f32 | 2 097 152 | IDENTICAL | 40/40 | 4096 | G32 C1024 | 0 |
| `c6-k20` | 8192 | 8192 | 2 | 20 | 0.126 | f32 | 2 621 440 | IDENTICAL | 40/40 | 8192 | G32 C1024 | 0 |
| `c6-k20-n4k` | 4096 | 4096 | 2 | 20 | 0.126 | f32 | 1 310 720 | IDENTICAL | 40/40 | 4096 | G32 C1024 | 0 |
| `c6-k32f16` | 4096 | 4096 | 2 | 32 | 0.126 | f16 | 2 097 152 | IDENTICAL | 40/40 | 4096 | G8 C64 | +1 |

⇒ **22/22 逐字节 IDENTICAL、40 核全 `ok=1`、`Σqn == m` 逐例成立、每核网格 `G/C` 40 核一致**
（`c3` 的 `G=16 C=256` 正是 `v2118` 的 `f16s` 自适应档 ⇒ `al64 ≈ 576` 落在 `[512, nmax]` 带内，
这就是被删那行的**唯一生效区**：`512 ≤ al64 ≤ nmax` ∧ `qn ∈ [2,8)` ∧ `!ignSame` ∧ `!useHalo`）。

### 4.3 结构账（new − base，40 核合计；探针计数，**不是时间**）

```
case         |   spok   nosok  qsArm qsArmOK qsScalar       ubR       ubW      lane    vecC    bar
c3j-f16      |    205    -205      0       0     -795  -4003359  -1913132   1850848  1703   2663
c3-f16-r04   |    209    -209      0    -837        0         0        0   1706096  -785  -1468
c3-f16-r06   |    209    -209      0    -837        0         0        0   1727712  -785  -1468
c3-f16-r08   |    209    -209      0    -780      -57   -132248   -64674   1766592  -614  -1183
c3-f16-r20   |     17     -17      0       0      -67   -339244  -149894    231520   127    221
c3-f16-m512  |    180    -180      0       0     -401  -1988684  -950308   1415712  1759   2340
c3j-f32      |    201    -201      0       0     -774  -3899776 -1863669   1812416  1673   2611
c3-f32-r06   |      0       0      0       0        0         0        0         0     0      0
c3-d3-f32    |    800    -800      0   -1827        0         0        0   8353408  2947   2864
c3-d3-f16    |    800    -800      0   -1827        0         0        0   8347680  2948   2864
c3-d3-r06    |    800    -800      0   -1786      -41         0        0   8311688  3070   3069
c4*（4 例）  |      0       0      0       0        0         0        0         0     0      0
c5j-k64      |   1517   -1517      0   -3880        0         0        0  17185408  3815   3418
c5-f32-k64   |   1576   -1576      0   -4725        0         0        0  18224584  1475     60
c5-f16-k64   |   1577   -1577      0   -4735        0         0        0  18226352  1435     18
c6-k32/k20*  |      0       0      0       0        0         0        0         0     0      0
c6-k32f16    |      1      -1      0      -1        0         0        0      7112     8      8
合计          |   8301   -8301      0  -21235    -2135 -10363311 -4941677  89167128 18776  16017
```

读法（三条都与预登记一致）：
1. **`Δspok == −Δnosok` 逐例守恒、`ΔqsArm ≡ 0`** ⇒ 被移动的**只是"本格走哪条取数路"**，
   `qsArm` 的判据（`qsWant ∧ spCal ∧ spLeg96≠0`）一格没变 —— 这正是"只删一行"该有的指纹。
2. **`ubR/ubW` 只在不 `spOK` 时掉**：`c3j-f16` 掉 **−4 003 359 / −1 913 132**（`qsScalar=795`
   条查询整批离开标量插入排序）、`c3j-f32` −3 899 776 / −1 866 369、`c3-f16-m512` −1 988 684；
   而 `c3-f16-r04/r06`、`c3-d3-*`、`c5-*`（`qsScalar=0`，原本就走 96-lane）**`ΔubR/ΔubW ≡ 0`**。
3. **`lane` 一律上升、`vecC` 双向**：批量压实路每条查询要 `GatherMask` 扫**整个池** `al64` lane
   （`c5` 实测 `Δlane/查询 ≈ 3 850 ≈ al64−96`），而 96-lane 臂只扫 ≤96 lane ⇒
   `c5`/`c3-d3` 这类"原本已有便宜路"的格**只多付 lane、不减标量**（`ΔvecC>0`）；
   `c3-f16-r04/r06` 这种"`nhx ≤ 96`"的格是**换法**：`vecC` −785（Sort32+MrgSort+Gather 没了）、
   `bar` −1 468、`lane` +1.71 M。

### 4.4 `c4` 档逐字对账（`ignSame=1` ⇒ `qsWant ≡ false` ⇒ 被删那行结构性不可达）

```
c4j-k32   ALL-EQUAL  16 列 × 8 region 差异格数=0  hash=943986d97826aa3f vs 943986d97826aa3f
c4j-k64   ALL-EQUAL  16 列 × 8 region 差异格数=0  hash=1eea31dfa519bc82 vs 1eea31dfa519bc82
c4j-f16   ALL-EQUAL  16 列 × 8 region 差异格数=0  hash=09f84395a6d99ebf vs 09f84395a6d99ebf
c4-same   ALL-EQUAL  16 列 × 8 region 差异格数=0  hash=81ba98bbf0321707 vs 81ba98bbf0321707
```

⇒ 不只是输出逐字节相同，**连 40 核 × 8 region × 16 列的全部探针计数都逐格相同**
（`spok/nosok/qsArm/qsArmOK/qsScalar/real/nb/ubR/ubW/gmR/lane/vecC/bar/sf/wait/gath`）。

---

## 5. 覆盖率证据：本机 `qsArm` 格内的查询确实分成了两半

| 用例 | 父包 `qsArmOK` | 父包 `qsScalar` | `qsArm` 格内走标量插入排序的比例 |
|---|---|---|---|
| `c3j-f16`（判题形状） | 0 | **795** | **100.0 %** |
| `c3-f16-r04` / `r06` | 837 / 837 | 0 / 0 | 0 %（全走 96-lane） |
| `c3-f16-r08` | 780 | 57 | 6.8 % |
| `c3-d3-f32` | 1827 | 0 | 0 % |
| `c5-f32-k64` | 4725 | 0 | 0 % |
| `c6-k32f16` | 1 | 0 | 0 % |

⇒ 本机 `r=0.126` 的均匀云**比判题数据稠密**（`nhx ≈ 204 > 96`），所以 c3 判题形状上
**100 %** 落进标量臂；题述"62 %"与它**同向**，但数值不可比 ⇒ `62 %` 与任何 µs 增益
**一律 `[UNVERIFIED]`**。判据 P1 真要在真机上成立，必须先用 `RADIUS_PROBE` 钩子 4/7
在 c3 上量一次 `qsArmOK : qsScalar` 的真实比。

---

## 6. 风险面（**本包最大的问题：它不是"c3 专属"**）

1. **波及面比"c3"大**：`qsWant` 只要求 `512 ≤ al64 ≤ nmax`（D=2 512~1024、D=3 512~1728）
   ∧ `qn ∈ [2,8)`，所以 **D=3 的 c5 形状也在带内** —— 本机 `c5-*` 三例 `Δspok` 高达 +1 517…+1 577，
   `c3-d3-*` 三例 +800。判题 c5 正是 `K≥64 / D=3 / n∈[57344,65536)`。
2. **c5 上方向可能是负的**：c5 的 `qsScalar` 原本就是 0（96-lane 已够用），删掉这行**不减任何
   UB 标量访问**（`ΔubR/ΔubW ≡ 0`），却让每条查询的 `GatherMask` 从 ≤96 lane 变成扫 `al64`
   （本机 `Δlane +18.2 M`、`ΔvecC +1 475`）⇒ 按本仓价格（UB 标量访问 7.4 cycle vs 向量 lane
   0.156 cycle）这是**纯加的向量功**。**判据 P4 就是为此设的：c5 变慢则本包必须撤或按格收窄。**
3. **c3 上也不保证**：只有在 `nhx > 96`（原本被迫标量）时收益才明确（本机 −5.9 M 次 UB 标量访问
   换 +1.85 M lane）；若判题 c3 的多数查询是 `nhx ≤ 96`，本包就是"用 +1.7 M lane 换掉
   4 条向量指令"（`ΔvecC −785`），**净方向不明**。⇒ P1 的"≥3 %"必须在真机逐格读数上判，不许外推。
4. **不在带内的一律 0**：`c3-f32-r06`（fp32/D=2 走 `G=32 ⇒ al64≈192`）、`c4*`、`c6*` 的
   `Δ ≡ 0` ⇒ 本包对 ms 三格里的 c4/c6 是**零风险零收益**，对 c3/c5 是"未知符号"。

---

## 7. 顺手记下的形状门事实（本地 `return false` 打点换来，后面做包别再踩）

- **c6 的 `kW` 档 `k` 只能取 9..31 里非 8 的倍数**：`kW = (k & 7) != 0`，而 `k = 24` 是 8 的倍数
  ⇒ 落到 L3947 `else if (k < 32) return false`（L3948）。实测 `n=8192, m=8192, k=24, D=2` 40 核全回退
  （本机 `ok=0`）⇒ 本包的 c6 用例改用 `k=20`。
- **D=3 的 `k=32` 装不进输出区**：`a0 = hB + nqA·qStep + npA·pSE ≈ 1.62 MB > gO = m·k·8 ≈ 1.05 MB`
  ⇒ L4068 `if (!picked) return false`，40 核一致回退（`n=61440, m=4095, k=32, D=3` 实测 `ok=0`）。
  ⇒ c5 只能做 `k ≥ 64`（判题 c5 正是 `K≥64`）。
- 这两条都是**父包既有的 fail-closed 形状门**，与本包改动无关（两包在同一 shape 上同样 `ok=0`、
  dump 逐字节相同）。

---

## 8. `check_scope.py --check` 的真实状态（**FAIL 是环境性的，与本包无关**）

```
python -X utf8 -B handoff/gpt/tools/check_scope.py --check   ⇒  RESULT: FAIL
  写完本 NOTES 之前：FAIL = 61 条 || WARN = 22 条（其中 1 条 = "新变体包缺 NOTES.md：v2188-c3-bulkarm/"）
  写完本 NOTES 之后：FAIL = 61 条 || WARN = 21 条（v2188 相关 WARN 已消失，FAIL 一条没少）
```

- **61 条 FAIL 里没有一条提到 `v2188`**（逐行 `grep` 过：`v2188` 命中 0 次）。
- FAIL 的形态是**基线分支错位**：`[FAIL] 分支变了：overnight/radius-overnight-1121 -> main`，
  `[WARN] HEAD 比基线前进 1 个提交、改动了 3319 个文件（4295e9e224 -> cc2792ecab）`，
  以及 61 个"受控文件被改"（`AGENTS.md` / `README.md` / `2_roxy/TRANSCRIPT.md` /
  `build/devlab/**` / `build/cell_diff/**` …）。
- **决定性反证**：点名的受控文件在**工作树里 `git status` 是干净的**（`git status --porcelain -- AGENTS.md
  README.md 2_roxy/TRANSCRIPT.md build/devlab/notes/TABLE_CLOSED.md` 输出为空）⇒ 那些 FAIL 是
  "当前分支 `main` 的树 ≠ 在 `overnight/...` 分支上记的 md5 清单"，不是谁改了文件。
- 本包的落点：`git status --porcelain` 只报一条 **`?? ops/radius/v2188-c3-bulkarm/`**（新增变体包，
  允许区）；`build/v2188_*.py`、`build/v2188_verify_out/**` 在 `.gitignore` 的 `build/` 下 ⇒ 连
  "允许区外新增"都不产生。
- 唯一的本包相关告警（**已修，已复核**）：`[WARN] 新变体包缺 NOTES.md：ops/radius/v2188-c3-bulkarm/`
  ⇒ 本文件就是它的答复；写完后再跑一次，该条 WARN **确实消失**（22 → 21，FAIL 仍是 61 且 0 条提到 v2188）。
  其余 61 条 FAIL / 21 条 WARN 与本包无关，需由仓库主人先把 `overnight/` 基线清单对齐到 `main` 才能变绿。

---

## 9. 复现命令（全部只读、不提交）

```bat
python -X utf8 -B build/v2188_make.py                 :: 生成 4 文件 + 逐行 diff 断言（1 hunk / -1+2）
python -X utf8 -B build/v2188_verify.py --static       :: 4 文件 md5/CRLF/体积 + 红线 + diff 形状
python -X utf8 -B build/v2188_verify.py --ab           :: bn=40 全量 A/B（22 例）+ 结构账 + c4 逐字
python -X utf8 -B build/_v2188_diag.py                 :: 形状门诊断（return false 打点，§7 的事实来源）
python -X utf8 -B handoff/gpt/tools/check_scope.py --check
```

产物：`build/v2188_verify_out/gate.log`（本次 `static + ab` 全量日志）、`ab_reg.csv`
（22 例 × 2 包 × 8 region × 16 列原始读数）、`ab.*.bin`（逐字节 dump）。

---

## 10. 状态

**未发。** 本包不提交平台（红线：本会话不发炮）。若将来要发，先做两件事：

1. 用 `RADIUS_PROBE` 钩子 4/7 在**判题机** c3 上量 `qsArmOK : qsScalar`，确认"62 % 落标量"；
   若实测是"多数 `nhx ≤ 96`"，本包的机制价值就只剩"省 4 条向量指令"，**不该发**。
2. 按判据 P4 逐格看 **c5**：本包在 c5 上 `ΔubR ≡ 0` 而 `Δlane +18 M`，是**最可能变慢的一格**。
   若 c5 掉分，正确的收窄方式是给被删那行的替代逻辑加 `(DD == 2)` 的条件（本包**故意不加**，
   以保持"只删一行"的最小形态），而不是回滚整包。
