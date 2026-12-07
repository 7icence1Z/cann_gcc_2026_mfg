# v2411-c4hitrep —— 「逐命中机械」边际价目探针（**PASS 型仪器，不是优化包**）

> 一句话：把 `RadiusGlobalCSR` 阶段 5/6 里**逐命中机械**那一段（`GatherMask` 压实之后：
> 计数回读 → 逐命中下标取出 → 落槽/组装 → 写回前的准备，**连整行写回本身**）
> **原封不动再跑一遍**，结果**全部丢弃**；34/34 逐字节相同是硬证。
> 判题机上的 Δµs 就是「这一段的边际价」，用来回答 lead 的收口问题：
> **c4/c6 的 79 % 串行时间在不在"逐命中机械"里。**
> 预期判据与读法见 §7（**发炮前已写死，读出不改**）。

---

## 0. 判读速览（先读这一页）

| 量 | 父包 `v2335-us4-fma` | 本包 | Δ |
|---|---|---|---|
| c4 `总计`（40 核指令合计） | 73428 | 82055 | **+8627** |
| c4 其中 `GatherMask` | 7585 | 15159 | **+7574** |
| c4 其中 `Duplicate` | 7871 | 8924 | **+1053** |
| c4 其余 12 类原语 | — | — | **全 0**（逐项见 §5） |
| c4 `lane`/核 | 722992 | 815869 | **+92877** |
| c6 `总计` | 76837 | 76872 | **+35** |
| c6 `lane`/核 | 378923 | 379128 | **+205** |

**两条一句话结论（读判题之前就能写死）**

1. **`Δ总计 == ΔGatherMask + ΔDuplicate` 精确成立**（c4：7574 + 1053 = 8627），
   而且 `ΔDuplicate = 1053 = 批数 B`、`ΔGatherMask = 7574 = 臂内查询数 Σnb`。
   ⇒ 复跑的**执行次数就是设计里的次数**，不是"编译进去了没跑"（`v2390` 那种假绿的对面）。
2. **c6 的逐命中机械不在本包的靶心上，而且这是实测结论不是猜测**：
   同一个 `spOK` 计数器在判题形状上 c4 = `spok=1047`（= 全部 cell）、c6 = `spok=2`（= 几乎全不是）。
   ⇒ **c4 走 `GatherMask` 压实臂，c6 走 `else`（逐命中标量插入排序）臂**。
   本包 hunk ① 被 `spOK` 门控 ⇒ **对 c6 只是"写回复跑"这一个半段**（c6 `Δ总计` 仅 +35），
   这使 c6 成为一把干净的**负对照/半段价尺**：hunk ① 若在 c6 上也大动，就说明门控没生效。

> ⚠️ **因此本包不能在同一把尺子上同时给 c4/c6 定价**，预登记的读法表见 §7.3（已按这个结构改写过）。

---

## 1. 血统与文件

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2335-us4-fma`（父包 `op_kernel/radius.cpp` md5 `6c4387b2b496c7750af718932ce9b9d9`，6102 行） |
| 本包 kernel | md5 `845b5242bf2ade555e55a8dec0938a75`，6160 行（+58 行 / +4292 B） |
| 唯一变量 | `op_kernel/radius.cpp` 里**两处**插入（见 §2），其余 3 个文件逐字节 = 父包 |
| 4 文件合计 | 372577 B（< 399 360） |
| 换行 / BOM / U+FFFD / 控制字符 | CRLF=0 / 无 / 无 / 无 |
| workspace | 0（未动 host，`GetWorkspaceSizes(1)[0] = 0` 原样） |
| 新增编译期/运行期门 | 只有一处 `if (DD == 2)`（编译期常量；`DD==3` 档只剩 hunk ②）与 `spOK` 臂本身 |
| 判题发炮 | **未发**（本包由 lead 决定发不发） |

唯一变量为什么是"两处"而不是一处：逐命中机械在阶段 5/6 里是**两段**——
① `spOK` 臂的「压实 + 计数回读 + 落槽」（§2 块 A），② 批尾的「整行写回」（§2 块 B）。
两段之间夹着 `else` 臂与 `PIPE_ALL`，**不能合并成一块**（否则会把 `else` 臂也复跑，包就不止一个变量）。
"两段一起复跑"才是对 lead 问题（"逐命中机械这一段值多少"）的那个对象；
只复跑 ① 会漏掉"写回"这个最可疑的串行项，只复跑 ② 会漏掉"压实"。
⇒ 复合但不可拆，理由写在这里，不是事后补的。

---

## 2. 被复跑的那一段（**父包逐字**，行号 = 父包 raw-LF 行号）

### 2.1 块 A：`spOK` 臂（父包 L5217–L5243）

```
                    if (spOK) {
                        // ===== [v2091 · QBT] 批内 `nb` 条查询的 `GatherMask` **一次发完 + 一次 V→S** =====
                        //   落点 = `u.dd[tq*as)`：槽宽 `as ≥ al` ⇒ 单次写入 ≤ al 不越槽；`nb*as = w ≤ pcap` ⇒ 不越 u.dd。
                        //   预填 `-1.0f` ⇒ `Cast` 的 `[cnt, nc8)` 天然为 -1，免掉批尾标量补 -1 的第二道 V→S。
                        Duplicate(u.dd, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();
                        uint64_t nhv[16];
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                       true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]);
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                            const int32_t nhx = (int32_t)nhv[tq];
                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                            const int32_t nc8 = (cnt + 7) & ~7;
                            if (nc8 > 0) {
                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                            }
                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
