# v2418-us4k32 窄版设计：`K32` 第 4 轴，**只改 `RadiusGridScan` 读回侧**

> 状态：**设计完成，未建包、未写 `ops/` 一字**。等 `v2401-c3grid` 的 V→S 定价读数。
> 基线包：`ops/radius/v2335-us4-fma`（kernel md5 `6c4387b2b496c7750af718932ce9b9d9`，340 492 B / 6 102 行）。
> 血统：`v2335-us4-fma` → `v2415-armclass`（4 轴先例，6→8 实例）→ 本包。
> 本包 `sid: 未建包`。**本文件里的所有 cycle/字节数都是模型估计，`[UNVERIFIED]`。**

---

## 0. 一页纸

| 项 | 值 |
|---|---|
| 唯一变量 | 新增编译期第 4 轴 `K32 ∈ {0,1}`；`K32=1` 时 `RadiusGridScan` 的 `!segGate` 读回侧换成「掩码字直扫」 |
| 判据来源 | 只用通用量 `k`（host：`SMALL_US==1 && 0<k<=32`）。**无 case id、无 `m*k`、无白名单、无 `real`** |
| 不动的东西 | `RadiusSmallDirect`（c1/c8）**一字不动**；距离算术、`CompareScalar`、建表、UB 布局、`RadiusPut2` 写回、分区/`cap`/`blockDim` 全不动 |
| 实例 | 6 → **8**（4 条 `ARGS_SEL` × 2 dtype） |
| 体积 | 中心 +7.5 KB ⇒ **375.8 KB**；上限 +10.5 KB ⇒ **378.8 KB**（红线 390 000 B，余 11.2~14.2 KB） |
| 期望 | **取决于 P(V→S 排空一次的价)**，见 §3。P≥370 cycle/次 ⇒ 两格过线；P≤100 ⇒ 不建 |
| 必过门 | 34/34、`K32=0` 四格 dump 逐字节同父包、`bn=40` 每核 `ok=0/1` + `Σnq==m`、`workspace=0`、LF/no-BOM |

为什么窄版只碰 GridScan：第 0 步已核，`RadiusSmallDirect` 的压实段是 3 条**已向量化**的 op
（`Duplicate` 预填 2681 / `GatherMask` 2692–2694 / `Adds` 发布拷贝 2699），**无 V→S、无 `rsvdCnt` 回读、无逐命中下标解析**；
换成位扫描要付 `32 × 7.4 = 237 cycle` 的 UB 标量存，而 c1 整个机身的每查询预算只有 ≈385 cycle ⇒ 结构性必亏。
GridScan 相反：它有一条整段 `GatherMask`、**一次 V→S**、17 次标量读、32 次整数除，这四样在 `k<=32` 下都可以换成
「读 5~10 个掩码字 + 逐命中取位」。

---

## 1. 实例与体积

### 1.1 `op_kernel/tiling_key_radius.h`（3 条 `ARGS_SEL` → 4 条）

现文件 L32–36 已声明三轴；本包在 `USE_CSR` 后追加：

```cpp
ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1),
    ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1),
    ASCENDC_TPL_BOOL_DECL(K32, 0, 1),          // ← 新增第 4 轴
);
```

`ASCENDC_TPL_SEL(...)` 内改成 4 条（ms 两组**钉死** `K32=0`，µs 组拆两条）：

```cpp
    // (a0) µs 四格 · 通用路（k>32 或 k==0）：与父包同码
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_BOOL_SEL(K32, 0),
    ),
    // (a1) µs 四格 · K32 路（0 < k <= 32）
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_BOOL_SEL(K32, 1),
    ),
    // (b) ms 且进不了 CSR（c3/c6）：K32 恒 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_BOOL_SEL(K32, 0),
    ),
    // (c) ms 且能进 CSR（c4/c5）：K32 恒 0
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_BOOL_SEL(K32, 0),
    ),
```

**覆盖合法性（AGENTS §4(a)）**：host 能选到的 key 恰好是这 4 条 × 2 dtype = **8 个**；
`SMALL_US=1 ∧ USE_CSR=1` 仍是语义不可能（不给 key，host 也不选）；ms 两条永远只选 `K32=0` ⇒ 没有半覆盖。

