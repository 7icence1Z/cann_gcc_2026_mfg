# SUB_COMPACT_1123 —— radius「压实段 / V→S 停顿」机制候选（只做调研，零发炮）

- 唯一只读对象：`ops/radius/v647-seggate/op_kernel/radius.cpp` 的 `RadiusGridScan`（read 工具口径 **L984–L1391**，文件共 2315 行 / 145 759 B）。
  连带读到：`GrdChunk`（L933–943）、`RadiusGridSink`（L959–969）、`RadiusPut2`（L972–980）、
  `RadiusGridScan` 的两个调用点（L1954–L1956 fp32、L1971–L1973 fp16）——闸不过即 `<DD,false>` 回
  `RadiusVecGateScan`（L533）/ `RadiusVecGateScanHalf`（L720）。
- 只读的 shim：`build/research/2dtile/shim2dt.h`。
- **本机没有 NPU / 没有 CANN / 没有编译器**。下面的时间结论一律 `[UNVERIFIED]`；唯一本地门禁是
  `python -X utf8 -B build\_suite_vec.py <包名>`（29 用例逐字节对拍，**只证语义**）。本文件**没有**新建任何包。
- 本文件不推翻任何判题机读数；只补一条 v647 自己的 NOTES §6.1 已经写着、但容易被忽略的**归因缺口**（见 §1 第 9 行）。

---

## §1 事实摘要

1. 四个 µs 格已到结构地板：入口 5.090 + prep 1.597 + 算术 ≈0 + 压实/取出/落盘 3.05。c4 `1306.156`、c5 `909.891`、c6 `415.088` µs；`tbest` `94.263 / 67.681 / 38.860` ⇒ 13.9× / 13.4× / 10.7×。
2. `v637-gmfloor`：全部向量算术 + `CompareScalar` 在 **µs 格 ≈0 µs**。⚠️ 这条只覆盖四小格（c1 类单 chunk 形状），**未覆盖 c4/c5 的 10–30 个点 chunk**；本文件不把它外推到 ms 格（外推就是推翻它的适用范围）。
3. `v645-nbdispatch`：`NB` 2048→4096/3072（chunk 数减半）只换 c4 −1.3% / c5 −1.1% ⇒ **每 chunk 的固定开销 ≈ 全时的 2.6%**，其余 97% 是「逐 (查询, chunk) 对」的钱。
4. `v641-qtile` 屏障摊薄 ≈1%（**外层**屏障，每 chunk 一次、已被 QM≤512 摊薄）；`PIPE_ALL`→flags 0.08 ⇒ **外层**屏障族已闭，但**内层**（每查询一次）屏障从未被单独测过。
5. `v647-seggate`：整段 `GatherMask(al)` → 掩码字标量门 + 只压非空 64 段 ⇒ c4 −3.1% / c5 −2.8%（判题机读数，成立）。
6. 但 v647 `NOTES.md` §6.1 自己写着：**当轮未派发的格（c1/c7/c8/c3）也齐降 3.1~3.9%，只有 c2 +0.1%** ⇒ “3% 是包还是机器”未定；其中过半可能是当轮机器抖动。⇒ 本族的**真实上限仍未知**，任何新候选的判据必须自带归因（只影响 c4/c5 的格子才能在读数上自证）。
7. `v646`（`WholeReduceMax` 出段门）判题机 WA：该指令落点 2/8 未定（本仓 `v639` L657-658 明确「两种都读」）⇒ **任何只读单一落点的写法必炸**；本地 shim 的 `FPGATE_LAND` 默认 8，故本地全绿对这件事零信息。
8. 读代码得到的三个**未被利用的既有事实**：
   ① **L1281 的 `PipeBarrier<PIPE_V>()` 与下游屏障「背靠背」**：`!segGate` 支在 L1300 还有一次 `PIPE_V`、`segGate` 支在 L1322 有一次 `PIPE_ALL`，两者之间只有一次 `qct.GetValue`（读 `oQCT` 标量槽，**不是 CompareScalar 的落点**）⇒ 这次向量排空是纯冗余（每对一次）。
   ② **`oIX`（L1010，`NB*4` B，64 B 对齐）在 v427 之后是死槽**（L1011 只用 `(void)oIX;` 标记）⇒ 这是唯一「零布局位移」就能拿到的 scratch（NB=2048 时 8192 B = 32 × 64 个 int32 落点）。
   ③ `oMK = 0` 且 `LV_MK = ((NB/8+32)+31)/32*32`（NB=2048 ⇒ 288 B；NB=512 ⇒ 96 B）⇒ 掩码起始地址恒 64 B 对齐，`NB>>6` 个 int64（2048 ⇒ 32 项 / 256 B）完全落在槽内。