```

### 2.2 块 B：批尾整行写回（父包 L5350–L5372）

```
                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读
                    if (!kW) {
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        if (kW && kScal) {
                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);
                        } else if (kW) {
                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                        } else {
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                    }
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                    q += nb;
```

### 2.3 插入的复跑代码（逐字，`[v2411 · HITMECH]` 标记）

```
                        // ===== [v2411 · HITMECH] 逐命中机械复跑①：压实 + 计数回读 + 逐命中落槽 =====
                        //   结果全部丢弃 ⇒ 真链的 `Duplicate(u.dd,-1,w)` + `GatherMask` 把 [0,w) 逐位复原。
                        //   唯一新落点 = `u.ppz` 的 `D=2` 死区（[oPZ + 5*pblk*4, oPJ) = 1 536 float，
                        //   起始字节 oPZ + 10 240 = 89 088，32 B 对齐）；`kk8 <= 64` ⇒ 只用前 256 B。
                        //   `pCN[qi] = cnt` 同址同值重写。口径 = 这一段 + 它自己的 1 道 `PIPE_ALL`。
                        if (DD == 2) {
                            Duplicate(u.dd, -1.0f, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            LocalTensor<int32_t> ddI2 = u.dd.template ReinterpretCast<int32_t>();
                            LocalTensor<int32_t> dz2 =
                                u.ppz.template ReinterpretCast<int32_t>()[(uint32_t)(5 * RadiusCsrUB<DD>::pblk)];
                            uint64_t nhv2[16];
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                GatherMask(ddI2[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                           u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                           true, (uint32_t)al, {1, 1, 0, 0}, nhv2[tq]);
                                if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                            }
                            PipeBarrier<PIPE_ALL>();      // 与真臂同构：整个批一次 V→S
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                const int64_t qi2 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                                const int32_t nhx2 = (int32_t)nhv2[tq];
                                const int32_t cnt2 = (nhx2 < (int32_t)kk) ? nhx2 : (int32_t)kk;
                                const int32_t nc82 = (cnt2 + 7) & ~7;
                                if (nc82 > 0) {
                                    Cast(dz2, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc82);
                                }
                                pCN[(uint32_t)qi2] = (float)(int32_t)cnt2;
                                if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                            }
                            PipeBarrier<PIPE_V>();        // 复跑的 `Cast` 读 u.dd -> 真链的 `Duplicate` 写 u.dd
                        }
```

```
                    // ===== [v2411 · HITMECH] 逐命中机械复跑②：整行写回原样再跑一遍 =====
                    //   同址同值：`qi` 来自同一份 `u.qif`、源同一份 `u.row32/row64`
                    //   ⇒ 写出的字节与真链写出的逐字节相同（幂等重写）。
                    {
                        if (!kW) {
                            Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                            PipeBarrier<PIPE_V>();
                        }
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            if (kW && kScal) {
                                RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);
                            } else if (kW) {
                                RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);
                                DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],
                                            {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});
                            } else {
                                DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                            {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                            }
                        }
                        SetFlag<HardEvent::MTE3_V>(0);
                        WaitFlag<HardEvent::MTE3_V>(0);
                    }
