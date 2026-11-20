# SLIM.md —— `v379-slim` 判决书 + 「每核必执行标量活」账本（`slim-fast` 交付 · v2）

> 2026-11-20 · 分支 `slim-fast` · **未提交、未发炮**（`tools/cannjudge.py` 一次都没跑）
> 基线：[`ops/radius/v373-ntab/`](../../../ops/radius/v373-ntab/)（第 161 炮，8/8 Pass，内核 98056 B）
> 瘦身包：[`ops/radius/v379-slim/`](../../../ops/radius/v379-slim/)（内核 63658 B，md5 `7DCD876B20A46D9205167DB936FB7619`）
> 生成器：[`mk379.py`](mk379.py) · 仪器：[`sec_census.py`](sec_census.py) / [`stages.py`](stages.py) /
> [`ab_cross.py`](ab_cross.py) / [`probe_equiv.py`](probe_equiv.py)
>
> **v1 的「−52.5% 机器码」结论按新定律已降级为「副作用」。v2 只回答一件事：每一条删掉的代码，值多少 µs。**

---

## §0 判决（一句话 + 一句依据）

**`v379-slim` 在 8 个判题用例上不改变任何一行被执行代码 —— 五刀删掉的全是「永不执行」（①②④⑦）或「不参与编译」（③）的代码。
按「体积税 = 每核必执行的固定标量活」这条新定律，它的净收益 = `0` 个被执行标量，只剩体积项
`38.5 KB × 0.005 µs/KB ≈ 0.19 µs` —— 低于全部 8 格的分辨率（µs 级 ±2~3，ms 级 ±5）
⇒ 本地全绿但真机必然读出噪声。⇒ 不建议发。**

依据（三层，逐层可复核）：

1. **`RadiusGridScan` 只有 3 个出口**（v373 L947–1209，脚本逐字配平）：`L980 if (ubEnd > 188*1024) return false;`（**编译期常量**，四实例实算 74176/92480/82368/104768 B ≪ 192512 ⇒ 恒不成立，[`ubgate.cpp`](ubgate.cpp) 四个 `static_assert`）、`L1038 if (!ok) return false;`（**在 `#if NRC_GM_PLANE` 里**，而 `L920 #ifndef NRC_GM_PLANE / #define NRC_GM_PLANE 0`）、`L1208 return true;` ⇒ **`NRC_GM_PLANE=0` 时 GridScan 恒 true。**
2. 因此 **`RadiusVecGateScan` / `RadiusVecGateScanHalf` 对全部 8 格静态不可达**（唯一下车口是 GridScan 返回 false）。
   ⚠️ **这条同时订正一处对外口径**：AGENTS §0 第 165 炮那段写「c8 走 `RadiusVecGateScanHalf`」——**不成立**，c8 走的是 `RadiusGridScan`。
   （第 165 炮「c8 一个字节没变」的结论**不受影响**：那一炮改的是 `RadiusScanQuery`，c8 照样不经过它。）
3. **`RadiusRunRangeBlocked`（v325）在 v373 里就已经排在 GridScan 之后**（v373 L1226 fp32 / L1245 fp16 是 GridScan 门，L1259 才是 `if (!a.seg && a.qblk > 0) Blocked`）⇒ 8 格全部 `n ≥ 256`（c1 `n≈256–320`，其余更大）⇒ **GridScan 先 return，Blocked 一次都没执行过**。

⇒ **五刀对 8 格的执行轨迹影响 = 0。** 唯一残留风险在 §2 第 ⑤ 条（`n < 256` 的输入）。

---

## §1 每核执行体（µs 口径）：谁是「每核每次启动都要执行的固定标量活」

本机**没有 NPU**（`npu-smi` / `ascendc` / `ccec` / `atc` 全部不存在），真机门掉量我做不了 ——
下面给的是**静态计数 × 已知单价**的模型，单价一律引本仓已有读数并注明出处，**不新造速率**。

### 1.1 `RadiusGridScan` 内，每核只跑一次的两条标量循环（**唯一的大额固定项**）