### 1.2 `op_host/radius.cpp`（L113 之后、**L116** 改四参）

`k` 在 L51 是 `int64_t`、L53 已钳非负；`SMALL_US` 在 L65。判据只用这两个通用量：

```cpp
        // ---- [v2418 · 轴 4] K32：k <= 32（一次查询的命中上限落在 32 以内）----
        //   只镜像一个通用量 k，不含任何用例编号 / m*k / 余数形状 / 运行期比例。
        //   SMALL_US==0（ms 档）恒 0：那两组的读回侧不走本路径。
        const uint32_t K32 = ((SMALL_US != 0u) && (k > 0) && (k <= 32)) ? 1u : 0u;
        // 四轴顺序必须与 ARGS_DECL 顺序、kernel `radius<DT_X, SMALL_US, USE_CSR, K32>` 逐字一致
        ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US, USE_CSR, K32);   // ← L116
```

c1 `k≈32` ⇒ 命中 `k<=32`（边界含 32，题面 k 是上限不是精确值）；c2/c8 `k=8`、c7 `k<=32` ⇒ 四格全进 `K32=1`。
c3/c4/c5/c6 的 `k` 是 64 的倍数或 ≥64 ⇒ `K32=0`，且 `SMALL_US=0` 已经挡住。

### 1.3 体积逐项（红线 390 000 B）

现四文件：340 492 + 22 801 + 3 430 + 1 562 = **368 285 B**，余量 21 715 B。

| # | 文件:行 | 内容 | 增行 | 增字节 |
|---|---|---|---|---|
| 1 | kernel L818 | `template <int DD, bool FP16, bool K32 = false>` | 0 | +18 |
| 2 | kernel L2921 | `RadiusRunSegVec` 模板参数 | 0 | +18 |
| 3 | kernel L2940 | 调用传 `K32` | 0 | +6 |
| 4 | kernel L3492 | `RadiusRunRange` 模板参数 | 0 | +18 |
| 5 | kernel L3517 / L3526 | 两处调用传 `K32` | 0 | +12 |
| 6 | kernel L3595 | `RadiusRunSegs` 模板参数 | 0 | +18 |
| 7 | kernel L3592 / L3599 / L3602 | 三处调用传 `K32` | 0 | +18 |
| 8 | kernel L5705 / L5742 / L5890 / L6098 | class / `Process` 定义 / 入口 / 实例 | 0 | +45 |
| 9 | kernel L838 后 | `RadiusCtz32` 助手 | 12 | +540 |
| 10 | kernel L1109–1179 | `if constexpr (K32)` 分支 + 原文 39 行整体缩进 | +56 | +3 640 |
| 11 | kernel L800 区 | 设计注释块 | 14 | +980 |
| 12 | key.h L32–56 | `DECL` 1 行 + 2 条 `ARGS_SEL` + 注释 | +23 | +1 500 |
| 13 | host L113 后 | `K32` 推导 + 注释 + `SEL_PARAM` 四参 | +14 | +900 |
| | | **合计** | **+119 行** | **+7 713 B** |

⇒ **375.998 KB**（按 65 B/行估新代码）；若注释写满上限 **+10.5 KB ⇒ 378.8 KB**，余 **11.2 KB**。
**不新增任何 UB 槽位**：掩码字复用 `oMK`（LV_MK = 288 B ≥ 64 字 = 256 B，见 L831），`k32` 分支不碰 `oIXB` / `sel`。

---

## 2. 内核改动清单

### 2.1 模板参数穿透（6 个函数 + 4 个入口点，全部 `if constexpr` 编译期，零运行期分支）

