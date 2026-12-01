# v2047-c3-fp16 —— FP16 原生超集粗筛 + 带内 FP32 精确复核（c3 = T5/T6 专用）

**一句话**：在 `RadiusTile4Scan<2, true>`（FP16、D=2）里，把逐查询逐块的 **fp32 `d2` 算术链**换成
**FP16 原生超集粗筛**（半精度 128 lane/op，是 fp32 的两倍；每块只付 2 条 `Cast`），
再用 **FP32 精确复核**只判"超集带内"的候选。全程不改候选顺序、不改写回结构 ⇒ 对题面契约零影响。

---

## 1. 血统与文件指纹

| 文件 | 字节 | md5 (MD5) |
|---|---|---|
| `op_host/radius.cpp` | 18571 | `7183FFB1ED4A26997B8CD76867FE3ABB` |
| `op_kernel/radius.cpp` | 356112 | `20DC86E2C839CC44FCD4CC5F88F64DC9` |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 3430 | `AFADA4AE46BF3485043760DD0BD40BDE` |

- **血统**：`ops/radius/v2045-csr-v4`（整目录复制后只改 `op_kernel/radius.cpp` 一个文件）。
  上面三个文件与父包**逐字节相同**（md5 一致 ⇒ host 侧零改动，tiling key 面零改动）。
- 4 个源文件合计 **379 621 B < 390 KB**（平台上限 390 KB ⇒ 余量 10 700 B）。
- 全部文件 `CRLF = 0`（LF-only）。
- `workspace[0] = 0`（未改 host）。
- 本地增量：`build/v2047_c3/`（生成器 `make_v2047.py` + 40 核 fp16 套件 `test_c3_fp16.py` + 各次补丁脚本）。

## 2. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`（行号为本包现行版本）：

| 位置 | 内容 |
|---|---|
| L109–L115 | `RadiusHalfArith<HT>` 编译期特征探测（用 `decltype(void(HT() + HT()))`） |
| L157–L163 | `RadiusHalfFromFloat<HT>`：fp32→half 的**精确 RNE** 转换（真机语义） |
| L165–L184 | `RadiusChainBatch<HT>`：`Δ=(c−y)²+(c−y)²` 的**类型无关**同一份代码，实例化 `HT=half/float` |
| L190–L204 | `RadiusBandHit<DD>`：带内候选的 **FP32 精确复核**（先查"确定在内"位型，再算 fp32 d²） |
| L1586–L1592 | 阈值与**运行期门**：`hR2Hi = half(r²·1.02)`、`r2LoBits = bits(half(r²·0.98))`、`hfastRun` |
| L1610–L1611 | UB 布局新增 `oC0H/oC1H`（各 `NBu` 个 half = 4096 B，**仅 FP16 实例占用**） |
| L1649–L1654 | half 视图句柄 `c0h/c1h`（独占槽）、`d2h/tth/d2i`（与 `d2b/ttb` 同址，安全） |
| L1820–L1870 | half 臂：`Cast`×2 → `RadiusChainBatch<half>` → `CompareScalar(…, hR2Hi, LE, mcntH)` |
| L1880–L1895 | 落点循环：`hfastRun ? RadiusBandHit(...) : (okc = true)` |

**只改这一个文件、只改这一条链**：候选顺序（`GatherMask` 压实的扫描序）、写回（`RadiusPut2`/`qct`）、
`ignore_same_index`、空槽 `(-1,-1)`、`r=0` 处理、host 与 tiling **一字未动**。

## 3. 为什么不是"已闭方向"

- 已闭的是：造表向量化、blockDim、流水/屏障、写端攒批、FMA 融进 `d2`、**fp16 打包**（1e-3 判据贴边）。
  本炮不同：**判据不是"近似更快"，而是"精确等价"** —— 粗筛用 2 % 超集，带内一律回到 **fp32 全精度复核**，
  等价性有定理（§4），不靠误差预算赌。
- **FMA 禁令的根源是"单次舍入改末位"**：本炮的 half 链只决定"要不要复核"，**最终判定始终在 fp32**，
  ⇒ 不触碰那条禁令。链里的 `Mul/Add` 是 half 域运算，但它只影响超集边界（见 §4 的三区间论证）。