### §1.2 shim2dt.h 签名清单（`build/research/2dtile/shim2dt.h`）

| API | 行 | 签名（逐字） | 备注 |
|---|---:|---|---|
| `Duplicate` | 163 | `Duplicate(LocalTensor<T> dst, T v, uint32_t count)` | — |
| `Gather` | 230 | `Gather(LocalTensor<T> dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& srcOffset, uint32_t srcBaseAddr, uint32_t count)` | `srcBaseAddr`/`srcOffset` **字节域**（L227） |
| `WholeReduceMax` | 251 | `(dst, src, const uint64_t* mask, int32_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride, int32_t srcRepStride)` | 位掩码形态；落点由宏 `FPGATE_LAND`（默认 **8**，L31-32）决定 |
| `WholeReduceMax` | 277 | `(dst, src, uint64_t count, uint8_t repeatTimes, int32_t dstRepStride, int32_t srcBlkStride, int32_t srcRepStride)` | 计数形态（pinv:344 形态） |
| `ReduceMax` | 299 | `(LocalTensor<T> dst, const LocalTensor<T>& src, const LocalTensor<T>& tmp, int32_t mask, int32_t repeat, int32_t srcRepStride, bool calIndex = false)` | `srcRepStride` 单位 = 32 B 块 |
| `CompareScalar` | 337 | `(LocalTensor<uint8_t> dst, const LocalTensor<float>& src, float scalar, CMPMODE m, uint32_t calCount)` | 5 参 |
| `GatherMask` | 385 | `(LocalTensor<T> dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& mask, bool srcMode, uint32_t calCount, GatherMaskParams, uint64_t& selectCnt)` | `static_assert`：dst/src 必须 `int32_t`（L388-392） |
| `CreateVecIndex` | 403 | `(LocalTensor<T> dst, T startValue, uint32_t calCount)` | `T` 由 startValue 推出，必须 `int32_t` |
| `Brcb` | — | **shim 无** | 未定义 |
| `Transpose` | — | **shim 无** | 未定义 |
| `Sort` | — | **shim 无** | 未定义 |
| `MrgSort` | — | **shim 无** | 未定义 |

`GatherMaskParams { uint8_t src1Pattern; uint8_t src0BlockStride; uint16_t src0RepeatStride; uint16_t src1RepeatStride; }`（L359-364），现网调用一律写 `{1, 1, 0, 0}`。

---

## §2 候选 1 —— 删掉 L1281 的冗余向量排空（每 (查询, chunk) 一次）

### 2.1 补丁草稿

**位置：L984–L1391 的 `RadiusGridScan` 内，删除 L1281 整行。** 不改任何布局、不新增 API、不新增缓冲。

L1280–L1282 现在是：

```cpp
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();                       // <-- L1281：删这一行
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
```

删除后（等价改写，便于回滚，也可直接删行）：

```cpp
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                // [SUB_COMPACT_1123] 删掉原 L1281 的 PipeBarrier<PIPE_V>()：
                //   两条下游路径各自都有「读掩码前」的屏障 ——
                //     !segGate  -> L1300 PipeBarrier<PIPE_V>()
                //      segGate  -> L1322 PipeBarrier<PIPE_ALL>()
                //   中间只有 qct.GetValue（oQCT 标量槽，与 mk8 无别名）⇒ 本次排空是纯冗余。
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
```

**为什么两条下游都盖得住（必须逐条核）**：
- `if (!segGate)`（L1283）分支：L1300 `PipeBarrier<PIPE_V>()` 无条件执行，紧接着 L1302 `GatherMask` 才读 `mk8`。✔
- `else`（L1316）分支：L1322 `PipeBarrier<PIPE_ALL>()` 无条件执行，L1326 才标量读 `mkw`（同一块 `oMK`）。✔
- 只有 `cntq.GetValue` 夹在中间，它读 `oQCT`（L1020 分配的独立槽），`CompareScalar` 写的是 `oMK`（L1004）。✔ 无别名。
- WAR 侧：下一轮 `q` 的 `Adds(d2, c0, -yy0, al)`（L1270）覆写 `d2`，而上一条 `CompareScalar` 还在读 `d2`。两者同在 V 流水、按发射序执行 ⇒ 硬件顺序保证 WAR，不需要额外屏障。