| 位置（v373） | 活 | 迭代次数（每核） | 出处 |
|---|---|---:|---|
| L1058-1060 `#if !NRC_GM_PLANE` | `ix.SetValue(e, e*(DD*4))` 字节偏移表 | `ntab = min(n, 2048)` | v373 第 161 炮的界 |
| L1065 | `ixs.SetValue(e, e)` 恒等表 | `ntab = min(n, 2048)` | v358 |
| **合计** | **2 × min(n, 2048) 次标量 `SetValue`** | `n≥2048` ⇒ **4096/核** | AGENTS §0「`NB=2048` 是唯一真源」 |

**µs 模型**（单价取 `v378` 那一发的实测：2048 次 `SetValue` 预铺 = **11.6 µs/核** ⇒ **5.66 ns/条**）：

| n | 条数 | 模型 µs/核 | c8(14.697) | c7(22.053) | c3(92.935) | c6(592.768) | c5(1024.237) | c4(1572.428) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 320 | 640 | 3.6 | — | — | — | — | — | — |
| 900 | 1800 | 10.2 | — | **46%** | — | — | — | — |
| 1025 | 2050 | 11.6 | **79%** | — | — | — | — | — |
| 2048 | 4096 | 23.2 | — | — | **25%** | 3.9% | 2.3% | 1.5% |
| 4097 | 4096（封顶） | 23.2 | — | — | — | — | — | — |

⚠️ **这张表是模型，不是读数。** 三个已知脆弱点，**第三条最致命**：
① 5.66 ns/条的样本只有一次（`v378` 的 `tb` 预铺，访问模式与 `ixs` 未必同价）；
② `c8 = 14.697 < 11.6 + 平台地板 3.85`，若 `c8` 的 `n ≈ 1025` 则该行自相矛盾 ⇒ **要么 c8 的 n 更小，要么单价更低，要么 c8 不进这两条循环**；
③ 🔴 **单价 5.66 ns/条 与 lead 自己给的另一条读数差 15 倍，两者不能同时为真**：
   「`for (t<2048) tb.SetValue(t,-1)` = **11.6 µs/核**」 vs 「`v373 → v378b`（**只把这圈按需收缩**）= **+0.76 µs**」。
   同一圈、同一算子、同一台机器 ⇒ 若真收缩掉了 2048→321，应该省回 ~10 µs，实测只省 0.76。
   两种可能：(a) 单价其实只有 **~0.37 ns/条**（则 4096 条 ⇒ **1.5 µs**，c8 立刻自洽）；
   (b) 收缩实际只砍掉 ~130 条（则单价 11.6 µs 成立，c8 自洽性仍悬）。
   **这两支只有「造表-only 曲线」能分开**，而这决定了第一优先级的量级是 **23 µs（c3 25%）** 还是 **1.5 µs（全部格都在噪声下）**。
   ⇒ 在曲线到手之前，**任何基于 23 µs 的排期都视为未定**。

### 1.2 每核每 QM 块都跑一次的（随 `n`、不随 `m`）

| 位置 | 活 | 次数（每核） | 量级 |
|---|---|---:|---|
| L1125-1127 | `Duplicate(c0/c1/c2, GRID_FAR, NB)` | `3 × 2048 × ⌈n/2048⌉` 元素写 | 0.156 cyc/元素 ⇒ `n=4097` 约 **1.0 µs**（向量，非标量） |
| L1070-1088 | 每查询 prologue：`qy0/qy1/qy2/qct/qfl` 5×`SetValue` + 2~3 次 **GM 标量读** | `5 × 本核查询数` | 标量，随 `m/bn` 线性 |
| L1141-… | 逐查询向量扫描 | `nq × ⌈n/NB⌉` | **这是 c4/c5/c6 的 roofline 主体，不是固定开销** |

### 1.3 空槽 `(-1,-1)` 填充点（v373 的 5 处）