```
radius<DT_X, SMALL_US, USE_CSR, K32>          L5891 入口、L6098 实例
  └ KernelRadius<DT_X, SMALL_US, USE_CSR, K32>  L5705 声明、L5742 Process
      └ RadiusRunSegs<DD, FP16, SMALL_US, USE_CSR, K32>   L3595；调用 L5884/L5886
          └ RadiusRunRange<DD, FP16, SMALL_US, USE_CSR, K32>  L3492；调用 L3592/L3599/L3602
              ├ RadiusGridScan<DD, FP16, K32>   L818；调用 L3517/L3526
              └ RadiusRunSegVec<DD, FP16, K32>  L2921；调用 L3510
                  └ RadiusGridScan<DD, FP16, K32>   L2940
```

- 全部新参数写 `= false` 默认值 ⇒ `RadiusRunSegVecF32`（L2258，**无调用点**，模板不实例化）和 L3590 的一参
  `RadiusRunRange` 包装**一行不改**，自动落到 `K32=false`。
- `RadiusSmallDirect`（L3497、L6061–6065）**签名与内容都不动**：它不在 `K32` 的链路上，
  c1/c8 因此**按构造**满足「`K32` 两值 dump 逐字节相同」。

### 2.2 `RadiusGridScan` 读回侧逐行替换（c7 主路径）

**原文（L1109–1179）**，`!segGate` 支：

```
1109  if (!segGate) {
1111      PipeBarrier<PIPE_V>();                        // CompareScalar 写掩码 → GatherMask 读掩码
1112      uint64_t selv = 0;
1113-14   GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(),
                      true, nvu, {1,1,0,0}, selv);
1115      PipeBarrier<PIPE_ALL>();                      // ← 本查询唯一一次 V→S（排空点）
1116      int64_t nh = (int64_t)selv;                   // ← 排空后回读计数
1117      if (nh > (int64_t)NB) { nh = (int64_t)NB; }
1118      auto sel2 = sel.ReinterpretCast<int64_t>();   // 两命中/64 bit
1119-48   [ignSame 两版逐命中循环]                      // 16 次 sel2.GetValue + 32 次 /(DD*4)
1149  } else { …segGate 分支，本包不动… }
```

**替换方案**（`K32=1` 时只走新支；`K32=0` 时走 `else`，token 序列与原文完全一致）：

```cpp
                if (!segGate) {
                    if constexpr (K32) {
                        // ===== [v2418 · 唯一变量] 掩码字直扫：k<=32 ⇒ 只取扫描序前 kk 个命中 =====
                        //   掩码 bit 序 LSB-first（v653-bitscan 判题证实）⇒ 字内 ctz 即扫描序。
                        //   不再需要：整段 GatherMask / selv 计数回读（V→S）/ 字节偏移表 / 整数除。
                        LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                        PipeBarrier<PIPE_ALL>();          // V(CompareScalar) 写完掩码 → S 读掩码字
                        const int32_t nw = (int32_t)((nvu + 31u) >> 5);
                        const uint32_t tailBit = (uint32_t)(nvu & 31u);
                        const uint32_t tailMask = (tailBit == 0u) ? 0xFFFFFFFFu
                                                                 : ((1u << tailBit) - 1u);
                        for (int32_t s = 0; s < nw && cntq < kk; ++s) {
                            uint32_t w = mkw.GetValue((uint32_t)s);
                            if (s + 1 == nw) { w &= tailMask; }   // 尾字必须遮：al>nvu 的残余 lane 不可信
                            while (w != 0u && cntq < kk) {
                                const int64_t b = (int64_t)RadiusCtz32(w);
                                w &= (w - 1u);                     // 清最低置位
                                const int64_t g = nbase + (int64_t)s * 32 + b;
                                if (a.ignSame && g == qi) { continue; }
                                RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                    } else {
                        <L1110–1148 原文，仅整体 +4 空格缩进，token 序列不变>
                    }
                } else { … }
```

`RadiusCtz32`（L838 之后，12 行，**不用 `__builtin_ctz`**，避免 CCE 内在函数可用性未知）：