### 2.2 机制（省什么）

省的是**停顿**，不是 lane：每 (查询, 点 chunk) 对少一次向量流水排空。c4 每核算 10 个 chunk（n∈[16384,24576)/2048）、c5 每核算 30 个（n∈[57344,65536)/2048），每对一次 ⇒ c4/c5 的内层排空次数是**万级**。
预期量级反算 `[UNVERIFIED]`：c4 = 1306 µs、若 `m≈3.3e4`（由 c4 与 c5 的 pass 比 6:9 反解，**不是实测**）⇒ 每核 16.5k 对、142 cycle/对；一次排空按 10–30 cycle ⇒ 7–21% 面值，按 AGENTS §5「语句数不是时间」的兑现率打折后给 **−3% ~ −8%（c4）/ −2% ~ −6%（c5）**。

### 2.3 预登记判据 `[UNVERIFIED]`

| 用例 | v647 µs | 期望 | 判据 |
|---|---:|---|---|
| c4 | 1306.156 | **−3% ~ −8%**（< 1267） | 命中 ⇒ 内层屏障是价，C3 值得做 |
| c5 | 909.891 | **−2% ~ −6%**（< 892） | 同上 |
| c1 / c7 / c8（µs 格） | 8.770 / 9.120 / 7.583 | **−0.5% ~ −1%**（每对只有 1 个 chunk，剂量小） | **必须显著小于 c4/c5 的降幅** |
| c3 | 70.148 | −1% ~ −3% | 同上 |

**剂量-响应是这条实验的主判据**：本改动对**全部** `RadiusGridScan` 的格子生效，唯一不同的是「每核对数」。
⇒ 若 Δ% 随每核对数单调放大（c5/c4 > c3 > c1/c7），机制成立；
⇒ 若 8 格又出现 v647 §6.1 那种**齐降 3%**（c2 也不动），那是**当轮机器**，不是本包 —— 这时必须用同二进制重发一次把归因钉死，不许当成收益。
**反证条件**：c4 与 c5 同时落在 ±2% 内 ⇒ 「内层向量排空」不计价 ⇒ 本夜关掉所有「少屏障」路线，并且 C3 直接撤销（C3 只省屏障）。

### 2.4 真机风险

1. **零新 API、零布局位移、零 UB 请求**（唯一风险最低的一条）。风险只剩「屏障到底在挡什么」这一条语义判断，上面已逐条核过别名与 WAR。
2. 真机若不认「V 流水内按序 ⇒ WAR 自动成立」（例如编译器把两条 V 指令拆到不同同步域），症状是**偶发 WA**（读到上一查询的 d2 尾巴）而不是 RE。⇒ 首格必须看 c4/c5 的 precision 是否 1，不能只看快慢。
3. 本地 `_suite_vec.py` 是**逐字节对拍**，它能抓「掩码内容错」，但**抓不到流水竞争**（shim 无并发模型）⇒ 本地 PASS 对这一点零信息（AGENTS §7 已登记）。
4. 栅栏陷阱：**不要把这次删除改成「条件化屏障」**（例如只在 `nvu==NB` 时插），v647 已经踩过「屏障写进数据相关分支」这条；本次是纯删除，分支结构一字不动。

---

## §3 候选 2 —— 段门改 64 位视图：每 (查询, chunk) 的掩码标量读 64 → 32

### 3.1 补丁草稿

**位置 A：L1321 之后插入 2 行。**

```cpp
                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    // [SUB_COMPACT_1123] 同址 64 位视图：一次 GetValue 读两个相邻掩码字
                    LocalTensor<int64_t>  mkw64(TPosition::VECCALC, oMK, (uint32_t)(NB >> 6));
                    (void)mkw;      // 门改走 mkw64 后 mkw 无消费者（保留声明以少动一行）
```

**位置 B：改写 L1326 一行。**