```

---

## 3. 为什么 34/34 逐字节相同（**结构性证明**，不是"跑了一遍没炸"）

| 复跑写入的东西 | 谁把它抹掉 / 为什么等价 |
|---|---|
| `Duplicate(u.dd, -1.0f, w)` | 真链**第一句**就是同一句（父包 L5221），把 `[0, w)` 整段重铺 `-1.0f` |
| `GatherMask` 压进 `u.dd[tq*as, …+al)` | 真链的 `GatherMask` 对**同一槽同一长度 `al`** 重写一遍；复跑写的每个 lane 都被覆盖 |
| `Cast(dz2, u.dd[tq*as], nc82)` | 落点改到 `u.ppz` 的 `D=2` **死区**（见下），真链从不读该窗口 |
| `pCN[qi] = (float)(int32_t)cnt` | `qi` 取自同一份 `u.qif`（复跑没动它）⇒ **同址同值**重写 |
| 块 B 的 `Cast(u.row64(), u.row32, …)` | 同址同值（`u.row32` 未变、`u.row64` 上一轮真链已写成同样的值） |
| 块 B 的 `DataCopyPad(gO1/gST[qi*…], …)` | `qi`/源/长度全同 ⇒ 写出的字节与真链写出的**完全一样**（幂等重写） |

**死区的算术（逐字来自父包 L3648–L3653 的布局注释与 `cidIOff`）**

- `DD == 2` 时 `u.ppz` = `[oPZ, oPJ)` = `[78 848, 95 232)` B = 16 KB，其中
  `cidA..cidE` 五个 `pblk` 平面占 `[78 848, 89 088)`（`cidIOff = (DD == 2) ? oPZ : …`）。
- ⇒ 真正空着的是 **`[89 088, 95 232)` = 6 144 B = 1 536 float**。
- 复跑 `Cast` 的落点取 `ppz[5 * pblk]` = 浮点偏移 2 560 = **字节 89 088**
  （`89 088 = 32 × 2 784` ⇒ 32 B 对齐 ✓，满足写粒度纪律）；长度 `nc82 ≤ kk8 ≤ 64` lane
  ⇒ 只用 **[89 088, 89 344)** = **256 B**，占死区的 1/24。
- 容器：`u.ppz` 自身 `pcap = 4 096` float ⇒ 偏移 2 560 + 64 ≤ 4 096 ✓ 不越 `u.ppz`。
- `DD == 3` 时 `ppz` 是**活数据**（z 坐标）⇒ 该路径被 `if (DD == 2)` **编译期**挡死，`DD==3` 档只跑块 B。
- `al ≤ nmax = 1 024`（`DD==2`）、`nb ≤ TbB ≤ 16`、`w = nb*as ≤ pcap` 全是父包既有不变量，
  复跑一个字都没放宽 ⇒ **没有新的越界面**（这是 `v2403` 用过的同一套论证）。

---

## 4. 口径表：**复跑了什么、跳过了什么**（lead 要求的"逐字说明"）

| 阶段 5/6 的构件 | 本包处理 | 依据 |
|---|---|---|
| ① 距离链（`Adds×nb / Mul / Add` + 5 道 `PIPE_V`） | **跳过** | 已由 `v2403-recheckrep` 单独定价（**本机估算** 4.75 %；该包已建未发，**无判题读数**） |
| ② `CompareScalar` 掩码 | **跳过** | `v2403` 的口径之外，**本机估算** 0.95 % |
| ③ `Duplicate(u.dd, -1.0f, w)` 压实前预填 | **复跑**（块 A） | 它是"逐命中机械"的起手 |
| ④ `nb` 次 `GatherMask`（+`nb-1` 道 `PIPE_V`）+ 一次 `PIPE_ALL`（V→S） | **复跑**（块 A） | 压实本体；`PIPE_ALL` 复跑同构 |
| ⑤ `nb` 次「`qif` 标量回读 → `Cast` 落槽 → `pCN` 计数写回」 | **复跑**（块 A） | 计数回读 + 逐命中取出 + 落槽 |
| ⑥ `Cast(u.row64(), u.row32, nb*kk8)`（`!kW` 才有） | **复跑**（块 B） | 写回前的准备 |
| ⑦ 两对 `V_MTE3` / `MTE3_V` flag | **复跑**（块 B） | 写回发射的握手 |
| ⑧ `nb` 次 `DataCopyPad` 整行落盘（`kW` 分支含 `RADIUS_ROWSCAL` 标量写回） | **复跑**（块 B） | 写回本体（同址同值） |
| ⑨ `else`（非 `spOK`）臂：逐查询 `GatherMask` + `qsArm`/标量插入排序 + `pCN` | **跳过**（**c6 的真实路径**） | 块 A 被 `spOK` 门控；c6 的 `spok=2` ⇒ 本包只给 c6 量了 ⑧+⑥⑦ |
| ⑩ `RadiusSortPoolG` 池排序 / 建表 / 查询 DMA / halo 臂 | **跳过** | 已有专包或已闭线 |

**c6 的定位（重要）**：判题 c6 形状（`n=5 184, m=15 232, k=17`）上 `spok=2` ⇒
c6 **几乎全部走 ⑨（逐命中标量插入排序）**，本包对 c6 只复跑了 ⑥⑦⑧。
⇒ c6 的 Δµs 读出来是「**每查询一次 `DataCopyPad` 写回发射**」的价，**不是** c4 那个压实臂的价。
这条是本包顺手钉死的一个此前没有的硬事实（§0 结论 2）。

---

## 5. 自证：Δ 全表（逐项，证明"只多跑了该跑的那一次"）

| 原语 | c4 父 | c4 本包 | Δ | c6 父 | c6 本包 | Δ |
|---|---|---|---|---|---|---|
| `Adds` | 27391 | 27391 | 0 | 39602 | 39602 | 0 |
| `GatherMask` | 7585 | 15159 | **+7574** | 15712 | 15744 | +32 |
| `Add` | 9998 | 9998 | 0 | 6162 | 6162 | 0 |
| `Duplicate` | 7871 | 8924 | **+1053** | 8511 | 8514 | +3 |
| `Gather` | 5148 | 5148 | 0 | 888 | 888 | 0 |
| `MrgSort` | 3721 | 3721 | 0 | 32 | 32 | 0 |
| `Mul` | 2368 | 2368 | 0 | 3004 | 3004 | 0 |
| `Muls` | 2334 | 2334 | 0 | 164 | 164 | 0 |
| `Sub` | 1607 | 1607 | 0 | 562 | 562 | 0 |
| `Mins` | 1527 | 1527 | 0 | 402 | 402 | 0 |
| `Maxs` | 1527 | 1527 | 0 | 402 | 402 | 0 |
| `Sort32x4` | 1167 | 1167 | 0 | 8 | 8 | 0 |
| `CmpScalar` | 1064 | 1064 | 0 | 1382 | 1382 | 0 |
| `Cast` | 120 | 120 | 0 | 6 | 6 | 0 |
| **`总计`** | **73428** | **82055** | **+8627** | **76837** | **76872** | **+35** |

- `总计` Δ（c4）= 8627 = `ΔGatherMask` 7574 + `ΔDuplicate` 1053 **（恒等，零余项）**。
- 两个 Δ 的**物理含义**：`ΔDuplicate = 1053` = 走 `spOK` 臂的**批数 B**；
  `ΔGatherMask = 7574` = 臂内**查询总数 Σnb** = `m − 11`（11 条 = 0.15 % 走 halo 臂，父包结构决定）。
- ⇒ 反解出的几何量（与 `v2403` 独立反解一致，交叉校验）：`al` 加权均值 **245.3**、
  `w` 均值 **1748**、每核批数 **26.32**、每核臂内查询 **189.35**。
- c6：`Δ总计 = +35`（= `ΔGatherMask` 32 + `ΔDuplicate` 3）⇒
  只命中 3 个 `spOK` 批（`spok=2` cell）⇒ 门控**确实生效**（块 A 没有在 c6 上假装干活）。

---

## 6. 价目（本机可算的部分，逐项给单价出处）

`Δlane`（c4）= **92877 /核**，乘本仓有效价 `0.156 cycle/lane`：

| 项 | 算式 | cycle/核 | 占 763 875 |
|---|---|---|---|
| 复跑 `GatherMask` 的 lane | Σnb/核 189.35 × `al`均值 245.3 × 0.156 | 7246 | 0.95 % |
| 复跑 `Duplicate(u.dd)` 的 lane | B/核 26.32 × `w`均值 1748 × 0.156 | 7179 | 0.94 % |
| 复跑 `qif` 标量回读（A+B 各一遍） | 2 × 189.35 × 7.4 | 2802 | 0.37 % |
| `pCN[qi]` **GM 标量存** | 189.35 × 73 | 13823 | 1.81 % |
| `Cast` 的操作底价（A+B） | (189.35 + 26.32) × 20 | 4314 | 0.56 % |
| **小计（可算部分）** | | **35363** | **4.63 %** |
| `DataCopyPad` 写回发射（189.35 次/核） | 本机量不到 `[UNMEASURED]` | ? | ? |
| `GatherMask` 压实溢价（>lane 价的部分） | 本机量不到 `[UNMEASURED]` | ? | ? |

⇒ **预登记预测（c4）：Δ = [+19.4, +37.8] µs**（= 4.63 % 到 ~9 % 的窗），
按 `v2396` 窗基线 `419.447 µs` 折算。**这落在 lead 的第 2 档（`+3 ~ +40 µs`）**。
（`>= +80 µs` 那一档要想成立，`DataCopyPad` 发射 + 压实溢价必须合计 > 6 %，从父包 `dcCalls` 与
`v836` 的屏障价看**不太可能**，但不排除 ⇒ 判题读数优先于本预测。）

**两条独立算路的交叉校验**：`Δlane/核 92877 × 0.156 = 14489 cycle`
vs 前两行之和 `7246 + 7179 = 14424 cycle` ⇒ 差 0.45 %（来自 `al`/`w` 均值反解）
⇒ 逐项算式与实测 `lane` 自洽，价目表不是拍脑袋。

### 6.1 c6 那一半：Δ 直接就是「单次写回发射价」的读数

c6 的 `spOK` 臂几乎不跑（`spok=2`），所以 c6 的 Δ 只来自块 B：
每核 **380.8 次** `DataCopyPad`（每查询一行）+ `2 × 380.8` 次 `qif` 标量回读 + 34.56 对 flag。
用本仓自己的标定 `763 875 cycle / 424 µs = 1 802 cycle/µs`、c6 实测 `333 265 cycle/核`：

```
单次写回发射价 = Δ_c6(µs) × 1 802 ÷ 380.8 = 4.73 × Δ_c6   [cycle]
```

⇒ 判题读出 `Δ_c6 = 20 µs` 就是 **95 cycle/次**，`40 µs` 就是 **189 cycle/次**。
这是本包对 c6 唯一的产出，也是**此前从未有过**的一个单价（`DataCopyPad` 单行发射价）。
它若成立，c6 的建设性方向 = 「把 380.8 次单行 `DataCopyPad` 合成整块落盘」
—— 但注意 `AGENTS §0.5` 已把"burst sink 本身"标成既有实现，所以在动手之前必须先确认
**当前 c6 路径是不是"每查询一次 `DataCopyPad`"**（本包的计数器 `dc` 只能看总数、分不出行粒度，`[UNVERIFIED]`）。

---

## 7. 预登记判据（**写于发炮之前，不可改**）

### 7.1 lead 的三档（原样保留）

判题机 c4 的 `Δµs` 相对本窗基线（`v2396` 那一发：c4 `419.447`、c6 `184.054`，该窗整体偏慢 ~3 %）：

| 档 | 读数 | 结论 |
|---|---|---|
| 1 | `Δ ≤ +3 µs` | 逐命中机械**也免费** ⇒ 串行机械不在这里 ⇒ 团队必须做**整核注入**（在核里注入已知长度的标量循环，量"1 个标量操作 = 多少 cycle"） |
| 2 | `+3 ~ +40 µs` | **次成本**；按 `Δ ÷ 一遍的绝对价` 外推它在这一段里的份额 |
| 3 | `≥ +80 µs` | **主成本**（≥ 19 %），立刻建"删掉它"的建设性包 |

### 7.2 我加的防含糊条款（也已写死）

- **窗口修正**：`v2396` 窗本身偏慢 ~3 % ⇒ 报账同时给"未修正"与"按 +3 % 修正后"两个数，
  但**判档用未修正的原始读数**（判档要保守，宁可低估收益）。
- 若 `Δ` 落在 `(40, 80)` 的空档里 ⇒ **不许内插成"次成本偏上"或"主成本偏下"**，直接报"空档读数"，
  并把"压实臂 vs 写回"按 §7.3 拆开说。
- **c4 与 c6 方向相反不算矛盾**（结构不同，见 §4 末）：c4 = 压实臂 + 写回，c6 = 写回。
  ⇒ 只要**任一格** ≥ +3 µs，就说明"逐命中机械里有真钱"，但**钱在哪个构件**由下面的表判，不许混着报。

### 7.3 由本包结构决定的读法表（**先读结构再读 Δ**）

| 观测 | 结论（写死） |
|---|---|
| c4 Δ ≥ +3 **且** c6 Δ ≤ +3 | 钱在**压实臂**（⑶⑷⑸），写回 ⑧ 免费 ⇒ 建设性方向 = 去掉 `GatherMask` compaction / 减少 V→S |
| c4 Δ ≥ +3 **且** c6 Δ ≥ +3 | 钱在**写回 ⑧**（两格共有）⇒ 建设性方向 = 合批写回/整块落盘 |
| c4 Δ ≤ +3 | 压实臂与写回**都免费** ⇒ lead 第 1 档成立 ⇒ 必须做整核注入 |
| c6 Δ ≥ +3 但 c4 Δ ≤ +3 | 只说明 c6 的**每查询一次写回发射**贵；**不许**推成"c4 的压实也贵" |
| `Δ_c4 − Δ_c6 ≥ 20 µs` | 压实臂（⑶⑷⑸）自身 ≥ 5 % ⇒ 单独为它建包 |

### 7.4 判题后必写的三条（模板）

1. 原始 `Δµs`（c4/c6，各给未修正与 +3 % 修正）；
2. 按 §7.3 落在哪一行、结论是哪一句；
3. `Δ` 与 §6 可算部分 35363 cycle/核（4.63 %）的差 ⇒ **`DataCopyPad` + 压实溢价的实测价**（这是本包唯一的"新知识"）。

---

## 8. 与 `v2394-c4stage5` 的恒等式（lead 要求的强制自检）

记判题机 c4 的总时长 `T_total`（本窗 `v2396` 读数 `419.447 µs`；更早的参照记作 `422 µs`），
`v2394` 跳过整个阶段 5/6，读数记 `T_2394`（序言 + 收尾 + 其它阶段）。则

```
T_total = T_2394 + T_stage56            （定义）
T_stage56 ≥ Δ_v2411                     （本包只复跑 stage56 的一个子集 ⇒ 子集的价 ≤ 整段的价）
```

- 代入本窗：`T_stage56 = 419.447 − T_2394`。若本包读出 `Δ = 20 µs`，则只有 `T_2394 ≤ 399.4` 才自洽
  —— 这是个**很弱**的约束（几乎必然成立），所以它的价值在**反面**：
  **若 `Δ_v2411 > T_stage56`，则本包或 `v2394` 有一方读错了**（复跑价不可能超过被复跑段的整段价），
  这是本包的**否证开关**。
- **反证条件（逐字登记）**：若判题读出 **`T_2394 > 150 µs`**，则序言+收尾 > 36 %，
  远贵于"四段切片各 2.4 %"这套读数体系所蕴含的量级 ⇒ **`v2403`（本机估算 4.75 %、无判题读数）
  与 `v2396`（判题实测约 −3.6 %/窗口）两发都必须重新解读**（它们的 Δ 都是以"总时长"作分母的分率）。
  本包若同时读出 `Δ_v2411` 很小，则直角结论是：**c4 的时间既不在逐命中机械、也不在四段切片里，
  而在序言/收尾或点集扫描（`dc`）里** —— 这条比任何一个正读数都值钱，必须原样上报。

---

## 9. 不许外推的地方（写死，防止下一班误用）

1. **别把本包的 Δ 当"删掉它就能省这么多"**：复跑价是**边际**价，删掉压实臂会改变下游
   （`pCN` 的 `cnt` 从哪来？）⇒ 建设性包必须重新设计 `cnt` 的来源，不能直接减。
2. **别把 c6 的 Δ 当 c6 逐命中机械的价**：c6 走的是 `else` 标量臂（§4），本包只复跑了写回。
   c6 逐命中机械的真实价目要靠"复跑 `else` 臂"的另一个包（同款手法，靶点换 L5245–L5349）。
3. **别用本包的 `lane` 增量去反推 `al` 分布**：§5 的 245.3 / 1748 是**均值反解**，
   逐批波动 ±30 % 以上（`al ∈ {64,128,192,256}`、`w = nb*as` 随 `nb` 走）。
4. **别把 `spok` / `dc` 计数器当稳定量**：它们是**非原子** `[LOCAL COUNT]`；父包同码两次跑
   `spok=1047/1047` 一致但 `dc=141026/141451`（差 425）⇒ 这类计数器按纪律**不参与报账**，
   只能在"量级/有无"这一档当证据用。
   判选只用 `总计`/`lane`/逐原语（父包同码两次跑逐位相同，本包已核）。
5. **`DataCopyPad` 的价差太大**：本机 `[UNMEASURED]`，判题 Δ 减去可算部分后剩下的就是它 + 压实溢价，
   这个差值**只对 c4/c6 这两个形状成立**，不许外推到 c3/c5。

---

## 10. 门禁原始输出（**四道全绿**）

### 10.1 ① `run_suite.py v2411-c4hitrep` ⇒ 34/34 PASS

```
================================================================================================================
[v2202_suite] v2411-c4hitrep —— g++ 整文件编译 + 朴素全量扫 golden 逐字节对拍
  shim :build/v2202_suite/shim_sort.h
  golden: tools/radius_ref.py  单批(bx=by=1) 用 closed-attr-global-scan（= 朴素全量扫，题面契约）；
           多批按 `build/v2187_verify.py::cell_of` 由**判题读数反解**出的同一套规则取格：
           bx>1 ⇒ wrap-attr-global-scan（全量池、扫描序从 ptr_x[b] 起绕回）；
           by>bx ⇒ wrap-...+beyondclamp（b>=Bx 的查询钳到末个 x 批）。