## 4. 正确性论证（三区间，逐条可查）

记 `d2f` = fp32 精确平方距离，`r2f = r²`，`d2h` = half 链算出的距离，`hR2Hi = fl_h(r2f·1.02)`，
`r2Lo = fl_h(r2f·0.98)`，`sb(x)` = x 的 half 位型（无符号序单调）。

1. **half 链自己也有舍入**：`d2h` 与 `d2f` 的相对误差上界 ≤ `8u`，`u = 2^-11` ⇒ **≤ 0.39 %**。
2. `d2h ≤ hR2Hi` ⇒ 用"half 域 `d2f·(1±0.39%) ≤ r2f·1.02·(1±0.06%)`"夹 ⇒ `d2f ≤ r2f·1.0206·1.0039 = r2f·1.0246`。
   **超集成立**：所有真命中都被收进候选（不会漏）。
3. 带内候选 `d2h ∈ (hR2Hi, r2Lo]` ⇒ `d2f ∈ (r2f·1.0194·0.9961, r2f·0.9806·1.0039) ⊂ (r2f·1.015, r2f·0.985)`
   ⇒ **跨越 `r2f` 的那个判定点一定落在 fp32 复核里** ⇒ 判定精度 = fp32 全精度。
4. 确定在内 `sb(d2h) ≤ sb(r2Lo)` ⇒ `d2h ≤ r2f·0.9806·1.0039 = r2f·0.9844` ⇒ 扣掉 0.39 % 仍有
   `d2f ≤ r2f·0.9883 < r2f` ⇒ **直接放行不会误判**（真命中，写出去是对的）。
5. **量程**：`r ≤ 100` ⇒ `d2f ≤ 20000 ≪ 65504`（half 上限）⇒ 不溢出；`r ≥ 0.01` ⇒ `r2f ≥ 1e-4`，
   half 最小正规数 `6.1e-5` ⇒ 不下潜（下潜区的相对步长会劣化到 2^-10 以上，§4.1 的 8u 前提就破了，
   所以下界取 0.01 而不是更小）。
6. **`CompareScalar` 的 `calCount` 必须 256 B 对齐** ⇒ half 计数必须是 128 的倍数 ⇒
   `mcntH = (mcnt + 127) & ~127u`。多出来的 lane 由 `mcntH ≥ mcnt` 与"超集只会多不会少"覆盖
   （多出的 lane 是同一块里的**padding/越界 lane**，`hR2Hi` 不会把它们凭空变成 `< r2`；
   首段 `nbase=0` 用 `pvalid` 前缀，实际有效 lane 全在 `mcnt` 内）。
7. **`d2h` 的 half 上溢**：若某 lane 因 padding 成了 `inf`（half 无 NaN 传播保证），
   `inf > hR2Hi` ⇒ 被掩码排除 ⇒ 安全；`Cast` 的饱和行为不影响本项（输入是有限 fp32，`|c−y| ≤ 2^?`
   的极端构造下 `d2` 仍 < 65504，因为坐标来自 fp16 数据域，`|c−y| ≤ 60000`… **见 §11 盲点 3**）。

## 5. 运行期门（fail-closed，**不含任何 shape 门**）

```cpp
const bool hfastRun = ((DD == 2) && FP16 && RadiusHalfArith<HT>::value &&
                       (a.r >= 0.01f) && (a.r <= 100.0f));      // L1591-1592
```

- 只看**数据类型、维度、半径域**三件与 shape 无关的事；**没有 `m`/`k`/`n`/`bx` 任何形状门**
  （合规要求：不许按 case 特征开门）。
- 门为 false ⇒ 走**父包原样的 fp32 路径**（`RadiusChainBatch<float>`，一双字节不改）。
- `r = 0` 与 `r < 0.01` 天然落在门外（`r=0` 时 `r2=0`，超集阈值 = 0，语义上更要走原路）；
  **`r > 100` 的上门在判题形状上不可达**（`r=150` 那类 shape 的 `h = n`，外层 `RadiusTile4Scan`
  的容量/宽度门先 decline，实测 `r150-overgate` 用例 `H16 cmp = 0 cores = 0/40`）——
  保留它是为了**证明"域外不跑"**，不是为了覆盖真机形状。