```cpp
                        // 原：if ((mkw.GetValue((uint32_t)(s * 2)) | mkw.GetValue((uint32_t)(s * 2 + 1))) == 0u) { continue; }
                        if (mkw64.GetValue((uint32_t)s) == 0) { continue; }
```

字节/位判据（逐条可证）：
- UB 小端 ⇒ `mkw64[s]` 低 32 位 = `mkw[2s]`、高 32 位 = `mkw[2s+1]`（**与本仓 v429 L1119 同一句已证话**：`ix64.SetValue(k)` 落字节 `[8k,8k+8)`、低 32 位 = 项 2k）。
- 判据仍是「两字 OR == 0」⇔「int64 == 0」，**与掩码 bit 位序无关**（v647 的这条安全性原样保留）。
- 范围：`nseg = al>>6 ≤ NB/64`，读字节 `[8s, 8s+8) ⊆ [0, NB/8) ⊆ [0, LV_MK)`（NB=2048：256 ≤ 288；NB=512：64 ≤ 96）⇒ 不越界。`oMK` 恒 64 B 对齐 ⇒ int64 视图对齐。

### 3.2 机制（省什么）

省**标量读次数**（=「每对的 lane 工作量」在门这一段的标量侧）：每对的段门从 `2 × nseg` 次 UB 标量读 + 32 次 `|` 运算，降到 `nseg` 次读 + 32 次判零，即 **64 → 32 次/对**（NB=2048）。
不变量：压实次数、GatherMask 次数、屏障次数、输出顺序全部一字不动 ⇒ 这是纯减法，不是新分支。
预期 `[UNVERIFIED]`：c4 每核 16.5k 对 × 32 次省 = 0.53 M 次标量读；按 1–3 cycle/次（紧循环、可与向量重叠）⇒ 0.5–1.6 M cycle 面值、相对 c4 的 ~2.35 M cycle 若全额兑现是 20%+，**但兑现率极低**（标量读与向量链大量重叠）⇒ 给 **−1% ~ −4%（c4）/ −1% ~ −3%（c5）**。

### 3.3 预登记判据 `[UNVERIFIED]`

| 用例 | v647 µs | 期望 | 判据 |
|---|---:|---|---|
| c4 | 1306.156 | **−1% ~ −4%** | ≥2% 才算机制成立；±2% 内 ⇒ 门读不计价 |
| c5 | 909.891 | **−1% ~ −3%** | 同上 |
| c1/c2/c3/c6/c7/c8 | 8.770 / 6.900 / 70.148 / 415.088 / 9.120 / 7.583 | **必须逐格与 v647 同值**（±0.5%） | 这些格 `segGate` 为假 ⇒ 代码路径逐条相同。**它们若也动了，就是当轮机器/布局，本发读数作废** |

**自带归因**：只有 `segGate` 为真的格子（c4/c5）走新代码 ⇒ 这正是 v647 缺的那半个实验。
**反证条件**：c4/c5 在 ±2% 内但 c1/c3/c6 同值 ⇒ 「掩码字标量读」不是价；若连 c1/c3/c6 也一起动 ⇒ 归因失败，先同二进制重发。

### 3.4 真机风险

1. **`LocalTensor<int64_t>::GetValue` 从未上过真机** —— 本仓 `ops/radius/v383-wsink2/op_kernel/radius.cpp` L947 写着这句话（原文：“且 `LocalTensor<int64_t>::GetValue` 从未上过真机”）。**`SetValue` 上过**（v429，真机 8/8 Pass），但 `GetValue` 是另一条路径。⇒ 首格可能出现编译错或 RE。
   退路：`uint64_t` 视图**不要**用（AGENTS/第 146 炮：AICore 禁 unsigned 与浮点混用，`ShimIdxTensorOk` 只放行 `int32_t`）；若 int64 `GetValue` 不通，本候选整条作废，回到 2×uint32。
2. UB 对齐：`oMK = 0`、`LV_MK` 已按 32 B 取整并留 `+32` 余量 ⇒ 安全；但**不许**把 `mkw64` 的长度写成 `LV_MK/8`（那会多读 4 项越过槽尾）。
3. 位序：本改动**不碰**位序（只判零）。若有人顺手把门改成「读第一个置位 bit 当下标」，那就会撞上 v350 登记的「掩码 32 位字位序从未测出」⇒ 必炸。
4. 屏栅陷阱：`mkw64` 与 `mk8` **同址**（`oMK`）⇒ 任何「以为换了一个缓冲」的后续改动（例如拿 `mkw64` 当 scratch 写）会毁掉掩码。注释必须写死「同址只读」。