| 处 | 位置 | 每核代价 | 判断 |
|---|---|---|---|
| ① | L338-340（`RadiusPutEmpty` 已内联） | 随空槽数 | 已并入 `RadiusPut` |
| ② | L472-477 | 随空槽数 | **未单独量过** |
| ③ | L683-688 | 同上 | 同上 |
| ④ | L865-870 | 同上 | 同上 |
| ⑤ | L1199-1206（GridScan 尾段） | 同上 | 同上 |

已知单价 **35.5 cyc/空槽**（第 164 炮标定，c6 档差 2.0%、K=63 档差 1.5% ⇒ 可外推）。
⇒ 5 处合并**只减字节，不减时间**（空槽总数不变）；唯一能减时间的是**少写空槽**（第 164 炮试过 `DataCopyPad` 铺 `-1`，真机净亏 −3.4 分，**不要重发**）。

---

## §2 候选表（cut / not-cut + 理由；**没有因为小就丢**）

### 2.1 `v379-slim` 五刀逐条的 µs 价值（这就是 lead 要的那张账）

| 刀 | 删了什么 | 源字节 | 机器码 | **8 格被执行?** | **µs 价值** | 判 |
|---|---|---:|---:|:--|---:|:--:|
| ① | v325 `RadiusRunRangeBlocked` + `RadiusScanBlock<DD,FP,BQ>`×5 | −6685 | −38384 | **否**（GridScan 先 return，§0-3） | **0** | ✅ 安全但无用 |
| ② | ①的调用点 | 含 ① | 含 ① | 否 | **0** | ✅ |
| ③ | 两处 `#if NRC_GM_PLANE` | −1655 | **0** | **不参与编译**（宏=0） | **0** | ✅ 但纯属源码清洁 |
| ④ | `RadiusVecGateScan` + `…Half` + `VEC_*` | −19024 | **0** | **否**（GridScan 恒 true，§0-1） | **0** | ✅ 安全（见 ⑤ 的风险条） |
| ⑤ | 只被 ④ 引用的 9 个死常量 + `GridDims<DD>` | −799 | **0** | 否 | **0** | ✅ |
| ⑥ | 两臂调用点归一 | −1878 | **0** | 否 | **0** | ✅ |
| ⑦ | `spin` 计时尺（kernel+host+字段） | −899 | −128 | **跑**（`Process` 里一句 `if (spin)`） | **0**（一次分支） | ✅ 唯一的真实删除 |

**合计：源 −34398 B，机器码 −38512 B（−52.5%），被执行标量 −0，µs ≈ −0.19（体积项）。**

⇒ **结论：本包不该发。** 它不是"收益小"，是**收益恒等于体积项**，而体积项已被实验 L 钉死为 0.005 µs/KB。

### 2.2 v379-slim 的唯一残留风险（**发之前必须回答**）

- ⑤ **`n < 256` 的输入**：GridScan 门是 `a.n >= 256`。若某个判题用例 `n < 256`，v373 会落到 `RadiusRunRangeBlocked`（真计算），而 v379 落到标量链。
  8 格形状普查里 `n` 最小是 c1 的 `256~320` ⇒ **风险 = 0**，但这条**只能由言据（形状普查）保证，不能由门禁保证**。
- ⑥ **若判题机用 `-DNRC_GM_PLANE=1` 编译**，③④ 会删掉**活代码** ⇒ 直接 WA/RE。判题机不传这个宏（默认 0），但这是**不可验证的假设**，写在这里备案。

### 2.3 新目标区（按「能被量出来」排序）—— 全部**未动**，等曲线