```cpp
// 32 位最低置位序号（LSB=0）。w != 0 由调用方保证。无内在函数依赖，5 层二分 ≈ 6 cycle。
__aicore__ inline int32_t RadiusCtz32(uint32_t w) {
    int32_t b = 0;
    if ((w & 0x0000FFFFu) == 0u) { b += 16; w >>= 16; }
    if ((w & 0x000000FFu) == 0u) { b += 8;  w >>= 8;  }
    if ((w & 0x0000000Fu) == 0u) { b += 4;  w >>= 4;  }
    if ((w & 0x00000003u) == 0u) { b += 2;  w >>= 2;  }
    if ((w & 0x00000001u) == 0u) { b += 1; }
    return b;
}
```

**逐行对照（删/留/换）**

| 行 | 原文 | K32 后 | 性质 |
|---|---|---|---|
| 1111 | `PipeBarrier<PIPE_V>` | 换成 `PipeBarrier<PIPE_ALL>`（L1115 的位置前移） | 换位置，数量 1→1 |
| 1112–1114 | `GatherMask` 整段 2176 lane | **删** | 吞吐项（可被重叠掩盖） |
| 1115–1116 | `PIPE_ALL` + `selv` 读 | **删**（V→S 归零） | **依赖链项，不可摊销 ⇒ 本设计的全部赌注** |
| 1117 | `nh > NB` 防御 | 删（不再有 nh） | 防御 |
| 1118 | `sel2` 64 位视图 | **删** | — |
| 1122 | `sel2.GetValue` ×16 | 换成 `mkw.GetValue` × W（W=5~10） | 标量读 17→5~10 |
| 1123/1125/1129 | `… / (int32_t)(DD*4)` ×32 | **删**，下标变成 `s*32+b` | 32 次整数除归零 |
| 1124/1126/1131/1139–1146 | `RadiusPut2` 逐命中 | **保留**（输出本身，删不掉） | 不变 |
| 1134–1147 | `ignSame` 两版 | 合并成一条 `if (a.ignSame && g == qi) continue;` | 语义等价（见 §2.4-②） |
| 1180–1181 | `qct.SetValue` / `qfl.SetValue` | **不动** | 不变 |
| 1189–1197 | 空槽 `(-1,-1)` 回填 | **不动** | 契约 |

### 2.3 c2（`RadiusRunSegVec` → L2940）怎么处理

**不用单独处理，自动生效。** `RadiusRunSegVec` 对每个段 `b` 构造 `ax.n0` / `ax.head` 后调 `RadiusGridScan`（L2940），
`segGate = (qhi-qlo)*a.k > 4096`；c2 每段 `qhi-qlo` 极小 × `k=8` ⇒ `segGate=false` ⇒ 走同一支 `!segGate`。
所以 c2 的 V→S **从「每段 1 次」变成「每段 0 次」**，而段划分、环序、`RadiusPut2` 全不动。

要做的只有一条：L2940 传 `K32`（第 2.1 节的第 3 项）。`RadiusRunSegVec` 里**不加任何新判断**。

**若某段意外 `segGate=true`**（`k` 大或段内查询多）⇒ 走原 `else` 分段压实支（L1149–1179），
语义正确、只是不回本 ⇒ 这是本包的天然 fallback，不需要额外门。

### 2.4 正确性不变量（每条都要本地用例）

1. **尾字必须遮位**：距离算子按 `al`（`nvu` 向上取 64）算，lane `[nvu, al)` 的值不可信；
   原路径靠 `GatherMask(..., nvu, ...)` 的计数参数忽略它们，位路径必须 `w &= tailMask`。
   ⚠️ 非平面路 L1050–1061 会把尾 lane 毒成 `GRID_FAR`，但**平面路（L1043–1047）没有这个毒化** ⇒ 遮位是必需项，不是保险。
   用例：`nvu ∈ {1, 31, 33, 2047}`，且尾部 lane 恰好落一个"命中"值。
2. **first-K 按扫描序**：字内 LSB→MSB、字间 `s` 递增、lane 序即点窗装载序 ⇒ 与 `GatherMask` 的压实序逐位一致。
   用例：构造命中点集，逐槽对拍父包。