---

## §4 候选 3 —— 段门后「一次屏障 + 多段压实」：每对 V→S 从 1+n_nonempty 降到 2

### 4.1 补丁草稿

**位置：整段替换 L1321–L1342（`else` 分支里从 `LocalTensor<uint32_t> mkw...` 到段循环结束）。** 落点复用死槽 `oIX`，**不动 UB 布局**（`oIX` 本来就占着 `NB*4` B）。

```cpp
                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    PipeBarrier<PIPE_ALL>();             // 原 L1322，原样保留：V(CompareScalar) 写完掩码 → 标量读掩码字
                    const int32_t nseg = (int32_t)(al >> 6);
                    // ===== [SUB_COMPACT_1123 · C3] 先只收集「非空段号」，把压实挪到一次屏障之后 =====
                    //   落点复用 oIX（L1010 的死槽，NB*4 B，64 B 对齐）：最多 8 个 64 项 int32 槽
                    //   = 8*256 B = 2 KB <= 8192 B（NB=2048）⇒ 零布局位移、零额外 UB 申请。
                    int32_t seg[8];
                    int32_t ns = 0;
                    bool    over = false;
                    for (int32_t s = 0; s < nseg; ++s) {
                        if ((mkw.GetValue((uint32_t)(s * 2)) | mkw.GetValue((uint32_t)(s * 2 + 1))) == 0u) { continue; }
                        if (ns >= 8) { over = true; break; }
                        seg[ns++] = s;
                    }
                    uint64_t sv[8];                 // 每段的 selectCnt
                    if (!over) {
                        for (int32_t i = 0; i < ns; ++i) {           // 阶段 2：连发，中间不插屏障
                            const int32_t s = seg[i];
                            LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 64) * 4u), 64u);
                            LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 8)), 2u);
                            LocalTensor<int32_t>  sl   (TPosition::VECCALC, (uint32_t)(oIX  + (uint32_t)i * 256u), 64u);
                            GatherMask(sl, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 64, {1, 1, 0, 0}, sv[i]);
                        }
                    }
                    PipeBarrier<PIPE_ALL>();        // 无条件一次：全部 V(GatherMask) 写完 → 标量读 sv[]/sl
                    if (over) {
                        // fail-closed：非空段 > 8 ⇒ 逐字退回 v647 的逐段路径（含它自己的屏障）
                        for (int32_t s = 0; s < nseg && cntq < kk; ++s) {
                            if ((mkw.GetValue((uint32_t)(s * 2)) | mkw.GetValue((uint32_t)(s * 2 + 1))) == 0u) { continue; }
                            LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 64) * 4u), 64u);
                            LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 8)), 2u);
                            uint64_t selv = 0;
                            GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 64, {1, 1, 0, 0}, selv);
                            PipeBarrier<PIPE_ALL>();
                            int64_t nh = (int64_t)selv;
                            if (nh > 64) { nh = 64; }
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                if (!(a.ignSame && g == qbase + q)) {
                                    RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                    ++cntq;
                                }
                            }
                        }
                    } else {
                        for (int32_t i = 0; i < ns && cntq < kk; ++i) {  // 阶段 3：一次屏障之后读完
                            int64_t nh = (int64_t)sv[i];
                            if (nh > 64) { nh = 64; }
                            LocalTensor<int32_t> sl(TPosition::VECCALC, (uint32_t)(oIX + (uint32_t)i * 256u), 64u);
                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                                const int64_t g = nbase + (int64_t)(sl.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                                if (!(a.ignSame && g == qbase + q)) {
                                    RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                    ++cntq;
                                }
                            }
                        }
                    }
```

顺序等价性：段号升序收集（`s` 递增）、段内位序不变（`GatherMask` 保序压实）、消费按 `seg[]` 顺序 ⇒ `g` 序列与基线逐位相同 ⇒ `first-K` 截断结果相同（`cntq < kk` 守卫原样保留）。
屏障**无条件执行一次**（`over` 支也会多一次，罕见路径，无害）：这是刻意的——**屏障不许写进数据相关分支**（v647 的教训面）。