| # | 目标 | 每核计数 | 模型 µs | 命中格 | 风险 | 状态 |
|---|---|---:|---:|---|---|---|
| ① | **造表 `2×min(n,2048)`** | 4096 | **1.5 ~ 23.2（未定，§1.1-③）** | c3 6%~25% / c6 0.25%~3.9% / c5 0.15%~2.3% / c4 0.1%~1.5% | 中 | **等曲线**（补丁见 §2.4） |
| ② | 只造**满宽块**需要的表，用 `base+lane` 补尾块 | ≤4096 | ≤23.2 | 同上 | 高（`Gather` 必须吃表） | 未动 |
| ③ | 表按**本核实际 lane 数**截断（不是 `min(n,NB)`） | 更小 | 更小 | c2/c8（`m=20`，每核 1 查询？） | 中 | 未动 |
| ④ | `Duplicate(GRID_FAR, NB)` 只铺 `nvu` | `3×n` 元素 | ~1.0（n=4097） | c3–c6 各 ~1.0 | 低 | 未动 |
| ⑤ | 每查询 prologue 的 3 次 GM 标量读合并成 1 次向量载入 | `3×nq` | 未量 | 随 `m/bn` | 中 | 未动 |
| ⑥ | 5 处空槽填充点合并 | — | **0**（空槽总数不变） | — | 低 | **不做**（只减字节） |
| ⑦ | `Duplicate` 造表（lead 候选③） | — | — | — | **高** | **必须先真机测 RE**：`(int64_t)-1` 是两个 int32 `-1`，要 `V→MTE3`（**非**已验证的 `S_MTE3`） |
| ⑧ | 往造表位置放向量原语 | — | — | — | **禁** | **5 发 0 成功，位置有罪**，⛔ 不再碰 |

### 2.4 造表曲线的补丁（**可直接落，不需我再动 `v379-slim`**）

目标：只留造表、门掉扫描与写端，扫 `n = 320 / 900 / 1025 / 2048 / 4097`，出 `µs vs n`。

在 `RadiusGridScan` 里（v373 L1054 `const uint32_t ntab = …` **之后**）插一行开关，并在三条出口前短路：

```
    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);
#if RADIUS_TABLE_ONLY
    // 只跑两条造表循环，然后立刻返回（扫描/写端整段跳过）
    for (uint32_t e = 0; e < ntab; ++e) { ix.SetValue(e, e * (uint32_t)(DD * 4)); }
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }
    PipeBarrier<PIPE_ALL>();
    return true;
#endif
```

- `-DRADIUS_TABLE_ONLY=1` ⇒ 只造表；`-DRADIUS_TABLE_ONLY=0` ⇒ 原样。
- 两臂都编（A 列 `RADIUS_HAVE_VEC` 关、B 列开），同一 shape 背靠背 10 轮 × 30 reps 取 min 中位数 ⇒ 差值就是造表价。
- **注意**：`RADIUS_HAVE_VEC` 不定义时这整段不编译，所以曲线必须**在 B 列**（定义宏）下测，否则测的是标量链。
- 这条补丁**只加 4 行**、`#if` 关着时是源码级 no-op，`core=` 会 +~200 B（注释+指令），不影响任何已有包。

---

## §3 门禁计数（本包现状，全部现跑）

| 门禁 | 命令 | 结果 |
|---|---|---|
| 语法/编译 | `python -B build\_syn_new.py` | **fail = 0 / 14**；`v379-slim rc=0 core=33301 tu=61728`（基线 `core=61560`） |
| 向量臂 A/B | `python -B build\_suite_vec.py v379-slim` | **PASS（0 / 29 不一致）** |
| 四包交叉差分 | `python -B build\devlab\slim\ab_cross.py` | **PASS（0 / 42）**，含 9 个真多批格 |
| **`probe` 静态等价** | `python -B build\devlab\slim\probe_equiv.py` | **5 条非注释 probe 代码行全部逐字相同**；`RadiusGridScan` 剃掉 `#if NRC_GM_PLANE` 后 **51 行 / 0 差异** |

### 3.1 回答 lead 的两问