================================================================================================================
编译: OK  9.00 s  (_v2411-c4hitrep.exe)
单元自检: PASS  (0.41 s 编译 + 0.13 s 运行)
csr-c4-d2k64-f32         b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0    156 ms
csr-c4-d2k64-f32         b40 PASS  closed sort32=237   mrg=1013  calib=40   spOK=117  poolG=117  csr=40    74 ms
csr-c4-n24k              b40 PASS  closed sort32=478   mrg=1672  calib=40   spOK=358  poolG=358  csr=40    84 ms
csr-c4-m1600             b40 PASS  closed sort32=460   mrg=916   calib=38   spOK=346  poolG=346  csr=40    73 ms
csr-c5-d3k64-f32         b40 PASS  closed sort32=232   mrg=1073  calib=29   spOK=87   poolG=87   csr=40    68 ms
csr-c5-d3k64-f16         b40 PASS  closed sort32=212   mrg=1024  calib=28   spOK=72   poolG=72   csr=40    62 ms
csr-c5-d3k64-ign         b40 PASS  closed sort32=230   mrg=1131  calib=31   spOK=75   poolG=75   csr=40    62 ms
csr-c3-d2k64-f16         b40 PASS  closed sort32=348   mrg=2099  calib=40   spOK=228  poolG=228  csr=40    64 ms
csr-k32-d2-f32           b40 PASS  closed sort32=266   mrg=968   calib=40   spOK=146  poolG=146  csr=40    48 ms
csr-k16-d2-f16           b40 PASS  closed sort32=369   mrg=1530  calib=40   spOK=249  poolG=249  csr=40    46 ms
csr-c6-k12-n8k           b40 PASS  closed sort32=838   mrg=1294  calib=38   spOK=724  poolG=724  csr=40    68 ms
csr-c6-k10-n6k           b40 PASS  closed sort32=644   mrg=1130  calib=40   spOK=524  poolG=524  csr=40    60 ms
rej-d3-m512              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     90 ms
rej-kw-m512              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     54 ms
c1-d3k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     43 ms
c1-d3k8-f32              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     45 ms
c3-d2k64-f16             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     35 ms
c4-d2k64-f32             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     50 ms
c5-d3k64-f16             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     48 ms
c6-d2k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     32 ms
c7-d3k8-f16              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     27 ms
c7-d3k8-f16              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     28 ms
k5-d2k5-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     27 ms
ign-same-d2k16           b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     43 ms
dense-d3k64-f16-fullk    b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     38 ms
dense-d2k8-f32-fullk     b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     43 ms
nohit-d2k8-f32           b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     32 ms
r0-d2k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     33 ms
bigpool-d2k64-f32        b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     66 ms
c8-d2k8-f16-by2          b1  PASS  wrap+ sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     33 ms
c2-d2k8-f32-bx2by2       b1  PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     32 ms
c2-d2k8-f32-bx2by2       b20 PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     32 ms
k64-d3-f32-seg           b1  PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     38 ms
c8-ign-d2k8-f16-by2      b1  PASS  wrap+ sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     30 ms
----------------------------------------------------------------------------------------------------------------
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.41 s + 运行 0.13 s
总编译 9.40 s + 总运行 1.89 s
RESULT: PASS
```

### 10.2 ② 逐字节相同（`--keep` 34 个 dump，父子逐文件比）

```
[v2335-us4-fma] 用例 34/34 PASS | 排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个 | RESULT: PASS
  父包 dump 已存 34 个 → build\v2411_base_out