### 4.2 机制（省什么）

省的是 **V→S 停顿次数**：v647 的 segGate 支每对是 `1`（门，L1322）+ `n_nonempty`（每段 L1332）次全流水排空；本候选是 `2` 次（门 + 一次合并）。
v647 的预期是「非空段 ≪ 32」，即使按 `n_nonempty = 2~4` 算，每对也少 1~3 次排空。另外它还顺带把 `sel.GetValue` 的标量读从「散在多次屏障之间」变成「一次屏障后连读」，标量流水更好排。
预期 `[UNVERIFIED]`：**−2% ~ −6%（c4）/ −1% ~ −4%（c5）**。**但有一个致命前提**（见 4.4 第 1 条）：如果真机 `GatherMask` 的第 7 参出参本身内含一次隐式同步，那么“连发”根本发不出去，本候选只能省掉显式 `PipeBarrier<PIPE_ALL>` 的那一半，收益对折到 **−1% ~ −3%**。

### 4.3 预登记判据 `[UNVERIFIED]`

| 用例 | v647 µs | 期望 | 判据 |
|---|---:|---|---|
| c4 | 1306.156 | **−2% ~ −6%** | ≥2% 才算成立 |
| c5 | 909.891 | **−1% ~ −4%** | 同上 |
| c1/c2/c3/c6/c7/c8 | 同 §3.3 | **必须与 v647 同值（±0.5%）** | `segGate` 为假 ⇒ 逐条相同；动了就是当轮机器 |

**反证条件**：c4 与 c5 同时落在 ±2% 内 ⇒ **屏障真便宜**，这时它与候选 1 的反证相互印证，本族整族关死（这正是 v647 NOTES §4 自己写的那条“反证 ⇒ 本夜不再发任何压实/门/屏障类变体”）。
**与候选 1 的耦合**：候选 1 已经删掉一次内层排空。若候选 1 先落地并把 c4 打下 5%，候选 3 的边际收益会明显变小 ⇒ **必须先跑候选 1、再决定候选 3**，不许两刀一起发（那会把两个屏障读数搅在一起）。

### 4.4 真机风险

1. **最大风险：`GatherMask` 的出参语义**。现网写法是 `uint64_t selv = 0;` 一个**栈**标量（v352/v358/v647 都这样、真机跑过）⇒ `uint64_t&` 绑栈变量这条形态本身是证的。但本候选要 8 个**存活的**（`sv[i]`）且中间不让标量读 ⇒ 若框架在 `GatherMask` 返回时就做隐式 V→S 回读，“连发”会退化成串行（**只是变慢，不会错**），若框架要求出参落在 UB 而非栈，则可能 RE。**退路：改成 8 个独立命名变量 `sv0..sv7` + `switch(ns)` 展开，或者干脆放弃候选 3。**
2. **`oIX` 槽复活**：`oIX` 在 v427 之后只剩 L1011 的空转 `(void)oIX;`，本候选给它加上了消费者 ⇒ 应把 L1011 那行**改成注释**（留着也无害：`(void)` 是纯抑制，不是定义；但会误导后来人以为它仍是死槽）。**绝对不要**为了让“槽”更干净去调 `cur` 的顺序：那会一次性改掉所有槽地址（L1044/L1104/L1142 三条注释反复警告过）。
3. **`oIX` 与 `oIXB` 不是同一个槽**（L1010 与 L1012 各 `NB*4` B）。落点必须在 `oIX`、源在 `oIXB`：`GatherMask` 的 `dst` 与 `src0` 若重叠会读出脏值。写代码时用 `oIX`/`oIXB` 符号，不要用“下一个槽”的算术。
4. **`over` 阈值 8 是真实性能拐点吗？** 命中稠密的 chunk（点数少而 r 大）会让 `ns` 冲到 8 ⇒ 退回老路，行为正确但会多付一次无条件屏障。dense 格（c3 之类）走 `!segGate`，不受影响；c4/c5 上非空段预期 ≪ 8。
5. **多发出的 `GatherMask`**：阶段 2 不知道 `cntq` 会不会提前收满，最多多发 7 次 `GatherMask(64)` ⇒ 稠密 chunk 上有额外 lane 税（只在 `ns` 接近 8 时）。
6. 本地门禁的边界：`_suite_vec.py` 的 shim 里 `GatherMask` 是「按掩码压实 + `selectCnt` 出参」，**它不模拟屏障**，所以“合并屏障”的正确性它证不了；它能证的只是「压出来的序列一样」。⇒ 本地 PASS 必须配一次**正控**（把 `segGate` 强制为真跑 29 用例，v647 的 gate② 就是这么做的）。