3. **`ignore_same_index`**：原码成对读 64 位、`g != qi` 才记账；新码逐命中 `continue`，**不占槽**。
   两版对 `cntq` 的推进完全同构 ⇒ 用例须含"命中的第一个就是 `qi`"（原码靠第二半补位）。
4. **`cntq >= kk` 早停**：`while (w && cntq < kk)` 与 `for (...; cntq < kk;)` 同界；`qfl/remain` 沿用 L1180–1181。
5. **空槽 `(-1,-1)`**：仍由 L1189–1197 回填，`qct` 即真实命中数 ⇒ 不预填。
6. **`bs` 两种写回**：`RadiusPut2` 内部按 `sk.burst` 分流（UB 行 / GM），本路径不改它 ⇒ 两种都覆盖到。

---

## 3. 价目与阈值（本包唯一缺口）

### 3.1 每查询 ledger（c7：D3 / `al`=2176 / `k`=32 / 每核 4 查询）

| 项 | cycle/查询 | 依据 |
|---|---|---|
| **删** V→S 1 次 | **P（待测）** | `v2401-c3grid` 定价；**不许用本表外推** |
| **删** `GatherMask` 2176 lane | 340 ～ 57 | 全价 2176×0.156；通缩 1/6 ⇒ 57（可被重叠掩盖） |
| **删** 标量读 17 次 | 126 | 17 × 7.4 |
| **删** 整数除 32 次（`/(DD*4)`） | 96 ～ 160 | 3~5 cycle/次 |
| **加** 掩码字 读+扫 W=5~10 | 115 ～ 229 | W × (7.4 + 15.5) |
| **加** 逐命中 `ctz`+清位+下标 | 352 | 32 × 11 |
| **加** 尾字遮位 | 3 | — |
| **净（c7）** | **P + G − 298 … P + G − 184** | G 为上面第 2 行 |

c7 要过 `≤7.07 µs`（−0.28 µs = −504 cycle @1.8 GHz，4 查询）⇒ 每查询 −126 ⇒ **P + G ≥ 310…424**。

### 3.2 每查询 ledger（c2：D2 / `al`=1856 / `k`=8 / 每段 1~3 查询）

| 项 | cycle/查询 |
|---|---|
| 删 V→S 1 次 | P |
| 删 `GatherMask` 1856 lane | 290 ～ 48 |
| 删 标量读 5 次 | 37 |
| 删 整数除 8 次 | 24 ～ 40 |
| 加 掩码字 2~3 + 逐命中 8×11 | 134 ～ 157 |
| **净（c2）** | **P + G₂ − 96 … P + G₂ − 57** |

c2 要过 `≤6.72 µs`（−0.137 µs = −246 cycle）⇒ `nq=2` 时每查询 −123 ⇒ **P + G₂ ≥ 180…219**；
`nq=1` 时每查询 −246 ⇒ **P + G₂ ≥ 303…342**。

### 3.3 阈值（建议写进预登记）

| P(V→S 一次) | c7 | c2 | 结论 |
|---|---|---|---|
| **≥ 370 cycle** | 全 G 假设下过线 | 过线 | **建包** |
| 300–370 | 仅 G 高的一半过线（≈7.19） | 过线 | 可建，但 c7 判据要放宽到 −0.16 µs |
| 150–300 | 不过线 | nq≥2 过线 | 只赚 c2（+0.15~+0.3）⇒ 低于 +0.5 门 |
| ≤ 100 | 不过线 | 不过线 | **不建，收工** |

**我建议的单条阈值 = `P ≥ 370 cycle/次`。** 理由：只有它能让 c7 在 `G ∈ [48, 340]` 全区间过线；
300 那一档要靠「`GatherMask` 全价（不可重叠）」这个未证前提兜底。
⚠️ 阈值对 `ctz` 单价敏感：若 `RadiusCtz32` 实测 > 12 cycle/hit，阈值同比例上抬。

### 3.4 与 `v2401-c3grid` 的对接（只取 P，不外推）