## 6. 路由事实（为什么这条臂在 c3 上真会跑）

- `RadiusTile4Scan` **只被 `RadiusRunRange` 调用**；`RadiusGlobalCSR` 只在 `USE_CSR=1` 的实例里存在。
- c3 = `SMALL_US=0, USE_CSR=0` ⇒ `Process()` 直接走
  `RadiusRunRange<2, true, false, false>(...)` ⇒ **half 臂就是 c3 的执行路径**。
- （c4/c5 是 `USE_CSR=1`，会被 `RadiusGlobalCSR` 接走 ⇒ 本炮若赢，**收益只兑现在 c3 这一类
  fallback 形状上**；c4/c5 要另立项。这是设计前提，不是缺陷。）

## 7. 本地证据（18 用例，40 核真同步 A/B 逐字节）

`python -B build\v2047_c3\test_c3_fp16.py` ⇒ **RESULT: PASS**（18/18）。

| 用例 | 形状要点 | A==B | 机制触发 |
|---|---|---|---|
| `judge-c3-f16-r0126` | **判题形状** n=16384 m=1500 k=64 r=.126 f16 | True | 40/40 核 |
| `judge-c3-f16-r010` | 同上 r=0.1（**判题三密度之一**） | True | 40/40 |
| `judge-c3-f16-r200` | 同上 r=2.0（**判题三密度之一**） | True | 40/40 |
| `judge-c3-f16-k128` / `-k8` | k=128 / k=8 | True | 40/40 |
| `hotcell-f16` | 稠密格点 r=0.06 | True | 40/40 |
| `lat-r0126-band` | **带内对抗**：d²=0.015625，距 0.126²=0.015876 仅 1.6 % | True | 40/40 |
| `lat-r010-definite` | 确定在内段（d² 远小于 0.98 r²） | True | 40/40 |
| `lat-r199-reject` | **必须拒**：d²=4.0 > 1.99²=3.9601（带内、复核后拒） | True | 40/40 |
| `lat-r200-boundary` | **必须收**：d²=4.0 = 2.0²（边界点，`LE` 必须命中） | True | 40/40 |
| `judge-c3-f32-control` / `lat-r200-f32-control` | 同形状 fp32 ⇒ **门关** | True | **0/40** |
| `judge-c3-f16-ign` | `ignore_same_index=1` ⇒ 外层不进这条臂 | True | 0/40 |
| `judge-c3-f16-d3` | D=3 ⇒ 门关 | True | 0/40 |
| `r150-overgate` | r=150 ⇒ 门关 / 更外层 decline | True | 0/40 |
| `r0001-undergate` / `r0002-parent-same` | r=0.001 / 0.002 ⇒ **下门 fail-closed** | True | 0/40 |
| `r0-allminus` | r=0 ⇒ 全 `(-1,-1)` | True | 0/40 |

- **10 个用例 40/40 核都真跑到 half 臂**（每核 `g_h16_cmp > 0`）⇒ 不是"门禁绿了但分支没跑"。
- 8 个用例 0/40 是**门的正例证据**（fail-closed 生效）。
- 另外三门同刻全绿：`host_syntax_check.py` PASS（69 次对拍）、`suite_us4_sort.py` PASS（69 用例 × 各自 bn）、
  `suite_seg_sort.py` PASS（13 用例）、`_prefire_check.py --parent=v2045-csr-v4` PASS（0 err / 0 warn）。
- 交付态（`V2047_C3_BAND_PROBE` **未定义**）与诊断态（`C3DBG=1` 时定义）**都跑过 18/18 PASS**。

## 8. 本次真正抓到的两个 bug（都只有"40 核 × A/B 逐字节"能抓到）