---

## §5 三者对比

| | 省什么 | 影响哪些格 | 预期 `[UNVERIFIED]` | 新 API / 形态风险 | 布局风险 | 本地能证什么 | 归因是否自带 |
|---|---|---|---|---|---|---|---|
| **C1 删 L1281** | 每对 **1 次向量排空** | 全部 `RadiusGridScan` 格（c1,c3,c4,c5,c6,c7,c8） | c4 −3~8% / c5 −2~6% | **零新 API**；只赌「V 流水按序 ⇒ WAR 自动成立」 | 无（不新增、不改地址） | 29 用例逐字节（但**证不了**流水竞争） | **不自带**（但可用剂量-响应自证：Δ% 应随每核对数放大） |
| **C2 64 位段门** | 每对 **32 次 UB 标量读**（64→32） | 仅 c4/c5（`segGate`=true） | c4 −1~4% / c5 −1~3% | **`int64 GetValue` 从未上真机**（v383 L947 明载），可能编译错/RE | 同址只读，地址不变 | 29 用例 + 强制 `segGate` 正控 | **自带**（c1/c3/c6 是天然对照） |
| **C3 一次屏障多段压实** | 每对 **V→S 次数 1+n → 2** | 仅 c4/c5 | c4 −2~6% / c5 −1~4%（若出参内含隐式同步 ⇒ 对折） | `uint64_t&` 绑数组元素 + 8 个活出参，**未证形态** | 复用死槽 `oIX`，**零位移**；但需删 L1011 的 `(void)` | 同上（但 shim 无屏障模型，**核心机制本地证不了**） | **自带** |

共同前提（三条候选共有的天花板，必须先认）：
- 「每对 97% 的钱在逐对工作里」（v645），而 c5 是 `DD=3 + fp16` ⇒ 每对 **8 条算术 + 1 次 `CompareScalar` = 9 趟 2048 lane**；c4 是 `DD=2 + fp32` ⇒ 6 趟。算术表达式已是最小形（`(dx²+dy²)+dz²` 逐位同序），**FMA 融合是封线**（单次舍入改末位 ⇒ 必 WA）⇒ **这三条候选动的都是“9 趟之外”的那一小块**，理论上限就是 1/9 ~ 1/6 的向量时间，v647 已经吃掉一部分。
- ⇒ 三者都不解决 c4/c5 的**量级**问题。要把 13.9×/13.4× 打成个位数，只有「少扫点」（空间侧整族，见 AGENTS §0.2 仍未闭）或「查询维向量化」。**本文件不越界去提那两条**，但 §6 的推荐必须把这个天花板写清楚。

---

## §6 我建议先做哪个

**先做候选 1（删 L1281）。**

一句话理由：它是**唯一一条零新 API、零布局位移、零 UB 申请、且能被「剂量-响应」自证归因**的纯删除——花 1 行换两个读数：既量出「内层向量排空」到底值几个百分点（这是 C3 的全部价值所在，也是 v641 那条“屏障≈1%”从未覆盖的空白），又能顺手把 v647 §6.1 那个“3% 是包还是机器”的归因缺口一起钉死。若它落在 ±2% 内，则按 v647 NOTES §4 自己的反证，**压实/门/屏障整族当夜关死**，不必再花 C2/C3 的两发额度。

配套要求（不做就不发）：
1. 先过 `python -X utf8 -B build\_suite_vec.py <包名>` 29 用例（默认派发 **+** 强制 `segGate` 为真的正控，两条都要 0/29）。
2. 读数必须与**同夜重发的 v647 基线**逐格比（AGENTS §5.5），不许拿 19:39 那一发当基线。
3. 结果报账要同时给「逐格 Δ%」和「每核对数」，否则剂量-响应判据作废。