`v2401` 把 c3 的排空次数砍 46%、其它不动：
- `c3 ≤ 57.88 µs`（−10%）⇒ P 隐含 ≥300 ⇒ 本设计落在「300–370」或「≥370」档，按 §3.3 决策；
- `< 3%` ⇒ P ≤ 90 ⇒ **本设计不建**；
- 3–10% ⇒ P ∈ [90, 300] ⇒ 只可能赚 c2，**不建议建**（低于 +0.5 门）。

**不做的两件事**：① 不把 `v2401` 的 µs 差当 c7 的预期收益（它只给 P）；② 不用 P 去重算距离算术或
`GatherMask` 的价（那两项仍按 §3.1 的通缩口径）。

---

## 4. 预登记判据

1. **兑现线**：`c7 ≤ 7.07 µs` **且** `c2 ≤ 6.72 µs`（同夜同窗口，c2 与 c1 一起读，§0.6）。
2. **回退线**：`c1` / `c8` 任一变动 > **0.1 µs** ⇒ 判本包**污染基线**（它们不该被碰到），整包作废。
3. **回退线**：c7 > 7.40 或 c2 > 7.00 ⇒ 新路径净负，`K32` 收窄到 `SMALL_US=1 ∧ DT_X=FLOAT16`（只留 c7）
   或整体撤维度。
4. **机制须真跑**：`K32=1` 实例在判题形状下的分支进入次数 **> 0**（c7/c2 各自）；`bn=40` 每核 `ok=0/1` 计数
   + `Σnq == m`。c2 的 `nq` 未知，必须在本地驱动里量出来（`m(c2)>20` 但具体值未证）。
5. **门禁**：34/34 PASS；`K32=0` 四格 dump **逐字节**同父包；LF/CRLF=0/no BOM/no U+FFFD；`workspace=0`；
   无 FMA；无 `(float)(<unsigned>)`（要 `(float)(int32_t)(…)`）；源码 < 390 000 B。

---

## 5. 风险与未证

| # | 风险 | 处置 |
|---|---|---|
| 1 | **P 未知**（本设计的全部赌注） | 等 `v2401`；阈值见 §3.3 |
| 2 | `GatherMask` 的 340 cycle 可被重叠掩盖 ⇒ 删了不省 | 用通缩值 57 参与决策；只有 P 走全价 |
| 3 | 整数除在 CCE 上可能编译成移位（`DD*4` 是 12/8，非常数幂） | 12 不是 2 的幂 ⇒ 应走乘倒数；仍按 3~5 cycle 保守估 |
| 4 | `ctz` 逐命中 11 cycle 可能被低估（分支预测在标量核上未证） | §4-3 的回退线兜底；必要时把 `ctz` 换成 256 B 常数查表（`[UNVERIFIED]`，会加 UB） |
| 5 | 8 实例的编译墙钟未证（本机无 CANN） | 中心体积 375.8 KB，离 390 KB 有 14 KB；先例 `v2415` 6→8 未发 |
| 6 | c2 的 `nq` / `m` 未测 | 本地驱动实测后再谈 c2 判据；不达标只留 c7 |
| 7 | `al > nvu` 的尾 lane 在平面路无毒化 | §2.4-① 遮位 + 专项用例 |

---

## 6. 明确不引入的东西

- **`real`**：已证不是正确分档量（交点代数里两边约掉，`qn_crit` 才是判据）⇒ 本设计**没有任何以 `real` 为闸的项**；
  `K32` 只看 `k`。
- **`spNmax` / 容量叙述**：c4/c6 实测 `spNmax == nmax == 1024`（100%）、`spCal` 假 0 次 ⇒ 本包不新增 UB 槽位、
  不写任何容量/溢出比例论证（掩码头 `oMK` 288 B 本来就在）。
- **`RadiusSmallDirect`**：一字不动（c1/c8 按构造 `K32` 无关）。
- **AGENTS §0.5 已闭线**：不碰造表向量化 / `blockDim` / 屏障换原语 / `AIV_ONLY` / 写端攒批 / FMA / burst sink；
  §0.7 第 4 条的「按 32 段切 `GatherMask`」也不是本设计（本设计是**纯标量位扫描**，连分段 `GatherMask` 都不发）。