> 本地旧门禁（`bn=1`、单条查询/核）跑这两个 bug 时 **18/18 全绿**。这正是 AGENTS §9 ⑳ 说的
> "旧路自比旧路"。记在这里给后来的包省时间。

1. **⚠️ 同址 `Cast` 会毁掉 fp32 复核平面**（本炮初版的致命 bug）。
   初版为了"零 UB 增长"，让 `c0h/c1h` 与 `c0/c1` **同址**（half 只占一半字节）。但
   `Cast(c0h, c0, al)` 是**写在 c0 自己的槽里**：前 `al/2` 个 float 被两个 half 的位型覆盖。
   而带内候选的复核恰恰要读 `c0.GetValue(li)` ⇒ 读到的是"两个 half 拼成的 float"
   （实测 li=0：期望 −2.0，读到 **−1.005859** = `(-1.875,-2.0)` 的 32 位拼接）⇒ 真命中被判否
   ⇒ 整行少命中（`lat-r0126-band` 1024 行里 **664 行不同**）。
   **判据**：把复核短路（`okc = true`）⇒ 立刻 `A==B`，把 bug 锁死在"复核输入"上；
   **修法**：`c0h/c1h` 独占槽（`+8192 B` UB），复核继续读原始 fp32 平面。
2. **⚠️ `d2h` 的 lane 下标必须带批次偏移**。half 链把第 `t` 批的 `d2` 写在 `[t·al, (t+1)·al)`，
   落点循环里的 `li` 却是**块内点号**（与 `c0/c1` 共用的那套）。只按 `li` 读 `d2` ⇒ `t>0` 时
   读的是第 0 批同一 lane。因为 `db ≤ loBits` 只作"直接放行"的快路，读错 lane **只会多放不会少放**
   ⇒ 表现为"2 % 带内的假阳性被当真命中写出去"。修法：`RadiusBandHit` 增加 `liD2 = t·al + li` 参数。

附带教训：**探针记录区必须与既有探针区错开**（本炮的 `g_c3dbg[12+…]` 被 tile 记录的 `[…0..31]`
整段覆盖，导致前两版读数全是"移位后的假值"——`okc=8` 其实是 tile 计数）。

## 9. 预期增益与**预登记判据**

（本包**未发炮**，以下全是 `[UNVERIFIED]`；发炮前必须用判题机 c3 读数替换。）

- 判题 c3 现状：**70.951 µs**（v2010 口径）/ 73.643（v626-vecfill）；`tbest = 32.367–34.610 µs`。
- **MODEL-A（保守，来自 `v637-gmfloor` 的"算术≈0"读数）**：整条向量算术只值 0.4 µs ⇒ 本炮收益 ≈ 0。
- **MODEL-B（lane 记账）**：每核 `m/B × n` = 37.4 × 16384 = **613 k lane**，链 = 6 条向量 op
  ⇒ fp32 `613k×6/64 = 57.5 k cyc`（≈32 µs） vs half `613k×6/128 = 28.7 k cyc`（≈16 µs）+ 2×`Cast`(al/64)
  ⇒ **省 ≈15.6 µs** ⇒ c3 ≈ **55 µs**（区间 **51–66 µs**，`f ≈ 1.803 GHz`）。
- **诚实结论**：MODEL-A 与 MODEL-B 差 15 µs ⇒ **这是本炮最大的不确定度**，所以：
  - **发炮判据（预登记）**：c3 **< 66 µs**（≥ 8 % 提速）才算模型成立；c3 落在 **66–69 µs** 视为噪声、
    **不许当成"接近成立"**；**c3 ≥ 69 µs 或与基线同噪声内 ⇒ 记账模型错 ⇒ 本线关闭**，不再花额度迭代。
  - **反证条件写明**：若 c3 不动而 c1/c7/c8（fp32 格）也跟着动 ⇒ 先怀疑窗口，不要当成机制兑现。
  - **收益上限**：c3 从 70.951 → 55 µs 在 `score_c` 上约 **+0.55 均分**（`0.037 分/1%`，−15 % ≈ +0.55）；
    只有 c3 一格，8 格等权 ⇒ 总分增益 ≈ +0.07 量级，但**按 §5 第 8 条，格子大小不影响是否该做**。