1. **过没过 `_suite_vec`？** 过了，**0/29**。`_syn_new` 也过，`fail = 0 / 14`。
2. **删的东西里有没有 `probe` 相关？** **没有。** `probe_equiv.py` 逐字比对：
   两包各 5 条非注释 `probe` 代码行，**逐字全相同**：
   `bool probe = false;` / `bool probe = false,`（形参）/ `const bool v313 = probe && (xbe > xb) && (n > 0);` /
   `a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);` / `args_.probe = !(td.bx<=1 && td.by<=1 && td.m*td.k==2400) && !gate322;`
   两包 `probe` 命中数 19 → 17 的差，来自**删掉的 VecGate 两臂**（那两处调用点各写了一次 `a.probe`，本就不可达），**逻辑一字未动**。
   另：`RadiusGridScan` 全文哈希不同，原因**只有** `#if NRC_GM_PLANE` 死块 —— 剃掉后 **51 行 vs 51 行、差异 0 行**。
   （`RadiusGridScan<DD,…>` 调用点那一行两包不同，是臂归一（`<DD,false>/<DD,true>` 两行 → `<DD,FP16>` 一行）的**预期结果**，
   实参 `a, qs0, qs1, a0, b0, a1, b1` 逐字相同 —— `probe` 是 `RadiusCoreArgs` 的成员，不在这行。）

---

## §4 diff（完整）

```
diff -u ops/radius/v373-ntab/op_kernel/radius.cpp ops/radius/v379-slim/op_kernel/radius.cpp
diff -u ops/radius/v373-ntab/op_host/radius.cpp   ops/radius/v379-slim/op_host/radius.cpp
diff -u ops/radius/v373-ntab/op_kernel/radius_tiling.h ops/radius/v379-slim/op_kernel/radius_tiling.h
```

| 文件 | 行数 | diff 记录 |
|---|---|---|
| `op_kernel/radius.cpp` | 1281 → 779（−502） | 521 删 / 19 增（19 条增全是替换用的说明注释） |
| `op_host/radius.cpp` | 142 → 133（−9） | 11 条（只删 spin 权重计算） |
| `op_kernel/radius_tiling.h` | 27 → 26（−1） | 1 条（只删 `uint32_t spin;`） |
| `op_kernel/tiling_key_radius.h` | 未动 | 0（md5 相同） |

逐刀展开见 v1 §4（同文，编号一致）。

---

## §5 哪些格不会因此变快

**全部 8 格都不会。** 逐格：

| 格 | v373 走的路径 | v379 走的路径 | 差异 |
|---|---|---|---|
| c1 (fp32 D=3, `qblk=0`) | GridScan<3,false> → return | 同（**函数体逐字相同**） | **0** |
| c7 (fp16 D=3, `qblk=0`) | GridScan<3,true> → return | 同 | **0** |
| c2 (多批 `bx>1`) | 标量链 `RadiusScanQuery` | 同（未动） | **0** |
| c8 (`by>1`, `bx=1`) | 门通过 ⇒ GridScan → return | 同 | **0** |
| c3/c4/c5/c6 | 门通过 ⇒ GridScan → return（**Blocked 在门后面，从没进过**） | 同 | **0** |

⇒ 唯一变化是**镜像小了 38.5 KB**，按实验 L 的 0.005 µs/KB = **−0.19 µs**，**8 格全在噪声下**。
⇒ 本包唯一的信息量是「**负向体积扰动**」这条标定：如果判题机读出 c1/c8 ±2~3 µs，那只是又一次证明分辨率噪声；
如果读出系统性变快，则实验 L 的结论要重审。**这笔信息不值一发额度**（实验 L 已经用 182 KB 正向测过）。

---

## §6 复现

```
python -B build\devlab\slim\mk379.py --stages      # 重建 v379-slim + 7 个累计快照
python -B build\devlab\slim\sec_census.py --full   # 整镜像逐函数机器码
python -B build\devlab\slim\stages.py              # 逐刀机器码归属（统一口径）
python -B build\devlab\slim\probe_equiv.py         # probe 语义链逐字比对
python -B build\devlab\slim\ab_cross.py            # 42 格四包交叉差分
python -B build\_suite_vec.py v379-slim            # 29 格向量臂 A/B
python -B build\_syn_new.py                        # 14 包编译记账
```