[v2411-c4hitrep] 用例 34/34 PASS | 排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个 | RESULT: PASS
  本包 dump 34 个
------------------------------------------------------------------------------------------------
  逐字节比较：34 个 dump，不同 0 个
RESULT: BYTE-IDENTICAL —— v2411-c4hitrep
```

### 10.3 ③ `laneprobe.py v2411-c4hitrep`（c4/c6 两格逐原语）

```
[shim] 算术 8 处 +     ++g_n_gath;   // /     ++g_n_vec; ++g_n_cmp; /     (void)srcMode; ++g_n_vec /     ++g_n_vec; ++g_n_cvi; / ArithProgression + TXT 4 处
[build] D:\cann_gcc_2026_mfg\build\v2202_suite\_out\_lane_v2411-c4hitrep.exe  (516842 B)
case                         ok             lane        vec lane/vec    lane/n lane/(q*n)
c4-n24025-m7585-k64-f32      PASS       32634772      41414    788.0   1358.37     0.1791
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=141026 gmsk=9918
    [逐原语指令预算] 总计 82055 条（全局，40 核合计）
      Adds                  27391   33.4%     685 条/核
      GatherMask            15159   18.5%     379 条/核
      Add                    9998   12.2%     250 条/核
      Duplicate              8924   10.9%     223 条/核
      Gather                 5148    6.3%     129 条/核
      MrgSort                3721    4.5%      93 条/核
      Mul                    2368    2.9%      59 条/核
      Muls                   2334    2.8%      58 条/核
      Sub                    1607    2.0%      40 条/核
      Maxs                   1527    1.9%      38 条/核
      Mins                   1527    1.9%      38 条/核
      Sort32x4               1167    1.4%      29 条/核
      CmpScalar              1064    1.3%      27 条/核
      Cast                    120    0.1%       3 条/核
    [标量账] gl=2307444  get=1073588 set=1154201 dcCalls=552
      每核 get+set=55695 次（412141 cycle @7.4）; 扣掉 Gather 铺的 2307444 lane 后 真标量=-1991 次 = -14736 cycle = 占 实测的 -1.9%
      每核 DataCopyPad=13.8 次（按 1317 cycle/2K-lane 块访问 ≈ 18175 cycle = 2.4%）
    => 每核 lane=815869 指令=1035 ; lane*0.156=127276 cycle vs 实测 763875 cycle/核 => 向量占 16.7% ; 每指令 737.8 cycle（其中 lane 工作 122.9）