## 10. 与既有文档的冲突（必须先读这一条）

- `build/research/c3_us4_next/DIAG.md` 里"**整条算术链只 3.7 µs**"这条**不成立**（按 lane 记账
  应是 30 µs 量级）。该文档的 `3.7 µs` 与 `v637-gmfloor` 的 "≈0" 属于同一类"从差值反推"的读数，
  不能直接当"链的总价"。**本包的两套模型（A/B）都写出来了，不做单点断言。**
- `AGENTS.md` §0.1 的 "`c3` ≈ 70.951 µs ⇒ 127.7 k cyc/核" 仍是有效基准；`tbest` 会跑，逐格 µs 比分数可靠。

## 11. 门禁盲点（**所有本地绿都不能覆盖的**）

1. **half 臂的第一次真机编译发生在判题机上**。本地 `shim2dt.h` 只提供足量的 `half` 语义
   （POD `half` + 精确 RNE 的 `RadiusHalfFromFloat` + `CompareScalar(half)` 重载），
   **不建模**真机的 `Cast` 饱和、`ReinterpretCast`/`union` 合法性、`__fp16` 与 `half` 的区别。
   ⇒ 编译能否过，只有判题机能回答。
2. **AICore 禁 `unsigned ↔ 浮点` 强转**（AGENTS §4 第 7 条）：本包新增代码**逐条自查**
   —— `RadiusBandHit` 里 `(float)` 只作用于 `LocalTensor<float>::GetValue()`（已经是 float），
   `RadiusF32ToF16Bits` 只做位运算，`(uint32_t)li` 是**有符号→无符号**（允许），
   无一处 `(float)(<unsigned 表达式>)`。但**本地 shim 不实现这条编译器语义**，所以这只是代码审查，不是验证。
3. **`tiling_key_radius.h` 零校验**：本地 `ASCENDC_TPL_ARGS_SEL(...)` 是吞参宏。本包该文件与父包
   逐字节相同（md5 一致），所以"零校验"的风险是**父包继承来的、本包未加新风险**。
4. **`o0` 的 32 B 写粒度只在真机生效**：本包**不碰写回**（`RadiusPut2`/`qct` 一行未改），风险与父包同。
5. **UB 从 182 848 B 增到 191 040 B**（+8 192 B，仅为 `c0h/c1h` 独占槽），仍在 188 KB 的守卫内
   （`wEnd > 188*1024 ⇒ return false` 在 18 个用例上**全部未触发**，即门没有因布局而 decline）。
   余量只剩 **1 472 B** ⇒ 任何后续加 UB 的改动必须先重算这条账。
6. **`mcntH` 上取整到 128 的多余 lane**：语义上安全（§4.6），但**只有真机**能确认
   `CompareScalar` 对 `[mcnt, mcntH)` 这一段的行为与本推一致（本地 shim 是"按位写"，最宽松）。

## 12. 复现

```
python -B build\v2047_c3\make_v2047.py            # 从父包生成 7 个初始补丁（trait 修法已固化）
python -B build\v2047_c3\fix_band.py              # 追加：§8 两个 bug 的修法（必须在生成之后跑）
python -B build\v2047_c3\finalize_probe.py         # 追加：诊断宏改名 + 生成器回写
python -B build\v2047_c3\test_c3_fp16.py          # 18 用例 × 40 核 A/B 逐字节（交付态）
set C3DBG=1 && python -B ...\test_c3_fp16.py lat-r0126   # 打开带内诊断探针
python -B build\hostwin\host_syntax_check.py v2047-c3-fp16
python -B build\v2035_us4_body\suite_us4_sort.py v2047-c3-fp16
python -B build\v2035_us4_body\suite_seg_sort.py v2047-c3-fp16
python -B build\_prefire_check.py ops\radius\v2047-c3-fp16 --parent=ops\radius\v2045-csr-v4
```

**状态**：未发炮。本地 18/18 PASS ＋ 四门 PASS，`[UNVERIFIED]` 部分只有性能（§9）。