c6-n5184-m15232-k17-f32      PASS       15165104      31020    488.9   2925.37     0.1921
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=2 spok=2 dc=99281 gmsk=6484
    [逐原语指令预算] 总计 76872 条（全局，40 核合计）
      Adds                  39602   51.5%     990 条/核
      GatherMask            15744   20.5%     394 条/核
      Duplicate              8514   11.1%     213 条/核
      Add                    6162    8.0%     154 条/核
      Mul                    3004    3.9%      75 条/核
      CmpScalar              1382    1.8%      35 条/核
      Gather                  888    1.2%      22 条/核
      Sub                     562    0.7%      14 条/核
      Maxs                    402    0.5%      10 条/核
      Mins                    402    0.5%      10 条/核
      Muls                    164    0.2%       4 条/核
      MrgSort                  32    0.0%       1 条/核
      Sort32x4                  8    0.0%       0 条/核
      Cast                      6    0.0%       0 条/核
    [标量账] gl=1018752  get=977222 set=638107 dcCalls=478
      每核 get+set=40383 次（298836 cycle @7.4）; 扣掉 Gather 铺的 1018752 lane 后 真标量=14914 次 = 110367 cycle = 占 实测的 33.1%
      每核 DataCopyPad=11.9 次（按 1317 cycle/2K-lane 块访问 ≈ 15738 cycle = 4.7%）
    => 每核 lane=379128 指令=776 ; lane*0.156=59144 cycle vs 实测 333265 cycle/核 => 向量占 17.7% ; 每指令 429.7 cycle（其中 lane 工作 76.3）
```

### 10.4 ④ 不动既有包 / 规模 / 卫生

```
git status --porcelain --untracked-files=no -- ops/radius   ->  (空)
kernel CRLF=0  BOM=0  U+FFFD=0  控制字符=0
4 文件合计 372577 B  <  399 360 B
workspace = 0（op_host 未改，md5 与父包同）
无 FMA、无 (float)(<无符号表达式>)、无 PRINTF/getenv、无 SyncAll 新增
```

---

## 11. 复现

```
python -X utf8 -B build/v2411_build.py build      # 幂等生成（md5 已钉）
python -X utf8 -B build/v2202_suite/run_suite.py v2411-c4hitrep
python -X utf8 -B build/v2411_byteid.py           # 父子 34 dump 逐字节
python -X utf8 -B build/laneprobe.py v2411-c4hitrep
python -X utf8 -B build/v2411_notes.py            # 本文件（数字全从上面四份日志解析）
```
